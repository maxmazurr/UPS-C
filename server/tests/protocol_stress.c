/* C11 property test, also registered in CTest.
 * From the repository root (Ubuntu/WSL):
 * cc -std=c11 -O1 -g -Wall -Wextra -Wpedantic -Werror
 *    -fsanitize=address,undefined -fno-sanitize-recover=all
 *    -fno-omit-frame-pointer -fno-pie -no-pie -Iserver/src
 *    server/tests/protocol_stress.c server/src/protocol.c server/src/game.c
 *    -o server/build/protocol_stress
 * ASAN_OPTIONS=detect_leaks=1:halt_on_error=1
 * UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 server/build/protocol_stress
 *
 * No random input claims storage it does not own. Except for documented empty
 * NULL spans, all pointers are valid, and required output pointers are supplied.
 * Input copies have exactly the advertised size (no implicit terminator), so
 * ASan can detect overreads. Aliasing tests snapshot the entire backing object.
 * Checks stay enabled even when compiled with NDEBUG.
 */
#include "protocol.h"
#include "game.h"

#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define SEED UINT32_C(0xb7f1411d)
#define ARRAY_COUNT(a) (sizeof(a) / sizeof((a)[0]))
enum { GUARD = 16, RANDOM_CASES = 50000 };
static uint32_t rng = SEED;
static const char *stage = "setup";
static uint64_t trial, checks, total_cases;

static void fail(const char *expression, int line) {
    fprintf(stderr, "FAIL seed=0x%08" PRIx32 " stage=%s case=%" PRIu64
            " rng=0x%08" PRIx32 " line=%d: %s\n",
            SEED, stage, trial, rng, line, expression);
    exit(EXIT_FAILURE);
}
#define CHECK(expression) do { ++checks; if (!(expression)) fail(#expression, __LINE__); } while (0)

/* Fixed-width arithmetic makes the random stream independent of libc rand(). */
static uint32_t random32(void) {
    rng ^= rng << 13;
    rng ^= rng >> 17;
    rng ^= rng << 5;
    return rng;
}

static size_t pick(size_t count) {
    CHECK(count != 0 && count <= UINT32_MAX);
    return random32() % count;
}

static void *allocate(size_t size) {
    void *data = malloc(size ? size : 1);
    CHECK(data != NULL);
    return data;
}

static char *span(const char *source, size_t size) {
    if (!source && !size) return NULL;
    char *data = allocate(size);
    if (size) memcpy(data, source, size);
    return data;
}

static void random_bytes(char *data, size_t size) {
    for (size_t i = 0; i < size; ++i) data[i] = (char)random32();
}

static void begin(const char *name, uint32_t salt) {
    stage = name;
    trial = 0;
    rng = SEED ^ salt;
}

static void finish(void) {
    printf("PASS %-14s cases=%" PRIu64 "\n", stage, trial);
    total_cases += trial;
}

/* Different machinery from the production digit-accumulation parser. */
static int reference_header(const char *data, size_t size, int *opcode, size_t *length) {
    const size_t magic_size = size < 5 ? size : 5;
    if (magic_size && memcmp(data, "HHTTT", magic_size) != 0) return -1;
    for (size_t i = 5; i < size && i < 11; ++i)
        if (!memchr("0123456789", (unsigned char)data[i], 10)) return -1;
    if (size < 11) return 0;
    char digits[7];
    memcpy(digits, data + 5, 6);
    digits[6] = '\0';
    unsigned int op, len;
    CHECK(sscanf(digits, "%2u%4u", &op, &len) == 2);
    *opcode = (int)op;
    *length = len;
    return 1;
}

static uint64_t header_results[3];
static void check_header(const char *source, size_t size) {
    ++trial;
    char *data = span(source, size);
    struct { int before, value, after; } op = {12345, -73, 67890};
    struct { size_t before, value, after; } len = {12345, SIZE_MAX, 67890};
    int expected_op = -73;
    size_t expected_len = SIZE_MAX;
    int expected = reference_header(data, size, &expected_op, &expected_len);
    CHECK(protocol_header(data, size, &op.value, &len.value) == expected);
    CHECK(op.value == expected_op && len.value == expected_len);
    CHECK(op.before == 12345 && op.after == 67890);
    CHECK(len.before == 12345 && len.after == 67890);
    CHECK(!size || memcmp(data, source, size) == 0);
    ++header_results[expected + 1];
    free(data);
}

static void test_headers(void) {
    begin("header", 1);
    CHECK(PROTOCOL_HEADER_SIZE == 11 && PROTOCOL_MAX_PAYLOAD == 9999);
    CHECK(PROTOCOL_MAX_FRAME == 10011);
    check_header(NULL, 0);
    char header[12];
    /* Exhaust the entire numeric header domain, including unknown opcodes. */
    for (int op = 0; op <= 99; ++op)
        for (size_t len = 0; len <= 9999; ++len) {
            CHECK(snprintf(header, sizeof(header), "HHTTT%02d%04zu", op, len) == 11);
            check_header(header, 11);
        }
    /* All 256 byte values at every position, at every partial-header length.
     * A bad byte beyond the available prefix must not affect the result. */
    for (size_t position = 0; position < 11; ++position)
        for (unsigned int byte = 0; byte <= 255; ++byte) {
            memcpy(header, "HHTTT069999", 11);
            header[position] = (char)byte;
            for (size_t size = 0; size <= 11; ++size) check_header(header, size);
        }
    char bytes[160];
    for (size_t i = 0; i < RANDOM_CASES; ++i) {
        random_bytes(bytes, sizeof(bytes));
        if (i % 4 != 0) {
            CHECK(snprintf(header, sizeof(header), "HHTTT%02d%04zu",
                           (int)pick(100), pick(10000)) == 11);
            memcpy(bytes, header, 11);
        }
        if (i % 4 == 2) bytes[pick(11)] = (char)random32();
        size_t size = i % 2 ? pick(12) : 11 + pick(sizeof(bytes) - 10);
        check_header(bytes, size); /* Body bytes, including NUL/LF, are ignored. */
    }
    finish();
    printf("  invalid=%" PRIu64 " incomplete=%" PRIu64 " valid=%" PRIu64 "\n",
           header_results[0], header_results[1], header_results[2]);
}

static uint64_t encode_ok, encode_rejected, encode_alias;
static void check_encode(const char *source, size_t size, int opcode,
                         size_t capacity, bool alias, int shift) {
    ++trial;
    const size_t frame_size = 12 + size;
    const bool expected_ok = opcode >= 0 && opcode <= 99 && size <= 9999 && capacity >= frame_size;
    const size_t dest_at = GUARD + (alias && shift < 0 ? (size_t)-shift : 0);
    const size_t src_at = alias ? (size_t)((ptrdiff_t)dest_at + shift) : 0;
    size_t storage_size = dest_at + capacity;
    if (alias && src_at + size > storage_size) storage_size = src_at + size;
    storage_size += GUARD;
    char *storage = allocate(storage_size), *expected = allocate(storage_size);
    char *separate = alias ? NULL : span(source, size);
    memset(storage, 0xa7, storage_size);
    if (alias && size) memcpy(storage + src_at, source, size);
    memcpy(expected, storage, storage_size);
    if (expected_ok) {
        char header[12];
        CHECK(snprintf(header, sizeof(header), "HHTTT%02d%04zu", opcode, size) == 11);
        memcpy(expected + dest_at, header, 11);
        if (size) memcpy(expected + dest_at + 11, source, size);
        expected[dest_at + frame_size - 1] = '\n';
    }
    const char *payload = alias ? storage + src_at : separate;
    CHECK(protocol_encode(storage + dest_at, capacity, opcode, payload, size) ==
          (expected_ok ? frame_size : 0));
    /* Includes prefix, suffix, unused capacity and any aliased source-only area. */
    CHECK(memcmp(storage, expected, storage_size) == 0);
    if (!alias && size) CHECK(memcmp(separate, source, size) == 0);
    if (expected_ok) {
        int parsed = -1;
        size_t length = SIZE_MAX;
        CHECK(protocol_header(storage + dest_at, frame_size, &parsed, &length) == 1);
        CHECK(parsed == opcode && length == size);
        ++encode_ok;
    } else ++encode_rejected;
    if (alias) ++encode_alias;
    free(separate);
    free(expected);
    free(storage);
}

static void test_encode(void) {
    begin("encode", 2);
    char payload[10001];
    random_bytes(payload, sizeof(payload));
    check_encode(NULL, 0, 0, 12, false, 0);
    /* Every representable payload length, exact destination capacities. */
    for (size_t len = 0; len <= 9999; ++len)
        check_encode(payload, len, (int)(len % 100), len + 12, false, 0);
    const size_t lengths[] = {0, 1, 9, 10, 11, 12, 99, 100, 999, 1000, 9998, 9999};
    const int shifts[] = {-19, -11, -1, 0, 1, 10, 11, 12, 19};
    for (int op = 0; op <= 99; ++op)
        for (size_t n = 0; n < ARRAY_COUNT(lengths); ++n)
            for (size_t a = 0; a < ARRAY_COUNT(shifts); ++a) {
                const size_t len = lengths[n];
                check_encode(payload, len, op, len + 12, true, shifts[a]);
                check_encode(payload, len, op, len + 11, true, shifts[a]);
            }
    const int invalid_ops[] = {INT_MIN, -100, -1, 100, 101, INT_MAX};
    for (size_t i = 0; i < ARRAY_COUNT(invalid_ops); ++i)
        check_encode(payload, 16, invalid_ops[i], 28, true, 0);
    check_encode(payload, 10000, 6, 10012, false, 0);
    check_encode(payload, 10001, 6, 10013, true, -1);
    /* All too-small capacities for the maximum valid payload. */
    for (size_t cap = 0; cap < 10011; ++cap)
        check_encode(payload, 9999, 99, cap, false, 0);
    for (size_t i = 0; i < RANDOM_CASES; ++i) {
        size_t len = i % 3 ? pick(257) : pick(sizeof(payload) + 1);
        random_bytes(payload, len);
        int op = i % 7 ? (int)pick(100) : (int)pick(240) - 70;
        size_t cap = i % 3 == 0 ? pick(len + 12) : len + 12 + pick(33);
        check_encode(payload, len, op, cap, i % 2 != 0, (int)pick(81) - 40);
    }
    finish();
    printf("  accepted=%" PRIu64 " rejected=%" PRIu64 " alias=%" PRIu64 "\n",
           encode_ok, encode_rejected, encode_alias);
}

/* memchr-based tokenization, independent of the production delimiter loop. */
static size_t reference_split(const char *data, size_t size, Field *fields) {
    if (!size) { fields[0] = (Field){data, 0}; return 1; }
    const char *cursor = data, *end = data + size;
    size_t count = 0;
    for (;;) {
        const char *separator = memchr(cursor, ';', (size_t)(end - cursor));
        const char *stop = separator ? separator : end;
        fields[count++] = (Field){cursor, (size_t)(stop - cursor)};
        if (!separator) return count;
        cursor = separator + 1;
    }
}

static uint64_t split_ok, split_rejected, split_trailing;
static void check_split(const char *source, size_t size, size_t capacity) {
    ++trial;
    char *data = span(source, size);
    Field *reference = allocate((size + 1) * sizeof(*reference));
    size_t count = reference_split(data, size, reference);
    Field *slots = allocate((capacity + 2) * sizeof(*slots));
    static const char untouched[] = "field-canary";
    for (size_t i = 0; i < capacity + 2; ++i) slots[i] = (Field){untouched, SIZE_MAX - 7};
    CHECK(protocol_split(data, size, slots + 1, capacity) == (count <= capacity ? count : SIZE_MAX));
    CHECK(slots[0].data == untouched && slots[0].size == SIZE_MAX - 7);
    CHECK(slots[capacity + 1].data == untouched && slots[capacity + 1].size == SIZE_MAX - 7);
    if (count <= capacity) {
        size_t consumed = 0;
        for (size_t i = 0; i < count; ++i) {
            CHECK(slots[i + 1].data == reference[i].data && slots[i + 1].size == reference[i].size);
            consumed += slots[i + 1].size;
        }
        CHECK(consumed + count - 1 == size); /* Fields plus separators reconstruct the input. */
        for (size_t i = count; i < capacity; ++i)
            CHECK(slots[i + 1].data == untouched && slots[i + 1].size == SIZE_MAX - 7);
        ++split_ok;
    } else ++split_rejected; /* Partially filled in-range slots are unspecified. */
    CHECK(!size || memcmp(data, source, size) == 0);
    if (size && source[size - 1] == ';') ++split_trailing;
    free(slots);
    free(reference);
    free(data);
}

static void split_capacities(const char *data, size_t size) {
    size_t count = 1;
    for (size_t i = 0; i < size; ++i) if (data[i] == ';') ++count;
    const size_t capacities[] = {0, 1, 4, count - 1, count, count + 1};
    for (size_t i = 0; i < ARRAY_COUNT(capacities); ++i) check_split(data, size, capacities[i]);
}

static void test_split(void) {
    begin("split", 3);
    split_capacities(NULL, 0);
    const char *examples[] = {"", ";", ";;", "a;", ";a", "a;;b;", "a;b;c;d;e"};
    for (size_t i = 0; i < ARRAY_COUNT(examples); ++i)
        split_capacities(examples[i], strlen(examples[i]));
    char data[9999];
    memset(data, ';', sizeof(data));
    split_capacities(data, sizeof(data)); /* 10,000 fields, all empty. */
    memset(data, 'x', sizeof(data));
    split_capacities(data, sizeof(data));
    /* Every small binary/string shape over delimiter, NUL and a literal. */
    size_t combinations = 1;
    for (size_t size = 0; size <= 8; ++size) {
        for (size_t code = 0; code < combinations; ++code) {
            size_t digits = code;
            for (size_t i = 0; i < size; ++i) { data[i] = ";\0a"[digits % 3]; digits /= 3; }
            for (size_t cap = 0; cap <= size + 2; ++cap) check_split(data, size, cap);
        }
        combinations *= 3;
    }
    for (size_t i = 0; i < RANDOM_CASES; ++i) {
        size_t size = i % 10 ? pick(129) : pick(sizeof(data) + 1);
        random_bytes(data, size);
        for (size_t j = 0; j < size; ++j) if (pick(4) == 0) data[j] = ';';
        if (size && i % 2) data[size - 1] = ';';
        split_capacities(data, size);
    }
    finish();
    printf("  accepted=%" PRIu64 " capacity_rejected=%" PRIu64 " trailing_empty=%" PRIu64 "\n",
           split_ok, split_rejected, split_trailing);
}

/* Strict grammar followed by the standard library's independent conversion.
 * The production parser does negative accumulation; this reference does not. */
static bool reference_int(const char *data, size_t size, int *out) {
    if (!size) return false;
    size_t start = data[0] == '-' ? 1 : 0;
    if (start == size) return false;
    for (size_t i = start; i < size; ++i)
        if (!memchr("0123456789", (unsigned char)data[i], 10)) return false;
    char *text = allocate(size + 1);
    memcpy(text, data, size);
    text[size] = '\0';
    char *end;
    errno = 0;
    intmax_t value = strtoimax(text, &end, 10);
    bool ok = errno != ERANGE && end == text + size && value >= INT_MIN && value <= INT_MAX;
    if (ok) *out = (int)value;
    free(text);
    return ok;
}

static uint64_t int_ok, int_rejected;
static void check_int(const char *source, size_t size) {
    ++trial;
    char *data = span(source, size);
    struct { int before, value, after; } actual = {13579, 1234567, 24680};
    int expected = 1234567;
    bool ok = reference_int(data, size, &expected);
    CHECK(field_int((Field){data, size}, &actual.value) == ok);
    CHECK(actual.value == expected);
    CHECK(actual.before == 13579 && actual.after == 24680);
    CHECK(!size || memcmp(data, source, size) == 0);
    if (ok) ++int_ok; else ++int_rejected;
    free(data);
}

static void test_int(void) {
    begin("field_int", 4);
    _Static_assert(INT_MAX < INTMAX_MAX && INT_MIN > INTMAX_MIN, "reference requires wider intmax_t");
    check_int(NULL, 0);
    const char *examples[] = {"", "-", "+", "-0", "000", "-000", "+0", " 1", "1 ",
        "\t1", "1\r", "1\n", "0x1", "1.0", "1e2", "--1", "-+1", "1;2", "1_0"};
    for (size_t i = 0; i < ARRAY_COUNT(examples); ++i) check_int(examples[i], strlen(examples[i]));
    char data[10000];
    const intmax_t centers[] = {INT_MIN, INT_MAX, 0};
    for (size_t c = 0; c < ARRAY_COUNT(centers); ++c)
        for (int delta = -2048; delta <= 2048; ++delta) {
            int length = snprintf(data, sizeof(data), "%" PRIdMAX, centers[c] + delta);
            CHECK(length > 0 && (size_t)length < sizeof(data));
            check_int(data, (size_t)length);
        }
    for (size_t position = 0; position < 11; ++position)
        for (unsigned int byte = 0; byte <= 255; ++byte) {
            memcpy(data, "-2147483648", 11);
            data[position] = (char)byte;
            check_int(data, 11);
        }
    /* Leading zeroes do not imply overflow; long magnitudes and tails do. */
    for (size_t size = 1; size <= 9999; ++size) {
        memset(data, '0', size);
        data[size - 1] = '7';
        check_int(data, size);
        if (size > 1) { data[0] = '-'; check_int(data, size); }
    }
    memset(data, '9', 9999);
    check_int(data, 9999);
    data[0] = '-';
    check_int(data, 9999);
    for (size_t i = 0; i < RANDOM_CASES * 4; ++i) {
        size_t size;
        if (i % 4 < 2) {
            intmax_t value = (intmax_t)random32() - INTMAX_C(2147483648);
            int length = snprintf(data, sizeof(data), "%" PRIdMAX, value);
            CHECK(length > 0 && (size_t)length < sizeof(data));
            size = (size_t)length;
            if (i % 4 == 1) data[pick(size)] = (char)random32();
        } else {
            size = pick(129);
            for (size_t j = 0; j < size; ++j)
                data[j] = i % 4 == 2 ? "0123456789-+ \t\n;x"[pick(18)] : (char)random32();
        }
        check_int(data, size);
    }
    finish();
    printf("  accepted=%" PRIu64 " rejected=%" PRIu64 "\n", int_ok, int_rejected);
}

static bool reference_valid(const char *data, size_t size, size_t limit) {
    if (!size || size > limit) return false;
    for (size_t i = 0; i < size; ++i) {
        unsigned char byte = (unsigned char)data[i];
        if (byte < 32 || byte > 126 || memchr(";[],", byte, 4)) return false;
        if (byte == ' ' && (i == 0 || i + 1 == size)) return false;
    }
    return true;
}

static void check_fields(const char *source, size_t size, size_t limit, const char *text) {
    ++trial;
    char *data = span(source, size);
    CHECK(field_valid((Field){data, size}, limit) == reference_valid(data, size, limit));
    size_t text_size = strlen(text);
    bool equal = text_size == size;
    for (size_t i = 0; equal && i < size; ++i) if (data[i] != text[i]) equal = false;
    CHECK(field_equal((Field){data, size}, text) == equal);
    CHECK(!size || memcmp(source, data, size) == 0);
    free(data);
}

static uint64_t copy_ok, copy_rejected, copy_alias;
static void check_copy(const char *source, size_t size, size_t capacity, bool alias, int shift) {
    ++trial;
    bool ok = size < capacity;
    for (size_t i = 0; i < size; ++i) if (source[i] == '\0') ok = false;
    const size_t dest_at = GUARD + (alias && shift < 0 ? (size_t)-shift : 0);
    const size_t src_at = alias ? (size_t)((ptrdiff_t)dest_at + shift) : 0;
    size_t storage_size = dest_at + capacity;
    if (alias && src_at + size > storage_size) storage_size = src_at + size;
    storage_size += GUARD;
    char *storage = allocate(storage_size), *expected = allocate(storage_size);
    char *separate = alias ? NULL : span(source, size);
    memset(storage, 0xd3, storage_size);
    if (alias && size) memcpy(storage + src_at, source, size);
    memcpy(expected, storage, storage_size);
    if (ok) {
        if (size) memcpy(expected + dest_at, source, size);
        expected[dest_at + size] = '\0';
    }
    const char *input = alias ? storage + src_at : separate;
    CHECK(field_copy((Field){input, size}, storage + dest_at, capacity) == ok);
    CHECK(memcmp(storage, expected, storage_size) == 0);
    if (!alias && size) CHECK(memcmp(separate, source, size) == 0);
    if (ok) ++copy_ok; else ++copy_rejected;
    if (alias) ++copy_alias;
    free(separate);
    free(expected);
    free(storage);
}

static void test_fields(void) {
    begin("valid_equal", 5);
    check_fields(NULL, 0, SIZE_MAX, "");
    char data[10000], text[10001];
    for (unsigned int byte = 0; byte <= 255; ++byte)
        for (size_t position = 0; position < 3; ++position) {
            memcpy(data, "a z", 3);
            data[position] = (char)byte;
            check_fields(data, 3, 3, "a z");
        }
    const size_t limits[] = {0, 1, 16, 32, 64, 128, 9999, SIZE_MAX};
    for (size_t i = 0; i < RANDOM_CASES; ++i) {
        size_t size = i % 8 ? pick(150) : pick(10001);
        for (size_t j = 0; j < size; ++j)
            data[j] = i % 3 ? (char)('!' + pick(94)) : (char)random32();
        if (size) memcpy(text, data, size);
        text[size] = '\0';
        if (size && i % 2) text[pick(size)] = ' ';
        size_t limit = i % 2 ? limits[pick(ARRAY_COUNT(limits))] : size;
        check_fields(data, size, limit, text);
    }
    finish();

    begin("field_copy", 6);
    check_copy(NULL, 0, 0, false, 0);
    check_copy(NULL, 0, 1, false, 0);
    const int shifts[] = {-33, -7, -1, 0, 1, 7, 33};
    for (size_t size = 0; size <= 128; ++size) {
        memset(data, 'x', size);
        for (size_t a = 0; a < ARRAY_COUNT(shifts); ++a)
            for (size_t cap = 0; cap <= size + 2; ++cap)
                check_copy(data, size, cap, true, shifts[a]);
    }
    memset(data, 'x', 128);
    for (size_t position = 0; position < 128; ++position) {
        data[position] = '\0';
        for (size_t a = 0; a < ARRAY_COUNT(shifts); ++a)
            check_copy(data, 128, 129, true, shifts[a]);
        data[position] = 'x';
    }
    for (size_t i = 0; i < RANDOM_CASES; ++i) {
        size_t size = i % 5 ? pick(257) : pick(10000);
        for (size_t j = 0; j < size; ++j)
            data[j] = i % 3 ? (char)(1 + pick(255)) : (char)random32();
        size_t cap = i % 3 ? size + 1 + pick(33) : pick(size + 1);
        check_copy(data, size, cap, i % 2 != 0, (int)pick(129) - 64);
    }
    finish();
    printf("  accepted=%" PRIu64 " rejected=%" PRIu64 " alias=%" PRIu64 "\n",
           copy_ok, copy_rejected, copy_alias);
}

/* Board oracle extracts complete rows/columns/diagonals, then tests streaks.
 * Production instead walks directions from every occupied cell. */
static bool line_wins(const char *line, size_t size, char player) {
    size_t streak = 0;
    for (size_t i = 0; i < size; ++i) {
        streak = line[i] == player ? streak + 1 : 0;
        if (streak >= 5) return true;
    }
    return false;
}

static bool reference_win(const char *board, char player) {
    char line[10];
    for (int axis = 0; axis < 10; ++axis) {
        if (line_wins(board + axis * 10, 10, player)) return true;
        for (int i = 0; i < 10; ++i) line[i] = board[i * 10 + axis];
        if (line_wins(line, 10, player)) return true;
    }
    for (int diagonal = -9; diagonal <= 9; ++diagonal) {
        size_t length = 0;
        for (int row = 0; row < 10; ++row) {
            int column = row + diagonal;
            if (column >= 0 && column < 10) line[length++] = board[row * 10 + column];
        }
        if (line_wins(line, length, player)) return true;
    }
    for (int diagonal = 0; diagonal <= 18; ++diagonal) {
        size_t length = 0;
        for (int row = 0; row < 10; ++row) {
            int column = diagonal - row;
            if (column >= 0 && column < 10) line[length++] = board[row * 10 + column];
        }
        if (line_wins(line, length, player)) return true;
    }
    return false;
}

static uint64_t game_moves, game_rejected, game_wins[2], game_full;
static void check_board(const Game *game, const char *board, char turn, bool active, bool paused) {
    CHECK(memcmp(game->board, board, 100) == 0);
    CHECK(game->turn == turn && game->active == active && game->paused == paused);
    CHECK(game_has_won(game, 'X') == reference_win(board, 'X'));
    CHECK(game_has_won(game, 'O') == reference_win(board, 'O'));
    CHECK(!game_has_won(game, '?') && !game_has_won(game, ' '));
    CHECK(game_is_full(game) == (memchr(board, ' ', 100) == NULL));
}

static void test_games(void) {
    begin("game_sequences", 7);
    CHECK(GAME_BOARD_SIZE == 10 && GAME_WIN_LENGTH == 5);
    /* Shuffle positions, play to the first win/full board, and compare every
     * intermediate state. No direct board mutation or fabricated Game pointers. */
    for (size_t sequence = 0; sequence < 5000; ++sequence) {
        ++trial;
        Game game;
        game_start(&game);
        char board[100], turn = 'X';
        memset(board, ' ', sizeof(board));
        int order[100];
        for (int i = 0; i < 100; ++i) order[i] = i;
        for (size_t n = 100; n > 1; --n) {
            size_t at = pick(n);
            int swap = order[n - 1]; order[n - 1] = order[at]; order[at] = swap;
        }
        for (size_t n = 0; n < 100; ++n) {
            int position = order[n];
            int row = position / 10, column = position % 10;
            char other = turn == 'X' ? 'O' : 'X';
            CHECK(!game_make_move(&game, other, row, column));
            CHECK(!game_make_move(&game, '?', row, column));
            CHECK(!game_make_move(&game, turn, INT_MIN, INT_MAX));
            game_rejected += 3;
            check_board(&game, board, turn, true, false);
            if (n % 7 == 0) {
                game_pause(&game);
                CHECK(!game_make_move(&game, turn, row, column));
                ++game_rejected;
                check_board(&game, board, turn, true, true);
                game_resume(&game);
            }
            CHECK(game_make_move(&game, turn, row, column));
            ++game_moves;
            board[position] = turn;
            CHECK(!game_make_move(&game, turn, row, column));
            ++game_rejected;
            check_board(&game, board, turn, true, false);
            if (reference_win(board, turn) || n == 99) {
                if (reference_win(board, turn)) ++game_wins[turn == 'X' ? 0 : 1];
                if (n == 99) ++game_full;
                game_end(&game);
                CHECK(!game_make_move(&game, turn, row, column));
                ++game_rejected;
                game_pause(&game);
                game_resume(&game);
                check_board(&game, board, turn, false, false);
                game_start(&game);
                memset(board, ' ', sizeof(board));
                check_board(&game, board, 'X', true, false);
                break;
            }
            game_switch_turn(&game);
            turn = other;
            check_board(&game, board, turn, true, false);
        }
    }
    CHECK(game_wins[0] != 0 && game_wins[1] != 0 && game_full != 0);
    finish();
    printf("  accepted_moves=%" PRIu64 " rejected_moves=%" PRIu64
           " X_wins=%" PRIu64 " O_wins=%" PRIu64 " full=%" PRIu64 "\n",
           game_moves, game_rejected, game_wins[0], game_wins[1], game_full);
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    printf("protocol_stress seed=0x%08" PRIx32 " random_cases_per_group=%d\n", SEED, RANDOM_CASES);
    test_headers();
    test_encode();
    test_split();
    test_int();
    test_fields();
    test_games();
    printf("PASS protocol_stress cases=%" PRIu64 " checks=%" PRIu64 "\n", total_cases, checks);
    return 0;
}
