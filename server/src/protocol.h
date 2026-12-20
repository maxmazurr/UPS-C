/**
 * @file protocol.h
 * @brief HHTTT text framing constants, header parser, frame encoder, and field validators.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef SERVER_PROTOCOL_H
#define SERVER_PROTOCOL_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
    PROTOCOL_HEADER_SIZE = 11,
    PROTOCOL_MAX_PAYLOAD = 9999,
    PROTOCOL_MAX_FRAME = PROTOCOL_HEADER_SIZE + PROTOCOL_MAX_PAYLOAD + 1
};

typedef struct {
    const char *data;
    size_t size;
} Field;

/* All byte spans have explicit lengths; NULL data is allowed only at length 0.
 * The caller owns all buffers. No function allocates memory. */

/* Check available header bytes immediately: -1 invalid, 0 incomplete, 1 valid.
 * Both output pointers are required and change only on 1. Body/LF are not read.
 * Numeric opcodes 00..99 are valid here; command dispatch checks their meaning. */
int protocol_header(const char *data, size_t size, int *opcode,
                    size_t *payload_size);

/* Encode a server frame, including LF outside the payload length, without NUL.
 * Return bytes written or 0 on error (destination unchanged). Overlap is allowed. */
size_t protocol_encode(char *dest, size_t capacity, int opcode,
                       const char *payload, size_t length);

/* Borrow slices of data, preserving all empty fields, including a trailing one.
 * Empty input yields one empty field. SIZE_MAX means invalid arguments or too
 * few slots; on error, earlier slots may have been filled and must be ignored. */
size_t protocol_split(const char *data, size_t length, Field *fields,
                      size_t capacity);

/* text is a NUL-terminated string; f need not be. */
bool field_equal(Field f, const char *text);

/* Nonempty printable ASCII, bounded by limit; reject edge spaces and ";[],". */
bool field_valid(Field f, size_t limit);

/* Copy and append NUL. Reject embedded NUL or insufficient space without writes.
 * Empty fields and overlapping source/destination are allowed. */
bool field_copy(Field f, char *dest, size_t cap);

/* Full signed decimal int: optional '-', no '+', whitespace or suffixes.
 * out is required and remains unchanged on error. */
bool field_int(Field f, int *out);

#endif
