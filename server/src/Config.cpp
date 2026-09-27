#include "Config.hpp"
#include <fstream>
#include <sstream>

bool Config::load(const std::string& path) {
    std::ifstream file(path);
    if (!file.is_open()) return false;
    std::string line;
    while (std::getline(file, line)) {
        if (line.empty() || line[0] == '#') continue;
        std::istringstream iss(line);
        std::string key, value;
        if (std::getline(iss, key, '=') && std::getline(iss, value))
            data[key] = value;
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

    try {
        return std::stoi(it->second);
    }
    catch (const std::exception&) {
        return def;
    }
}

