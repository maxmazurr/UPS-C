/**
 * @file logger.c
 * @brief Isolated pipe-backed logger child process with sanitization and 2 MiB log rotation.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#define _POSIX_C_SOURCE 200809L
#include "logger.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/prctl.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum {
    MESSAGE_BYTES = 512,
    LINE_BYTES = 8 + 19 + 1 + MESSAGE_BYTES + 1,
    RECORD_BYTES = 1 + LINE_BYTES,
    LOG_MAX_BYTES = 2 * 1024 * 1024,
    LOG_ROTATE_RETRY_SECONDS = 1
};
_Static_assert(RECORD_BYTES <= PIPE_BUF, "logger records must fit atomically in a pipe");

static int channel = -1;
static pid_t writer_pid = -1;

/* Whole monotonic seconds used to throttle retries after a failed rotation. */
static time_t monotonic_sec(void)
{
    struct timespec now;
    return clock_gettime(CLOCK_MONOTONIC, &now) == 0 ? now.tv_sec : 0;
}

/* Write the whole block, continuing after short writes and interrupting signals. */
static bool write_all(int fd, const char *data, size_t size)
{
    size_t written = 0;
    while (written < size) {
        ssize_t result = write(fd, data + written, size - written);
        if (result > 0) {
            written += (size_t)result;
        } else if (result < 0 && errno == EINTR) {
            continue;
        } else {
            return false;
        }
    }
    return true;
}

typedef struct {
    int fd;
    bool regular;
    uint64_t bytes;
    time_t retry_at;
} LogFile;

/* Append to the existing log. Only regular files can be rotated. */
static LogFile open_log_file(void)
{
    LogFile file = { .fd = open("server.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0666) };
    struct stat st;
    if (file.fd >= 0 && fstat(file.fd, &st) == 0 && S_ISREG(st.st_mode)) {
        file.regular = true;
        if (st.st_size > 0) file.bytes = (uint64_t)st.st_size;
    }
    return file;
}

/* Rotate before the next line would take server.log over 2 MiB. */
static void rotate_log_if_needed(LogFile *file, size_t line_size)
{
    if (!file->regular || file->bytes == 0 || file->bytes + line_size <= LOG_MAX_BYTES) {
        return;
    }
    time_t now = monotonic_sec();
    if (now < file->retry_at) {
        return;
    }
    if (rename("server.log", "server.log.1") < 0) {
        /* Keep writing to the open file until rotation succeeds. */
        file->retry_at = now + LOG_ROTATE_RETRY_SECONDS;
        return;
    }
    close(file->fd);
    *file = open_log_file();
}

/* The terminal still gets the record if the file is unavailable. */
static void write_record(LogFile *file, int destination, const char *line, size_t size)
{
    rotate_log_if_needed(file, size);
    if (file->fd >= 0 && write_all(file->fd, line, size)) {
        file->bytes += size;
    }
    (void)write_all(destination, line, size);
}

/* Read records from the pipe in a separate process so a slow disk or
 * terminal cannot block the server. Each record starts with an output flag. */
static void logger_child(int read_fd, pid_t expected_parent)
{
    /* The parent may exit between fork and prctl; check both cases. */
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) < 0 || getppid() != expected_parent) {
        _exit(1);
    }
    /* Leave the terminal's process group (Ctrl-C) and ignore stop signals sent
     * by name (pkill/killall also match this copy): only the server stops on
     * them, and the writer drains the final records and exits at end of input.
     * A stuck writer is still killed by logger_shutdown with SIGKILL. */
    (void)setsid();
    signal(SIGTERM, SIG_IGN);
    signal(SIGINT, SIG_IGN);

    LogFile file = open_log_file();
    char input[PIPE_BUF];
    char line[LINE_BYTES];
    size_t line_size = 0;
    int destination = -1;
    bool discarding = false;

    for (;;) {
        ssize_t count = read(read_fd, input, sizeof(input));
        if (count == 0) {
            break;
        }
        if (count < 0) {
            if (errno == EINTR) {
                continue;
            }
            break;
        }
        for (size_t i = 0; i < (size_t)count; ++i) {
            char value = input[i];
            if (destination < 0) {
                destination = value == 1 ? STDERR_FILENO : STDOUT_FILENO;
                continue;
            }
            if (line_size < sizeof(line)) {
                line[line_size++] = value;
            } else {
                discarding = true;
            }
            if (value != '\n') continue;

            if (!discarding) {
                write_record(&file, destination, line, line_size);
            }
            destination = -1;
            line_size = 0;
            discarding = false;
        }
    }
    close(read_fd);
    if (file.fd >= 0) {
        close(file.fd);
    }
    _exit(0);
}

/* Wait at most attempts * 10 ms for the writer process to end. */
static bool wait_for_writer(pid_t pid, int attempts)
{
    for (int i = 0; i < attempts; ++i) {
        pid_t result = waitpid(pid, NULL, WNOHANG);
        if (result == pid || (result < 0 && errno == ECHILD)) {
            return true;
        }
        if (result < 0 && errno != EINTR) {
            return false;
        }
        const struct timespec pause = { .tv_sec = 0, .tv_nsec = 10000000 };
        (void)nanosleep(&pause, NULL);
    }
    return false;
}

/* Create the pipe and fork the writer process. The server's end of the pipe is
 * nonblocking, so logging never waits. If this fails, the server runs without a log. */
void logger_init(void)
{
    if (channel >= 0 || writer_pid > 0) {
        return;
    }
    struct sigaction ignore_pipe = {0};
    ignore_pipe.sa_handler = SIG_IGN;
    sigemptyset(&ignore_pipe.sa_mask);
    if (sigaction(SIGPIPE, &ignore_pipe, NULL) < 0) {
        return;
    }

    int descriptors[2];
    if (pipe(descriptors) < 0) {
        return;
    }
    for (size_t i = 0; i < 2; ++i) {
        int flags = fcntl(descriptors[i], F_GETFD);
        if (flags < 0 || fcntl(descriptors[i], F_SETFD, flags | FD_CLOEXEC) < 0) {
            close(descriptors[0]);
            close(descriptors[1]);
            return;
        }
    }
    int flags = fcntl(descriptors[1], F_GETFL);
    if (flags < 0 || fcntl(descriptors[1], F_SETFL, flags | O_NONBLOCK) < 0) {
        close(descriptors[0]);
        close(descriptors[1]);
        return;
    }

    pid_t parent = getpid();
    pid_t child = fork();
    if (child < 0) {
        close(descriptors[0]);
        close(descriptors[1]);
        return;
    }
    if (child == 0) {
        close(descriptors[1]);
        logger_child(descriptors[0], parent);
    }
    close(descriptors[0]);
    channel = descriptors[1];
    writer_pid = child;
}

/* Close the pipe, let the writer finish the remaining records and wait for its end. */
void logger_shutdown(void)
{
    if (channel >= 0) {
        close(channel);
        channel = -1;
    }
    if (writer_pid <= 0) {
        return;
    }
    /* At most 350 ms of polling; the writer ignores SIGTERM to drain EOF
     * cleanly, so SIGKILL terminates a sink stuck in blocking I/O. */
    if (!wait_for_writer(writer_pid, 25)) {
        (void)kill(writer_pid, SIGKILL);
        (void)wait_for_writer(writer_pid, 10);
    }
    writer_pid = -1;
}

/* Build one record (output flag, level, time, message) and write it
 * with a single call, so records in the pipe are never mixed or split. */
static void log_line(const char *level, const char *message, bool to_stderr)
{
    if (channel < 0) {
        return;
    }
    time_t now = time(NULL);
    struct tm local;
    char timestamp[20] = "0000-00-00 00:00:00";
    if (localtime_r(&now, &local) != NULL) {
        if (strftime(timestamp, sizeof(timestamp), "%Y-%m-%d %H:%M:%S", &local) == 0) {
            timestamp[0] = '\0';
        }
    }
    char record[RECORD_BYTES + 1];
    record[0] = to_stderr ? 1 : 0;
    int prefix = snprintf(record + 1, sizeof(record) - 1, "[%s] %s ", level, timestamp);
    if (prefix < 0 || (size_t)prefix > LINE_BYTES - MESSAGE_BYTES - 1) {
        return;
    }
    size_t length = 1 + (size_t)prefix;
    if (message != NULL) {
        for (size_t i = 0; i < MESSAGE_BYTES && message[i] != '\0'; ++i) {
            unsigned char ch = (unsigned char)message[i];
            record[length++] = ch < 32 || ch == 127 ? ' ' : (char)ch;
        }
    }
    record[length++] = '\n';

    /* ponytail: the bounded pipe drops overflow; never wait in the event loop. */
    ssize_t written = write(channel, record, length);
    if (written < 0 && errno == EPIPE) {
        close(channel);
        channel = -1;
    }
}

/* Normal events; printed to stdout. */
void logger_info(const char *message)
{
    log_line("INFO", message, false);
}

/* Rejected input and problems the server recovers from; printed to stdout. */
void logger_warn(const char *message)
{
    log_line("WARN", message, false);
}

/* Problems that stop the server or prevent its start; printed to stderr. */
void logger_error(const char *message)
{
    log_line("ERROR", message, true);
}

/* One line for each player or room change: EVENT user=NAME room=ROOM. */
void logger_event(const char *event, const char *login, const char *room)
{
    if (channel < 0) return;
    char message[MESSAGE_BYTES + 1];
    int length = snprintf(message, sizeof(message), "%s user=%s room=%s", event,
                          login ? login : "-", room ? room : "GENERAL");
    if (length >= 0) logger_info(message);
}
