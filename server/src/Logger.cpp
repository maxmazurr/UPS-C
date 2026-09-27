#include "Logger.hpp"
#include "Utils.hpp"

#include <ctime>
#include <iostream>

/**
 * @brief Constructs the Logger object and opens the log file for writing.
 */
Logger::Logger() {
    file.open("server.log", std::ios::app);
}

/**
 * @brief Destructor that closes the log file.
 */
Logger::~Logger() {
    if (file.is_open()) {
        file.close();
    }
}

/**
 * @brief Returns the singleton instance of the Logger.
 */
Logger& Logger::instance() {
    static Logger logger;
    return logger;
}

/**
 * @brief Generates a timestamp string for the current time.
 */
std::string Logger::timestamp() {
    time_t now = time(nullptr);
    char buffer[32];
    strftime(buffer, sizeof(buffer), "%Y-%m-%d %H:%M:%S", localtime(&now));
    return buffer;
}

/**
 * @brief Internal helper that sanitizes and prints a log line.
 */
void Logger::logLine(const std::string& level,
                     const std::string& msg,
                     std::ostream& stream)
{
    std::lock_guard<std::mutex> lock(mtx);

    std::string cleanMsg = trimEndOfLine(msg);
    std::string line = "[" + level + "] " + timestamp() + " " + cleanMsg;

    stream << line << std::endl;

    if (file.is_open()) {
        file << line << std::endl;
    }
}

/**
 * @brief Logs an informational message.
 */
void Logger::info(const std::string& msg) {
    logLine("INFO", msg, std::cout);
}

/**
 * @brief Logs a warning message.
 */
void Logger::warn(const std::string& msg) {
    logLine("WARN", msg, std::cout);
}

/**
 * @brief Logs an error message.
 */
void Logger::error(const std::string& msg) {
    logLine("ERROR", msg, std::cerr);
}
