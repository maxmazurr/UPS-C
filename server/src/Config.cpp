#include "Config.hpp"
#include <fstream>
#include <sstream>
#include <charconv>
#include "Utils.hpp"

bool Config::load(const std::string& path) {
    std::ifstream file(path);
    if (!file.is_open()) return false;
    std::string line;
    while (std::getline(file, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream iss(line);
        std::string key, value;
        if (std::getline(iss, key, '=') && std::getline(iss, value))
            data[trim(key)] = trim(value);
    }
    return true;
}

std::string Config::get(const std::string& key, const std::string& def) const {
    auto it = data.find(key);
    return it != data.end() ? it->second : def;
}

int Config::getInt(const std::string& key, int def) const {
    auto it = data.find(key);
    if (it == data.end())
        return def;

    int value = 0;
    const auto& text = it->second;
    auto result = std::from_chars(text.data(), text.data() + text.size(), value);
    return result.ec == std::errc{} && result.ptr == text.data() + text.size() ? value : def;
}

