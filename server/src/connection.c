#include "connection.h"

#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

static bool reserve_buffer(char **buffer, size_t *capacity, size_t needed,
                           size_t limit) {
    if (needed <= *capacity) return true;
    size_t grown = *capacity != 0 ? *capacity : 1024;
    while (grown < needed) grown = grown > limit / 2 ? limit : grown * 2;
    char *replacement = realloc(*buffer, grown);
    if (replacement == NULL) return false;
    *buffer = replacement;
    *capacity = grown;
    return true;
}

void connection_init(Connection *connection, int fd, double now) {
    *connection = (Connection){
        .fd = fd,
        .lobby_offset = SIZE_MAX,
        .accepted_at = now,
        .output_progress_at = now,
        .lobby_tokens = 12.0,
        .lobby_rate_updated = now
    };
}

void connection_close(Connection *connection) {
    if (connection->fd < 0) return;
    int fd = connection->fd;
    connection->fd = -1;
    /* Do not retry close after EINTR: the descriptor may already be reused. */
    (void)close(fd);
}

void connection_destroy(Connection *connection) {
    connection_close(connection);
    free(connection->input);
    free(connection->output);
    *connection = (Connection){.fd = -1, .lobby_offset = SIZE_MAX};
}

bool connection_append_input(Connection *connection, const char *data,
                             size_t length, double now) {
    if (connection->remove) return false;
    if (length == 0) return true;
    if (length > CONNECTION_INPUT_LIMIT - connection->input_size || data == NULL) {
        connection->remove = true;
        return false;
    }
    size_t needed = connection->input_size + length;
    if (!reserve_buffer(&connection->input, &connection->input_capacity,
                        needed, CONNECTION_INPUT_LIMIT)) {
        connection->remove = true;
        return false;
    }
    memcpy(connection->input + connection->input_size, data, length);
    if (connection->input_size == 0) connection->frame_started_at = now;
    connection->input_size = needed;
    return true;
}

void connection_consume_input(Connection *connection, size_t length, double now) {
    if (length > connection->input_size) length = connection->input_size;
    connection->input_size -= length;
    if (connection->input_size != 0)
        memmove(connection->input, connection->input + length, connection->input_size);
    connection->frame_started_at = connection->input_size != 0 ? now : 0.0;
}

size_t connection_pending(const Connection *connection) {
    return connection->output_size - connection->sent;
}

bool connection_queue(Connection *connection, const char *data, size_t length,
                      bool replace_menu, double now) {
    if (connection->fd < 0 || connection->remove) return false;
    if (length == 0) return true;

    size_t pending = connection_pending(connection);
    size_t replaced = 0;
    if (replace_menu && connection->lobby_offset != SIZE_MAX &&
        connection->sent <= connection->lobby_offset &&
        connection->lobby_offset <= connection->output_size &&
        connection->lobby_length <= connection->output_size - connection->lobby_offset)
        replaced = connection->lobby_length;

    if (length > CONNECTION_OUTPUT_LIMIT - (pending - replaced) || data == NULL) {
        connection->remove = true;
        return false;
    }
    size_t needed = pending - replaced + length;
    /* Reserve before editing so an allocation failure retains all owned bytes. */
    if (!reserve_buffer(&connection->output, &connection->output_capacity,
                        needed, CONNECTION_OUTPUT_LIMIT)) {
        connection->remove = true;
        return false;
    }
    if (replaced != 0) {
        size_t tail = connection->lobby_offset + replaced;
        memmove(connection->output + connection->lobby_offset,
                connection->output + tail, connection->output_size - tail);
        connection->output_size -= replaced;
    }
    if (replace_menu) {
        connection->lobby_offset = SIZE_MAX;
        connection->lobby_length = 0;
    }
    if (connection->sent != 0) {
        if (connection->lobby_offset != SIZE_MAX) {
            if (connection->sent <= connection->lobby_offset)
                connection->lobby_offset -= connection->sent;
            else {
                connection->lobby_offset = SIZE_MAX;
                connection->lobby_length = 0;
            }
        }
        connection->output_size -= connection->sent;
        memmove(connection->output, connection->output + connection->sent,
                connection->output_size);
        connection->sent = 0;
    }
    if (replace_menu) {
        connection->lobby_offset = connection->output_size;
        connection->lobby_length = length;
    }
    memcpy(connection->output + connection->output_size, data, length);
    connection->output_size = needed;
    /* Even replacing the entire pending MENU must preserve the stall timer. */
    if (pending == 0) connection->output_progress_at = now;
    return true;
}

bool connection_flush(Connection *connection, size_t byte_budget, double now) {
    if (connection->remove) return false;
    while (connection_pending(connection) != 0 && byte_budget != 0) {
        size_t count = connection_pending(connection);
        if (count > byte_budget) count = byte_budget;
        ssize_t written = send(connection->fd, connection->output + connection->sent,
                               count, MSG_NOSIGNAL);
        if (written > 0) {
            connection->sent += (size_t)written;
            byte_budget -= (size_t)written;
            connection->output_progress_at = now;
            if (connection->sent == connection->output_size) {
                connection->output_size = 0;
                connection->sent = 0;
                connection->lobby_offset = SIZE_MAX;
                connection->lobby_length = 0;
            }
        } else if (written < 0 && errno == EINTR) {
            continue;
        } else if (written < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            break;
        } else {
            connection->remove = true;
            return false;
        }
    }
    return true;
}

bool connection_allow_lobby_action(Connection *connection, double now) {
    connection->lobby_tokens += (now - connection->lobby_rate_updated) * 12.0;
    if (connection->lobby_tokens > 12.0) connection->lobby_tokens = 12.0;
    connection->lobby_rate_updated = now;
    if (connection->lobby_tokens < 1.0) return false;
    connection->lobby_tokens -= 1.0;
    return true;
}

double monotonic_seconds(void) {
    struct timespec now;
    if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return 0.0;
    return (double)now.tv_sec + (double)now.tv_nsec / 1e9;
}
