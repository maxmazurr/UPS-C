#include "connection.h"

#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

/* Optional deterministic faults, with no production hooks:
 * -DCONNECTION_TEST_FAULTS -Wl,--wrap=realloc,--wrap=send
 * Real sockets still carry all successfully sent data. */
#ifdef CONNECTION_TEST_FAULTS
static bool fail_allocation;
static unsigned send_interruptions;

void *__real_realloc(void *pointer, size_t size);
void *__wrap_realloc(void *pointer, size_t size);
ssize_t __real_send(int fd, const void *buffer, size_t length, int flags);
ssize_t __wrap_send(int fd, const void *buffer, size_t length, int flags);

void *__wrap_realloc(void *pointer, size_t size) {
    if (fail_allocation) {
        fail_allocation = false;
        errno = ENOMEM;
        return NULL;
    }
    return __real_realloc(pointer, size);
}

ssize_t __wrap_send(int fd, const void *buffer, size_t length, int flags) {
    if (send_interruptions != 0) {
        --send_interruptions;
        errno = EINTR;
        return -1;
    }
    return __real_send(fd, buffer, length, flags);
}
#endif

static void nonblocking(int fd) {
    int flags = fcntl(fd, F_GETFL, 0);
    assert(flags >= 0);
    assert(fcntl(fd, F_SETFL, flags | O_NONBLOCK) == 0);
}

static int connected(Connection *connection, double now) {
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
    nonblocking(sockets[0]);
    nonblocking(sockets[1]);
    connection_init(connection, sockets[0], now);
    return sockets[1];
}

static void expect_output(const Connection *connection, const char *expected) {
    size_t length = strlen(expected);
    assert(connection->output_size == length);
    assert(memcmp(connection->output, expected, length) == 0);
}

static void expect_received(int fd, const char *expected, size_t length) {
    char buffer[4096];
    size_t total = 0;
    while (total < length) {
        size_t count = length - total;
        if (count > sizeof(buffer)) count = sizeof(buffer);
        ssize_t received = recv(fd, buffer, count, 0);
        if (received < 0 && errno == EINTR) continue;
        assert(received > 0);
        assert(memcmp(buffer, expected + total, (size_t)received) == 0);
        total += (size_t)received;
    }
}

static void expect_empty(const Connection *connection) {
    assert(connection_pending(connection) == 0);
    assert(connection->output_size == 0 && connection->sent == 0);
    assert(connection->lobby_offset == SIZE_MAX && connection->lobby_length == 0);
}

/* Every assertion scenario from transport_regression.cpp, with real sends
 * replacing direct sent assignment and clearOutput(). */
static void original_regressions(void) {
    Connection client;
    int peer = connected(&client, 100.0);
    char menu[9000];
    memset(menu, 'a', sizeof(menu));
    assert(connection_queue(&client, "ACK", 3, false, 100.0));
    for (int i = 0; i < 1000; ++i)
        assert(connection_queue(&client, menu, sizeof(menu), true, 101.0));
    assert(connection_pending(&client) == 9003 && !client.remove);
    assert(connection_queue(&client, "TURN", 4, false, 102.0));
    assert(connection_queue(&client, "MENU", 4, true, 103.0));
    expect_output(&client, "ACKTURNMENU");

    assert(connection_flush(&client, 9, 104.0));
    expect_received(peer, "ACKTURNME", 9);
    assert(client.sent == 9);
    assert(connection_queue(&client, "NEW", 3, true, 105.0));
    expect_output(&client, "NUNEW");
    assert(connection_queue(&client, "END", 3, false, 106.0));
    assert(connection_queue(&client, "LATEST", 6, true, 107.0));
    expect_output(&client, "NUENDLATEST");
    assert(connection_flush(&client, SIZE_MAX, 108.0));
    expect_received(peer, "NUENDLATEST", 11);
    expect_empty(&client);

    assert(connection_queue(&client, "12345678901234567890", 20, false, 109.0));
    assert(connection_queue(&client, "FRESH", 5, true, 110.0));
    expect_output(&client, "12345678901234567890FRESH");
    assert(connection_flush(&client, SIZE_MAX, 111.0));
    expect_received(peer, "12345678901234567890FRESH", 25);
    expect_empty(&client);

    assert(connection_queue(&client, "OLD", 3, true, 112.0));
    client.output_progress_at -= 29.0;
    double stalled_since = client.output_progress_at;
    assert(connection_queue(&client, "NEW", 3, true, 113.0));
    assert(client.output_progress_at == stalled_since);
    assert(connection_flush(&client, SIZE_MAX, 114.0));
    expect_received(peer, "NEW", 3);
    expect_empty(&client);

    static char oversized[CONNECTION_OUTPUT_LIMIT + 1];
    memset(oversized, 'x', sizeof(oversized));
    assert(!connection_queue(&client, oversized, sizeof(oversized), false, 115.0));
    assert(client.remove);
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void input_bounds_and_deadlines(void) {
    Connection client;
    int peer = connected(&client, 10.0);
    assert(client.session == NULL && client.input == NULL && client.output == NULL);
    assert(client.input_capacity == 0 && client.output_capacity == 0);
    assert(client.input_size == 0 && client.invalid_messages == 0);
    assert(!client.registered_account && !client.remove && !client.read_closed);
    assert(client.accepted_at == 10.0 && client.frame_started_at == 0.0);
    assert(client.output_progress_at == 10.0);
    expect_empty(&client);
    assert(connection_append_input(&client, NULL, 0, 11.0));
    assert(client.frame_started_at == 0.0);
    assert(connection_append_input(&client, "A\0B", 3, 12.0));
    assert(client.frame_started_at == 12.0);
    assert(connection_append_input(&client, "CD", 2, 19.0));
    assert(client.frame_started_at == 12.0 && client.input_size == 5);
    assert(memcmp(client.input, "A\0BCD", 5) == 0);
    connection_consume_input(&client, 2, 20.0);
    assert(client.input_size == 3 && memcmp(client.input, "BCD", 3) == 0);
    assert(client.frame_started_at == 20.0);
    char *buffer = client.input;
    size_t capacity = client.input_capacity;
    connection_consume_input(&client, 3, 21.0);
    assert(client.input_size == 0 && client.frame_started_at == 0.0);
    assert(client.input == buffer && client.input_capacity == capacity);
    assert(connection_append_input(&client, "E", 1, 22.0));
    assert(client.input == buffer && client.frame_started_at == 22.0);
    connection_consume_input(&client, SIZE_MAX, 23.0);
    assert(client.input_size == 0 && client.frame_started_at == 0.0);

    static char full[CONNECTION_INPUT_LIMIT];
    memset(full, 'i', sizeof(full));
    assert(connection_append_input(&client, full, sizeof(full), 24.0));
    assert(client.input_capacity <= CONNECTION_INPUT_LIMIT);
    assert(client.input_size == sizeof(full));
    assert(!connection_append_input(&client, "x", 1, 25.0));
    assert(client.remove && client.input_size == sizeof(full));
    assert(memcmp(client.input, full, sizeof(full)) == 0);
    assert(client.frame_started_at == 24.0 && fcntl(client.fd, F_GETFD) >= 0);
    connection_destroy(&client);
    assert(client.fd == -1 && client.input == NULL && client.output == NULL);
    assert(client.input_capacity == 0 && client.output_capacity == 0);
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 30.0);
    assert(connection_append_input(&client, "x", 1, 31.0));
    assert(!connection_append_input(&client, "x", SIZE_MAX, 32.0));
    assert(client.remove && client.input_size == 1 && client.input[0] == 'x');
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void replacement_boundaries(void) {
    Connection client;
    int peer = connected(&client, 1.0);
    assert(connection_queue(&client, "ACK", 3, false, 2.0));
    assert(connection_queue(&client, "OLD", 3, true, 3.0));
    assert(connection_flush(&client, 3, 4.0));
    expect_received(peer, "ACK", 3);
    assert(connection_queue(&client, "NEW", 3, true, 5.0));
    expect_output(&client, "NEW"); /* sent == MENU offset is still replaceable */
    assert(client.output_progress_at == 4.0);
    assert(connection_queue(&client, NULL, 0, true, 6.0));
    assert(connection_queue(&client, "LATEST", 6, true, 7.0));
    expect_output(&client, "LATEST");
    assert(connection_flush(&client, 2, 8.0));
    expect_received(peer, "LA", 2);
    assert(connection_queue(&client, "END", 3, false, 9.0));
    assert(connection_queue(&client, "NEXT", 4, true, 10.0));
    expect_output(&client, "TESTENDNEXT");
    assert(client.output_progress_at == 8.0);
    assert(connection_flush(&client, SIZE_MAX, 11.0));
    expect_received(peer, "TESTENDNEXT", 11);
    expect_empty(&client);
    char *buffer = client.output;
    size_t capacity = client.output_capacity;
    assert(connection_queue(&client, "END", 3, false, 12.0));
    assert(client.output == buffer && client.output_capacity == capacity);
    assert(client.output_progress_at == 12.0);
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void pending_output_limit(void) {
    Connection client;
    static char full[CONNECTION_OUTPUT_LIMIT];
    memset(full, 'm', sizeof(full));
    int peer = connected(&client, 1.0);
    assert(connection_queue(&client, full, sizeof(full), true, 2.0));
    assert(connection_queue(&client, full, sizeof(full), true, 30.0));
    assert(connection_pending(&client) == sizeof(full));
    assert(client.output_capacity <= CONNECTION_OUTPUT_LIMIT);
    assert(client.output_progress_at == 2.0);
    assert(!connection_queue(&client, "x", 1, false, 31.0));
    assert(client.remove && connection_pending(&client) == sizeof(full));
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 40.0);
    assert(connection_queue(&client, full, sizeof(full), false, 41.0));
    assert(connection_flush(&client, 16, 42.0));
    expect_received(peer, full, 16);
    assert(connection_queue(&client, full, 16, false, 43.0));
    assert(client.sent == 0 && connection_pending(&client) == sizeof(full));
    assert(client.output_size == sizeof(full) && client.output_capacity <= sizeof(full));
    assert(client.output_progress_at == 42.0);
    assert(!connection_queue(&client, "x", SIZE_MAX, false, 44.0));
    assert(client.remove && connection_pending(&client) == sizeof(full));
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 50.0);
    assert(connection_queue(&client, full, sizeof(full), true, 51.0));
    assert(connection_flush(&client, 1, 52.0));
    expect_received(peer, full, 1);
    assert(!connection_queue(&client, full, sizeof(full), true, 53.0));
    assert(client.remove && connection_pending(&client) == sizeof(full) - 1);
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void partial_sends_and_backpressure(void) {
    Connection client;
    int peer = connected(&client, 1.0);
    int send_buffer = 4096;
    assert(setsockopt(client.fd, SOL_SOCKET, SO_SNDBUF,
                      &send_buffer, sizeof(send_buffer)) == 0);
    static char payload[CONNECTION_OUTPUT_LIMIT];
    for (size_t i = 0; i < sizeof(payload); ++i) payload[i] = (char)(i % 127);
    assert(connection_queue(&client, payload, sizeof(payload), false, 2.0));
    assert(connection_flush(&client, 0, 3.0));
    assert(connection_pending(&client) == sizeof(payload));
    assert(client.output_progress_at == 2.0);
    assert(connection_flush(&client, SIZE_MAX, 4.0));
    size_t pending = connection_pending(&client);
    assert(pending > 0 && pending < sizeof(payload));
    assert(client.output_progress_at == 4.0);
    assert(connection_flush(&client, SIZE_MAX, 30.0));
    assert(connection_pending(&client) == pending && !client.remove);
    assert(client.output_progress_at == 4.0); /* EAGAIN is not progress */
    size_t received = sizeof(payload) - pending;
    expect_received(peer, payload, received);
    assert(shutdown(peer, SHUT_WR) == 0);
    client.read_closed = true; /* pending replies still drain after read EOF */
    while (connection_pending(&client) != 0) {
        size_t before = connection_pending(&client);
        assert(connection_flush(&client, 997, 31.0));
        size_t written = before - connection_pending(&client);
        assert(written > 0 && written <= 997);
        expect_received(peer, payload + received, written);
        received += written;
    }
    assert(received == sizeof(payload));
    assert(client.output_progress_at == 31.0);
    expect_empty(&client);
    assert(client.output != NULL && client.output_capacity <= CONNECTION_OUTPUT_LIMIT);
    assert(connection_flush(&client, SIZE_MAX, 40.0));
    assert(client.output_progress_at == 31.0);
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void send_errors_and_closed_connections(void) {
    Connection client;
    int peer = connected(&client, 1.0);
    assert(signal(SIGPIPE, SIG_DFL) != SIG_ERR);
    assert(close(peer) == 0);
    assert(connection_queue(&client, "ACK", 3, false, 2.0));
    assert(!connection_flush(&client, 3, 3.0));
    assert(client.remove && client.output_progress_at == 2.0);
    assert(fcntl(client.fd, F_GETFD) >= 0);
    assert(!connection_queue(&client, NULL, 0, false, 4.0));
    connection_destroy(&client);
    assert(!connection_queue(&client, "ACK", 3, false, 5.0));
    assert(!connection_queue(&client, NULL, 0, true, 5.0));
}

static void fd_zero_and_idempotent_close(void) {
    pid_t child = fork();
    assert(child >= 0);
    if (child == 0) {
        Connection client;
        int sockets[2];
        assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
        if (sockets[1] == STDIN_FILENO) {
            int swap = sockets[0];
            sockets[0] = sockets[1];
            sockets[1] = swap;
        }
        if (sockets[0] != STDIN_FILENO) {
            assert(dup2(sockets[0], STDIN_FILENO) == STDIN_FILENO);
            assert(close(sockets[0]) == 0);
        }
        connection_init(&client, STDIN_FILENO, 1.0);
        assert(connection_queue(&client, "0", 1, false, 2.0));
        assert(connection_flush(&client, 1, 3.0));
        expect_received(sockets[1], "0", 1);
        assert(connection_append_input(&client, "x", 1, 4.0));
        connection_close(&client);
        assert(client.fd == -1);
        assert(fcntl(STDIN_FILENO, F_GETFD) == -1 && errno == EBADF);
        int reused = open("/dev/null", O_RDONLY);
        assert(reused == STDIN_FILENO);
        connection_close(&client);
        connection_destroy(&client);
        connection_destroy(&client);
        assert(fcntl(reused, F_GETFD) >= 0);
        assert(close(reused) == 0 && close(sockets[1]) == 0);
        _exit(0);
    }
    int status = 0;
    assert(waitpid(child, &status, 0) == child);
    assert(WIFEXITED(status) && WEXITSTATUS(status) == 0);
}

static void lobby_rate_and_clock(void) {
    Connection client;
    connection_init(&client, -1, 10.0);
    for (int i = 0; i < 12; ++i) assert(connection_allow_lobby_action(&client, 10.0));
    assert(!connection_allow_lobby_action(&client, 10.0));
    assert(!connection_allow_lobby_action(&client, 10.0625));
    assert(connection_allow_lobby_action(&client, 10.125));
    assert(!connection_allow_lobby_action(&client, 10.125));
    assert(connection_allow_lobby_action(&client, 10.25));
    assert(connection_allow_lobby_action(&client, 10.25));
    assert(!connection_allow_lobby_action(&client, 10.25));
    for (int i = 0; i < 12; ++i) assert(connection_allow_lobby_action(&client, 100.0));
    assert(!connection_allow_lobby_action(&client, 100.0));
    connection_destroy(&client);

    struct timespec before, after;
    assert(clock_gettime(CLOCK_MONOTONIC, &before) == 0);
    double now = monotonic_seconds();
    assert(clock_gettime(CLOCK_MONOTONIC, &after) == 0);
    assert(now >= (double)before.tv_sec + (double)before.tv_nsec / 1e9);
    assert(now <= (double)after.tv_sec + (double)after.tv_nsec / 1e9);
}

#ifdef CONNECTION_TEST_FAULTS
static void allocation_failure_preserves_ownership(void) {
    Connection client;
    static char large[CONNECTION_INPUT_LIMIT];
    memset(large, 'g', sizeof(large));
    int peer = connected(&client, 1.0);
    fail_allocation = true;
    assert(!connection_append_input(&client, "x", 1, 2.0));
    assert(client.remove && client.input == NULL && client.input_size == 0);
    assert(client.input_capacity == 0 && client.frame_started_at == 0.0);
    assert(fcntl(client.fd, F_GETFD) >= 0);
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 3.0);
    assert(connection_append_input(&client, "OLD", 3, 4.0));
    char *buffer = client.input;
    size_t capacity = client.input_capacity;
    assert(capacity < sizeof(large));
    fail_allocation = true;
    assert(!connection_append_input(&client, large, sizeof(large) - 3, 5.0));
    assert(client.remove && client.input == buffer && client.input_capacity == capacity);
    assert(client.input_size == 3 && memcmp(client.input, "OLD", 3) == 0);
    assert(client.frame_started_at == 4.0 && fcntl(client.fd, F_GETFD) >= 0);
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 6.0);
    fail_allocation = true;
    assert(!connection_queue(&client, "MENU", 4, true, 7.0));
    assert(client.remove && client.output == NULL && client.output_capacity == 0);
    expect_empty(&client);
    assert(client.output_progress_at == 6.0 && fcntl(client.fd, F_GETFD) >= 0);
    connection_destroy(&client);
    assert(close(peer) == 0);

    peer = connected(&client, 8.0);
    assert(connection_queue(&client, "ACK", 3, false, 9.0));
    assert(connection_queue(&client, "OLD", 3, true, 10.0));
    assert(connection_flush(&client, 2, 11.0));
    expect_received(peer, "AC", 2);
    buffer = client.output;
    capacity = client.output_capacity;
    assert(capacity < sizeof(large));
    fail_allocation = true;
    assert(!connection_queue(&client, large, sizeof(large), true, 12.0));
    assert(client.remove && client.output == buffer && client.output_capacity == capacity);
    expect_output(&client, "ACKOLD");
    assert(client.sent == 2 && connection_pending(&client) == 4);
    assert(client.lobby_offset == 3 && client.lobby_length == 3);
    assert(client.output_progress_at == 11.0 && fcntl(client.fd, F_GETFD) >= 0);
    connection_destroy(&client);
    assert(close(peer) == 0);
}

static void interrupted_send_retries_without_losing_budget(void) {
    Connection client;
    int peer = connected(&client, 1.0);
    assert(connection_queue(&client, "ACKMENU", 7, false, 2.0));
    send_interruptions = 2;
    assert(connection_flush(&client, 3, 3.0));
    assert(!client.remove && connection_pending(&client) == 4);
    assert(client.output_progress_at == 3.0);
    expect_received(peer, "ACK", 3);
    assert(connection_flush(&client, SIZE_MAX, 4.0));
    expect_received(peer, "MENU", 4);
    expect_empty(&client);
    connection_destroy(&client);
    assert(close(peer) == 0);
}
#endif

int main(void) {
    alarm(30);
    original_regressions();
    input_bounds_and_deadlines();
    replacement_boundaries();
    pending_output_limit();
    partial_sends_and_backpressure();
    send_errors_and_closed_connections();
    fd_zero_and_idempotent_close();
    lobby_rate_and_clock();
#ifdef CONNECTION_TEST_FAULTS
    allocation_failure_preserves_ownership();
    interrupted_send_retries_without_losing_budget();
#endif
    alarm(0);
    puts("transport_regression: all scenarios passed");
    return 0;
}
