#ifndef SERVER_CONFIG_HPP
#define SERVER_CONFIG_HPP

#include <string>
#include <unordered_map>

/**
 * @brief The Config class handles loading and accessing server configuration values.
 *
 * It reads key-value pairs from a simple text file (e.g., config.txt)
 * where each line is in the format key=value.
 * This configuration is used to set parameters such as IP address,
 * port number, lobby limits, and player limits.
 */
class Config {
private:
    std::unordered_map<std::string, std::string> data; /**< Map storing all key-value pairs from the config file. */

public:
    /**
     * @brief Loads configuration data from a file.
     * @param path Path to the configuration file.
     * @return True if the file was loaded successfully, false otherwise.
     */
    bool load(const std::string& path);

    /**
     * @brief Retrieves a string value from the configuration.
     * @param key The key to search for.
     * @param def Default value to return if the key does not exist.
     * @return The corresponding string value, or the default value if not found.
     */
    std::string get(const std::string& key, const std::string& def = "") const;

    /**
     * @brief Retrieves an integer value from the configuration.
     * @param key The key to search for.
     * @param def Default value to return if the key does not exist or conversion fails.
     * @return The corresponding integer value, or the default value if not found.
     */
    int getInt(const std::string& key, int def = 0) const;
};

#endif // SERVER_CONFIG_HPP
