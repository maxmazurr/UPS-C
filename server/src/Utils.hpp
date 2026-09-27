#ifndef SERVER_UTILS_HPP
#define SERVER_UTILS_HPP

#include <string>
#include <vector>

using std::string;
using std::vector;

/**
 * @brief Trims trailing \r and \n characters from the string.
 */
string trimEndOfLine(const string& str);

/**
 * @brief Trims leading and trailing whitespace, tabs and newlines.
 */
string trim(const string& str);

/**
 * @brief Compares two strings ignoring trailing newlines and whitespace.
 */
bool trimCompare(const string& lhs, const string& rhs);

/**
 * @brief Splits a message by the given delimiter into parts.
 */
vector<string> splitMessage(const string& message, char delimiter = ';');

/**
 * @brief Generates a 4-digit header containing message length.
 */
string generateHeader(int length);

/**
 * @brief Generates a game protocol message (opcode + payload).
 *
 * @param opcode Protocol opcode (usually OPCODE_GAME).
 * @param payload Message payload (without status prefix).
 */
std::string generateGameMessage(const std::string& opcode,
                                const std::string& payload);

/**
 * @brief Generates a formatted response message (base function).
 */
string generateResponse(const string& opcode, bool status, const string& message);

/**
 * @brief Generates a formatted success response.
 */
string generatePositiveResponse(const string& opcode, const string& message);

/**
 * @brief Generates a formatted failure response.
 */
string generateNegativeResponse(const string& opcode, const string& message);

/**
 * @brief Returns true if all vector components are non-empty.
 */
bool areAllComponentsValid(const vector<string>& components);

/**
 * @brief Returns true if the string contains only '0' and '1' characters.
 */
bool isBinaryString(const string& str);

#endif // SERVER_UTILS_HPP
