/**
 * @file protocol.c
 * @brief Zero-allocation HHTTT frame header validation, encoding, field splitting, and integer parsing.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#include "protocol.h"

#include <limits.h>
#include <string.h>

/* Check "HHTTT", a two-digit opcode and a four-digit length. Available bytes are
 * checked at once, so random data is rejected before a whole header arrives. */
int protocol_header(const char *data, size_t size, int *opcode,
                    size_t *payload_size) {
    if ((!data && size) || !opcode || !payload_size) return -1;

    const char magic[] = "HHTTT";
    const size_t available = size < PROTOCOL_HEADER_SIZE ? size : PROTOCOL_HEADER_SIZE;
    for (size_t i = 0; i < available; ++i) {
        const unsigned char c = (unsigned char)data[i];
        if (i < sizeof(magic) - 1) {
            if (c != (unsigned char)magic[i]) return -1;
        } else if (c < '0' || c > '9') {
            return -1;
        }
    }
    if (size < PROTOCOL_HEADER_SIZE) return 0;

    size_t length = 0;
    for (size_t i = 7; i < PROTOCOL_HEADER_SIZE; ++i)
        length = length * 10 + (size_t)(data[i] - '0');
    *opcode = (data[5] - '0') * 10 + (data[6] - '0');
    *payload_size = length;
    return 1;
}

/* Write the header, the payload and the final
 * LF, which the length field does not count. */
size_t protocol_encode(char *dest, size_t capacity, int opcode,
                       const char *payload, size_t length) {
    if (!dest || opcode < 0 || opcode > 99 || length > PROTOCOL_MAX_PAYLOAD ||
        (!payload && length)) return 0;
    const size_t frame_size = PROTOCOL_HEADER_SIZE + length + 1;
    if (capacity < frame_size) return 0;

    /* Move payload before writing the header, including when buffers overlap. */
    if (length) memmove(dest + PROTOCOL_HEADER_SIZE, payload, length);
    memcpy(dest, "HHTTT", 5);
    dest[5] = (char)('0' + opcode / 10);
    dest[6] = (char)('0' + opcode % 10);
    size_t remaining = length;
    for (size_t i = PROTOCOL_HEADER_SIZE; i > 7; --i) {
        dest[i - 1] = (char)('0' + remaining % 10);
        remaining /= 10;
    }
    dest[frame_size - 1] = '\n';
    return frame_size;
}

/* Cut the payload at every ';' into fields that point into the original data. */
size_t protocol_split(const char *data, size_t length, Field *fields,
                      size_t capacity) {
    if ((!data && length) || !fields || !capacity) return SIZE_MAX;
    size_t count = 0;
    size_t start = 0;
    for (size_t i = 0; i < length; ++i) {
        if (data[i] != ';') continue;
        if (count == capacity) return SIZE_MAX;
        fields[count++] = (Field){data + start, i - start};
        start = i + 1;
    }
    if (count == capacity) return SIZE_MAX;
    fields[count++] = (Field){data ? data + start : NULL, length - start};
    return count;
}

/* Compare a field, which has no terminating NUL, with a C string. */
bool field_equal(Field f, const char *text) {
    return text && (f.data || !f.size) && strlen(text) == f.size &&
        (!f.size || memcmp(f.data, text, f.size) == 0);
}

/* Check a name, password or room sent by the client: printable
 * ASCII of limited length, without separators and edge spaces. */
bool field_valid(Field f, size_t limit) {
    if (!f.data || !f.size || f.size > limit ||
        f.data[0] == ' ' || f.data[f.size - 1] == ' ') return false;
    for (size_t i = 0; i < f.size; ++i) {
        const unsigned char c = (unsigned char)f.data[i];
        if (c < 32 || c > 126 || c == ';' || c == '[' || c == ']' || c == ',')
            return false;
    }
    return true;
}

/* Copy a field into a fixed-size array and terminate it. */
bool field_copy(Field f, char *dest, size_t cap) {
    if (!dest || (!f.data && f.size) || f.size >= cap ||
        (f.size && memchr(f.data, '\0', f.size))) return false;
    if (f.size) memmove(dest, f.data, f.size);
    dest[f.size] = '\0';
    return true;
}

/* Strict decimal number: unlike atoi it rejects
 * spaces, '+', trailing text and overflow. */
bool field_int(Field f, int *out) {
    if (!out || !f.data || !f.size) return false;
    const bool negative = f.data[0] == '-';
    size_t i = negative ? 1 : 0;
    if (i == f.size) return false;

    /* Accumulate negatively so INT_MIN never needs to be negated. */
    const int limit = negative ? INT_MIN : -INT_MAX;
    int value = 0;
    for (; i < f.size; ++i) {
        const unsigned char c = (unsigned char)f.data[i];
        if (c < '0' || c > '9' || value < limit / 10) return false;
        const int digit = c - '0';
        value *= 10;
        if (value < limit + digit) return false;
        value -= digit;
    }
    *out = negative ? value : -value;
    return true;
}
