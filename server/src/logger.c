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
    LOG_MAX_BYTES = 2 * 1024 * 1024
};
_Static_assert(RECORD_BYTES <= PIPE_BUF, "logger records must fit atomically in a pipe");

static int channel = -1;
static pid_t writer_pid = -1;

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
    int file_fd = open("server.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0666);
    struct stat st;
    bool regular_file = file_fd >= 0 && fstat(file_fd, &st) == 0 && S_ISREG(st.st_mode);
    uint64_t file_bytes = regular_file && st.st_size > 0 ? (uint64_t)st.st_size : 0;
    char input[PIPE_BUF];
    char line[LINE_BYTES];
    size_t line_size = 0;
    bool have_destination = false;
    bool to_stderr = false;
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
            if (!have_destination) {
                to_stderr = value == 1;
                have_destination = true;
                continue;
            }
            if (!discarding) {
                if (line_size == sizeof(line)) {
                    discarding = true;
                } else {
                    line[line_size++] = value;
                }
            }
            if (value == '\n') {
                if (!discarding && line_size > 0) {
                    if (file_fd >= 0) {
                        if (regular_file && file_bytes > 0 &&
                            file_bytes + (uint64_t)line_size > (uint64_t)LOG_MAX_BYTES) {
                            if (rename("server.log", "server.log.1") == 0) {
                                close(file_fd);
                                file_fd = open("server.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0666);
                                regular_file = file_fd >= 0 && fstat(file_fd, &st) == 0 && S_ISREG(st.st_mode);
                                file_bytes = regular_file && st.st_size > 0 ? (uint64_t)st.st_size : 0;
                            } else {
                                /* Keep appending to the open log rather than truncating it. */
                                regular_file = false;
                            }
                        }
                        if (file_fd >= 0 && write_all(file_fd, line, line_size)) {
                            file_bytes += (uint64_t)line_size;
                        }
                    }
                    (void)write_all(to_stderr ? STDERR_FILENO : STDOUT_FILENO,
                                    line, line_size);
                }
                have_destination = false;
                line_size = 0;
                discarding = false;
            }
        }
    }
    close(read_fd);
    if (file_fd >= 0) {
        close(file_fd);
    }
    _exit(0);
}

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

void logger_info(const char *message)
{
    log_line("INFO", message, false);
}

void logger_warn(const char *message)
{
    log_line("WARN", message, false);
}

void logger_error(const char *message)
{
    log_line("ERROR", message, true);
}

void logger_event(const char *event, const char *login, const char *room)
{
    if (channel < 0) return;
    char message[MESSAGE_BYTES + 1];
    int length = snprintf(message, sizeof(message), "%s user=%s room=%s", event,
                          login ? login : "-", room ? room : "GENERAL");
    if (length >= 0) logger_info(message);
}
