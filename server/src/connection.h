/**
 * @file connection.h
 * @brief Per-client nonblocking TCP connection state, bounded buffers, and rate-limit API.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef SERVER_CONNECTION_H
#define SERVER_CONNECTION_H

#include <stdbool.h>
#include <stddef.h>

enum {
    CONNECTION_INPUT_LIMIT = 64 * 1024,
    CONNECTION_OUTPUT_LIMIT = 256 * 1024
};

struct Session;

typedef struct Connection {
    int fd;
    struct Session *session;
    char *input, *output;
    size_t input_size, input_capacity, output_size, output_capacity;
    size_t sent, lobby_offset, lobby_length;
    unsigned invalid_messages;
    bool registered_account, remove, read_closed;
    double accepted_at, frame_started_at, output_progress_at;
    double lobby_tokens, lobby_rate_updated;
} Connection;

/* The event loop owns a stable, noncopied Connection and its nonblocking fd.
 * Buffers are byte spans, not NUL-terminated strings; session is borrowed.
 * Initialize once before use. Destroy before reinitializing a live connection.
 * All now arguments use the same monotonic clock. */
void connection_init(Connection *connection, int fd, double now);
void connection_close(Connection *connection);
void connection_destroy(Connection *connection);

/* Data must not alias the connection's buffers; NULL is allowed for length 0.
 * Allocation/limit failures set remove and retain fd ownership for cleanup. */
bool connection_append_input(Connection *connection, const char *data,
                             size_t length, double now);
void connection_consume_input(Connection *connection, size_t length, double now);
size_t connection_pending(const Connection *connection);

/* Replace only the last wholly unsent MENU, preserving intervening messages.
 * lobby_length == 0 (and lobby_offset == SIZE_MAX) means no replaceable MENU.
 * Replacement never advances output_progress_at. */
bool connection_queue(Connection *connection, const char *data, size_t length,
                      bool replace_menu, double now);

/* True includes EAGAIN/budget exhaustion; false marks a failed/removed transport.
 * Successful sends alone advance output_progress_at while output is pending.
 * Draining resets output_size/sent/MENU tracking and retains buffer capacity. */
bool connection_flush(Connection *connection, size_t byte_budget, double now);
bool connection_allow_lobby_action(Connection *connection, double now);
double monotonic_seconds(void);

#endif
