#ifndef SERVER_LOGGER_HPP
#define SERVER_LOGGER_HPP

#include <string>

// Singleton logger with a nonblocking queue to an isolated sink process.
class Logger {
private:
    int channel = -1;
    int writerPid = -1;
    Logger();
    ~Logger();
    std::string timestamp();
    void logLine(const std::string& level,
                 const std::string& msg,
                 bool toStderr);

public:
    static Logger& instance();
    void info(const std::string& msg);
    void warn(const std::string& msg);
    void error(const std::string& msg);
};

#endif // SERVER_LOGGER_HPP
