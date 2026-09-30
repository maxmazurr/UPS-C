#include "Logger.hpp"

#include <cerrno>
#include <climits>
#include <csignal>
#include <ctime>
#include <fcntl.h>
#include <string>
#include <sys/prctl.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

namespace {
constexpr size_t kMessageBytes = 512;
constexpr size_t kLineBytes = 8 + 1 + 19 + 1 + kMessageBytes + 1;
constexpr size_t kRecordBytes = 1 + kLineBytes;
static_assert(kRecordBytes <= PIPE_BUF, "logger records must fit atomically in a pipe");

bool writeAll(int fd, const char* data, size_t size) {
    size_t written = 0;
    while (written < size) {
        ssize_t result = write(fd, data + written, size - written);
        if (result > 0) {
            written += static_cast<size_t>(result);
        } else if (result < 0 && errno == EINTR) {
            continue;
        } else {
            return false;
        }
    }
    return true;
}

void loggerChild(int readFd, pid_t expectedParent) {
    if (prctl(PR_SET_PDEATHSIG, SIGKILL) < 0 || getppid() != expectedParent) _exit(1);
    int fileFd = open("server.log", O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0666);
    char input[PIPE_BUF];
    char line[kLineBytes];
    size_t lineSize = 0;
    bool haveDestination = false;
    bool toStderr = false;
    bool discarding = false;

    for (;;) {
        ssize_t count = read(readFd, input, sizeof(input));
        if (count == 0) {
            break;
        }
        if (count < 0) {
            if (errno == EINTR) {
                continue;
            }
            break;
        }

        for (ssize_t i = 0; i < count; ++i) {
            char value = input[i];
            if (!haveDestination) {
                toStderr = value == 1;
                haveDestination = true;
                continue;
            }

            if (!discarding) {
                if (lineSize == sizeof(line)) {
                    discarding = true;
                } else {
                    line[lineSize++] = value;
                }
            }

            if (value == '\n') {
                if (!discarding && lineSize > 0) {
                    if (fileFd >= 0) {
                        writeAll(fileFd, line, lineSize);
                    }
                    writeAll(toStderr ? STDERR_FILENO : STDOUT_FILENO, line, lineSize);
                }
                haveDestination = false;
                lineSize = 0;
                discarding = false;
            }
        }
    }

    close(readFd);
    if (fileFd >= 0) {
        close(fileFd);
    }
    _exit(0);
}

bool waitForWriter(pid_t pid, int attempts) {
    for (int i = 0; i < attempts; ++i) {
        int status = 0;
        pid_t result = waitpid(pid, &status, WNOHANG);
        if (result == pid || (result < 0 && errno == ECHILD)) {
            return true;
        }
        if (result < 0 && errno != EINTR) {
            return false;
        }

        timespec pause{0, 10 * 1000 * 1000};
        nanosleep(&pause, nullptr);
    }
    return false;
}
} // namespace

Logger::Logger() {
    struct sigaction ignorePipe{};
    ignorePipe.sa_handler = SIG_IGN;
    sigemptyset(&ignorePipe.sa_mask);
    if (sigaction(SIGPIPE, &ignorePipe, nullptr) < 0) {
        return;
    }

    int descriptors[2];
    if (pipe(descriptors) < 0) {
        return;
    }

    for (int fd : descriptors) {
        int fdFlags = fcntl(fd, F_GETFD);
        if (fdFlags < 0 || fcntl(fd, F_SETFD, fdFlags | FD_CLOEXEC) < 0) {
            close(descriptors[0]);
            close(descriptors[1]);
            return;
        }
    }

    int statusFlags = fcntl(descriptors[1], F_GETFL);
    if (statusFlags < 0 || fcntl(descriptors[1], F_SETFL, statusFlags | O_NONBLOCK) < 0) {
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
        loggerChild(descriptors[0], parent);
    }

    close(descriptors[0]);
    channel = descriptors[1];
    writerPid = static_cast<int>(child);
}

Logger::~Logger() {
    if (channel >= 0) {
        close(channel);
        channel = -1;
    }
    if (writerPid <= 0) {
        return;
    }

    pid_t child = static_cast<pid_t>(writerPid);
    if (!waitForWriter(child, 25)) {
        kill(child, SIGTERM);
        if (!waitForWriter(child, 10)) {
            kill(child, SIGKILL);
            waitForWriter(child, 10);
        }
    }
    writerPid = -1;
}

Logger& Logger::instance() {
    static Logger logger;
    return logger;
}

std::string Logger::timestamp() {
    time_t now = time(nullptr);
    char buffer[32];
    strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", localtime(&now));
    return buffer;
}

void Logger::logLine(const std::string& level,
                     const std::string& msg,
                     bool toStderr) {
    if (channel < 0) {
        return;
    }

    std::string cleanMsg = msg.substr(0, kMessageBytes);
    for (char& c : cleanMsg) {
        if (static_cast<unsigned char>(c) < 32 || c == 127) {
            c = ' ';
        }
    }

    // ponytail: drop when the bounded pipe is full; never wait in the event loop.
    std::string record;
    record.reserve(kRecordBytes);
    record.push_back(toStderr ? 1 : 0);
    record += "[" + level + "] " + timestamp() + " " + cleanMsg + "\n";
    const auto written = write(channel, record.data(), record.size());
    if (written < 0 && errno == EPIPE) {
        close(channel);
        channel = -1;
    }
}

void Logger::info(const std::string& msg) {
    logLine("INFO", msg, false);
}

void Logger::warn(const std::string& msg) {
    logLine("WARN", msg, false);
}

void Logger::error(const std::string& msg) {
    logLine("ERROR", msg, true);
}
