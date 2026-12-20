/**
 * @file logger.h
 * @brief Asynchronous nonblocking server logging interface (stdout/stderr and server.log).
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef SERVER_LOGGER_H
#define SERVER_LOGGER_H

/* Initialize once, before opening the listener or starting any threads.
 * Installs process-wide SIGPIPE ignore. Explicit shutdown reaps the writer.
 * Logging before init/after shutdown is a no-op. Calls belong to the server
 * thread, not a signal handler. Queue overflow drops records without waiting.
 */
void logger_init(void);
void logger_shutdown(void);

/* Messages are NUL-terminated; at most 512 bytes are logged. Control bytes
 * become spaces. INFO/WARN go to stdout, ERROR to stderr; all go to server.log.
 */
void logger_info(const char *message);
void logger_warn(const char *message);
void logger_error(const char *message);
/* State transitions include player/room identity, never credentials or payloads. */
void logger_event(const char *event, const char *login, const char *room);

#endif
