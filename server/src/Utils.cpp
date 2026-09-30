#include "Utils.hpp"
#include "Constants.hpp"

#include <iostream>
#include <sstream>
#include <iomanip>
#include <algorithm>
#include <stdexcept>

using std::string;
using std::vector;
using std::stringstream;
using std::setw;
using std::setfill;

string trimEndOfLine(const string& str) {
    string trimmed = str;
    while (!trimmed.empty() && (trimmed.back() == '\r' || trimmed.back() == '\n')) {
        trimmed.pop_back();
    }
    return trimmed;
}

string trim(const string &str) {
    size_t first = str.find_first_not_of(" \t\r\n");
    if (first == string::npos)
        return "";
    size_t last = str.find_last_not_of(" \t\r\n");
    return str.substr(first, (last - first + 1));
}

bool areAllComponentsValid(const vector<string>& components) {
    for (const auto& component : components)
        if (component.empty())
            return false;
    return true;
}

bool trimCompare(const string& lhs, const string& rhs) {
    string l = trimEndOfLine(lhs);
    string r = trimEndOfLine(rhs);
    return l == r;
}

vector<string> splitMessage(const string& message, char delimiter) {
    vector<string> parts;
    size_t start = 0;
    for (;;) {
        const size_t end = message.find(delimiter, start);
        parts.push_back(message.substr(start, end == string::npos ? end : end - start));
        if (end == string::npos) break;
        start = end + 1;
    }
    return parts;
}

string generateHeader(int length) {
    if (length < 0 || length > 9999) throw std::length_error("Payload exceeds four-digit frame length");
    stringstream ss;
    ss << setw(4) << setfill('0') << length;
    return ss.str();
}

std::string generateGameMessage(const std::string& opcode,
                                const std::string& payload)
{
    std::string header = generateHeader(payload.size());
    return std::string(VALID_HEADER) + opcode + header + payload + "\n";
}

string generateResponse(const string& opcode, bool status, const string& message) {
    stringstream response;
    string finalMsg = (status ? "1;" : "0;") + message;
    string header = generateHeader(finalMsg.size());
    response << VALID_HEADER << opcode << header << finalMsg << "\n";
    return response.str();
}

string generatePositiveResponse(const string& opcode, const string& message) {
    return generateResponse(opcode, true, message);
}

string generateNegativeResponse(const string& opcode, const string& message) {
    return generateResponse(opcode, false, message);
}

bool isBinaryString(const string& str) {
    return std::all_of(str.begin(), str.end(), [](char c) {
        return c == '0' || c == '1';
    });
}
