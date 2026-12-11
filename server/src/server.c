#include "server.h"
#include "logger.h"

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

enum { IO_BUDGET = 64 * 1024, FRAME_BUDGET = 64, ACCEPT_BUDGET = 16 };
static volatile sig_atomic_t stop_requested;

static void request_stop(int signal_number) {
    (void)signal_number;
    stop_requested = 1;
}

static bool nonblocking(int fd) {
    int flags = fcntl(fd, F_GETFL, 0);
    return flags >= 0 && fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0;
}

static bool frame_ready(const Connection *client) {
    int opcode;
    size_t length;
    int result = protocol_header(client->input, client->input_size, &opcode, &length);
    return result < 0 || (result == 1 && client->input_size >= PROTOCOL_HEADER_SIZE + length);
}

/* Stop reading, but keep the transport until the replies already queued for
 * earlier valid requests are sent; the event loop closes it after that. */
static void stop_reading(Server *server, Connection *client) {
    client->read_closed = true;
    connection_consume_input(client, client->input_size, server->now);
}

static void process_frames(Server *server, Connection *client, size_t *frames) {
    while (!client->remove && *frames < FRAME_BUDGET) {
        int opcode;
        size_t length;
        int result = protocol_header(client->input, client->input_size, &opcode, &length);
        if (result < 0) {
            logger_warn("Invalid frame header; closing after queued replies");
            stop_reading(server, client);
            return;
        }
        if (result == 0 || client->input_size < PROTOCOL_HEADER_SIZE + length) break;
        const char *error = command_process(server, client, opcode,
                                            client->input + PROTOCOL_HEADER_SIZE, length);
        connection_consume_input(client, PROTOCOL_HEADER_SIZE + length, server->now);
        ++*frames;
        if (error) {
            logger_warn(error);
            server_reply(server, client, opcode, false, error);
            if (++client->invalid_messages >= INVALID_MESSAGE_LIMIT) {
                stop_reading(server, client);
                break;
            }
        } else if (client->session) {
            client->session->last_seen = server->now;
        }
    }
}

static void cleanup(Server *server) {
    for (size_t i = 0; i < server->connection_capacity; ++i) {
        Connection *client = server->connections[i];
        if (!client || !client->remove) continue;
        server_disconnect(server, client);
        connection_destroy(client);
        free(client);
        server->connections[i] = NULL;
    }
}

static void read_client(Server *server, Connection *client) {
    size_t bytes = 0, frames = 0;
    char buffer[8192];
    while (!client->read_closed && !client->remove && bytes < IO_BUDGET && frames < FRAME_BUDGET) {
        size_t available = IO_BUDGET - bytes;
        if (available > sizeof(buffer)) available = sizeof(buffer);
        ssize_t count = recv(client->fd, buffer, available, 0);
        if (count > 0) {
            if (!connection_append_input(client, buffer, (size_t)count, server->now)) break;
            bytes += (size_t)count;
            process_frames(server, client, &frames);
        } else if (count == 0) {
            client->read_closed = true;
        } else if (errno == EINTR) {
            continue;
        } else {
            if (errno != EAGAIN && errno != EWOULDBLOCK) client->remove = true;
            break;
        }
    }
    if (client->read_closed && client->input_size && !frame_ready(client)) client->remove = true;
}

static void accept_clients(Server *server, int listener, double *retry_at) {
    for (int i = 0; i < ACCEPT_BUDGET; ++i) {
        int fd = accept(listener, NULL, NULL);
        if (fd < 0) {
            if (errno == EINTR || errno == ECONNABORTED) continue;
            if (errno != EAGAIN && errno != EWOULDBLOCK) {
                /* Out of descriptors or memory, or the incoming connection itself
                 * failed (accept(2) reports its network error here). Players who
                 * are already connected keep playing; accepting resumes after a
                 * pause. A broken listener is detected by poll(), not here. */
                char message[128];
                snprintf(message, sizeof(message), "accept failed (%s); retrying in one second",
                         strerror(errno));
                logger_warn(message);
                *retry_at = server->now + 1;
            }
            break;
        }
        size_t slot = 0;
        while (slot < server->connection_capacity && server->connections[slot]) ++slot;
        int send_buffer = 16 * 1024;
        if (slot == server->connection_capacity || !nonblocking(fd) ||
            setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &send_buffer, sizeof(send_buffer)) < 0) {
            close(fd);
            continue;
        }
        Connection *client = malloc(sizeof(*client));
        if (!client) { close(fd); *retry_at = server->now + 1; break; }
        connection_init(client, fd, server->now);
        server->connections[slot] = client;
    }
}

int server_run(Server *server, int listener) {
    stop_requested = 0;
    struct sigaction action = {0};
    action.sa_handler = request_stop;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGINT, &action, NULL) < 0 || sigaction(SIGTERM, &action, NULL) < 0) return 1;
    struct pollfd *descriptors = calloc(server->connection_capacity + 1, sizeof(*descriptors));
    Connection **snapshot = calloc(server->connection_capacity, sizeof(*snapshot));
    if (!descriptors || !snapshot) {
        free(descriptors);
        free(snapshot);
        return 1;
    }
    double accept_retry_at = 0, next_timeout_check = 0;
    int status = 0;
    while (!stop_requested) {
        server->now = monotonic_seconds();
        cleanup(server);
        bool buffered_work = false;
        size_t count = 0;
        descriptors[0] = (struct pollfd){server->now >= accept_retry_at ? listener : -1, POLLIN, 0};
        for (size_t i = 0; i < server->connection_capacity; ++i) {
            Connection *client = server->connections[i];
            if (!client || client->remove) continue;
            if (frame_ready(client)) {
                size_t frames = 0;
                process_frames(server, client, &frames);
                buffered_work = buffered_work || frame_ready(client);
                if (client->read_closed && client->input_size && !frame_ready(client)) client->remove = true;
            }
            if (client->remove) continue;
            short events = client->read_closed || frame_ready(client) ? 0 : POLLIN;
            if (connection_pending(client)) events |= POLLOUT;
            snapshot[count++] = client;
            descriptors[count] = (struct pollfd){client->fd, events, 0};
        }
        /* poll's count must stay below RLIMIT_NOFILE, even for unused slots. */
        int result = poll(descriptors, count + 1, buffered_work ? 0 : 250);
        server->now = monotonic_seconds();
        if (result < 0) {
            if (errno == EINTR) continue;
            status = 1;
            break;
        }
        if (descriptors[0].revents & (POLLERR | POLLNVAL | POLLHUP)) { status = 1; break; }
        /* Apply every failed connection of this batch before any command runs:
         * a MOVE must see its opponent offline whatever their slot order. */
        for (size_t i = 0; i < count; ++i)
            if (descriptors[i + 1].revents & (POLLERR | POLLNVAL)) snapshot[i]->remove = true;
        for (size_t i = 0; i < count; ++i) {
            Connection *client = snapshot[i];
            if (!client || client->remove) continue;
            short events = descriptors[i + 1].revents;
            if (events & (POLLIN | POLLHUP)) read_client(server, client);
            if (!client->remove && connection_pending(client)) connection_flush(client, IO_BUDGET, server->now);
            if (client->read_closed && !client->input_size && !connection_pending(client)) client->remove = true;
        }
        if (!stop_requested && descriptors[0].revents & POLLIN)
            accept_clients(server, listener, &accept_retry_at);
        for (size_t i = 0; i < server->connection_capacity; ++i) {
            Connection *client = server->connections[i];
            if (!client || client->remove) continue;
            if ((!client->session && server->now - client->accepted_at >= AUTH_SECONDS) ||
                (client->frame_started_at > 0 &&
                 server->now - client->frame_started_at >= FRAME_SECONDS) ||
                (connection_pending(client) &&
                 server->now - client->output_progress_at >= OUTPUT_STALL_SECONDS)) {
                client->remove = true;
                continue;
            }
            size_t frames = 0;
            process_frames(server, client, &frames);
        }
        if (server->now >= next_timeout_check) {
            server_timeouts(server);
            next_timeout_check = server->now + 1;
        }
        cleanup(server);
        server_tick(server);
    }
    free(descriptors);
    free(snapshot);
    for (size_t i = 0; i < server->connection_capacity; ++i)
        if (server->connections[i]) server->connections[i]->remove = true;
    cleanup(server);
    return status;
}
