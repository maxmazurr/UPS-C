#ifndef SERVER_LOGGER_HPP
#define SERVER_LOGGER_HPP

#include <iostream>
#include <fstream>
#include <string>
#include <mutex>

/**
 * @brief Thread-safe singleton logger for server-side logging.
 *
 * Provides basic logging facilities (INFO, WARN, ERROR) and writes
 * log messages both to the console and to a persistent log file.
 *
 * All log messages are sanitized internally to ensure that each log
 * entry occupies exactly one line in the output (no embedded newlines).
 */
class Logger {
private:
    std::ofstream file;      /**< Output file stream for writing log messages. */
    std::mutex mtx;          /**< Mutex to ensure thread-safe logging operations. */

    /**
     * @brief Private constructor to prevent direct instantiation.
     *
     * Opens or creates the log file and prepares it for appending log entries.
     */
    Logger();

    /**
     * @brief Private destructor that closes the log file.
     *
     * The destructor is private to enforce the singleton lifetime semantics.
     */
    ~Logger();

    /**
     * @brief Generates a formatted timestamp string for log entries.
     *
     * @return A string representing the current date and time
     *         in the format "YYYY-MM-DD HH:MM:SS".
     */
    std::string timestamp();

    /**
     * @brief Internal helper for writing a sanitized log line.
     *
     * This method removes trailing end-of-line characters from the message,
     * prepends the log level and timestamp, and writes the result to both
     * the console and the log file.
     *
     * @param level Log severity level (e.g. "INFO", "WARN", "ERROR").
     * @param msg   Log message to be written.
     * @param stream Output stream to use for console logging.
     */
    void logLine(const std::string& level,
                 const std::string& msg,
                 std::ostream& stream);

public:
    /**
     * @brief Provides access to the singleton logger instance.
     *
     * @return Reference to the global Logger instance.
     */
    static Logger& instance();

    /**
     * @brief Logs an informational message.
     *
     * @param msg Message describing a normal operational event.
     */
    void info(const std::string& msg);

    /**
     * @brief Logs a warning message.
     *
     * @param msg Message describing a non-fatal abnormal condition.
     */
    void warn(const std::string& msg);

    /**
     * @brief Logs an error message.
     *
     * @param msg Message describing a serious error condition.
     */
    void error(const std::string& msg);
};

#endif // SERVER_LOGGER_HPP
