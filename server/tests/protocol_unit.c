#include "protocol.h"

#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>

static void header_rejected(const char *data, size_t size) {
    int opcode = -7;
    size_t length = SIZE_MAX;
    assert(protocol_header(data, size, &opcode, &length) == -1);
    assert(opcode == -7 && length == SIZE_MAX);
}

static void test_header(void) {
    const char header[] = "HHTTT069999";
    int opcode = -7;
    size_t length = SIZE_MAX;
    assert(PROTOCOL_HEADER_SIZE == 11);
    assert(PROTOCOL_MAX_PAYLOAD == 9999);
    assert(PROTOCOL_MAX_FRAME == 10011);

    assert(protocol_header(NULL, 0, &opcode, &length) == 0);
    assert(opcode == -7 && length == SIZE_MAX);
    for (size_t size = 0; size < PROTOCOL_HEADER_SIZE; ++size) {
        /* Exactly sized fragments expose reads beyond the supplied span. */
        char fragment[size ? size : 1];
        memcpy(fragment, header, size);
        assert(protocol_header(fragment, size, &opcode, &length) == 0);
        assert(opcode == -7 && length == SIZE_MAX);
    }
    char exact[PROTOCOL_HEADER_SIZE];
    memcpy(exact, header, sizeof(exact));
    assert(protocol_header(exact, sizeof(exact), &opcode, &length) == 1);
    assert(opcode == 6 && length == 9999); /* No body is needed. */
    assert(protocol_header("HHTTT990000ignored", 18, &opcode, &length) == 1);
    assert(opcode == 99 && length == 0);
    assert(protocol_header("HHTTT000001\0", 12, &opcode, &length) == 1);
    assert(opcode == 0 && length == 1);

    /* Every non-ASCII digit, NUL and wrong magic byte fails even in a fragment. */
    for (size_t at = 0; at < PROTOCOL_HEADER_SIZE; ++at) {
        for (unsigned int byte = 0; byte <= 255; ++byte) {
            if (at < 5 ? byte == (unsigned char)header[at]
                       : byte >= '0' && byte <= '9') continue;
            char bad[PROTOCOL_HEADER_SIZE];
            memcpy(bad, header, sizeof(bad));
            bad[at] = (char)byte;
            header_rejected(bad, at + 1);
            header_rejected(bad, sizeof(bad));
        }
    }
    header_rejected(NULL, 1);
    length = SIZE_MAX;
    opcode = -7;
    assert(protocol_header(header, 11, NULL, &length) == -1);
    assert(protocol_header(header, 11, &opcode, NULL) == -1);
    assert(opcode == -7 && length == SIZE_MAX);
}

static void test_encode(void) {
    const size_t lengths[] = {0, 1, 9, 10, 99, 100, 999, 1000, 9998, 9999};
    char payload[PROTOCOL_MAX_PAYLOAD];
    char storage[PROTOCOL_MAX_FRAME + 2];
    for (size_t i = 0; i < sizeof(payload); ++i) payload[i] = (char)(i % 256);
    for (int opcode = 0; opcode <= 99; ++opcode) {
        for (size_t i = 0; i < sizeof(lengths) / sizeof(lengths[0]); ++i) {
            const size_t length = lengths[i];
            const size_t expected_size = PROTOCOL_HEADER_SIZE + length + 1;
            char expected_header[PROTOCOL_HEADER_SIZE + 1];
            assert(snprintf(expected_header, sizeof(expected_header),
                            "HHTTT%02d%04zu", opcode, length) == PROTOCOL_HEADER_SIZE);
            memset(storage, '!', sizeof(storage));
            char *dest = storage + 1;
            assert(protocol_encode(dest, expected_size, opcode, payload, length)
                   == expected_size);
            assert(memcmp(dest, expected_header, PROTOCOL_HEADER_SIZE) == 0);
            assert(memcmp(dest + PROTOCOL_HEADER_SIZE, payload, length) == 0);
            assert(dest[expected_size - 1] == '\n');
            assert(storage[0] == '!' && dest[expected_size] == '!');
            int parsed_opcode = -1;
            size_t parsed_length = SIZE_MAX;
            assert(protocol_header(dest, expected_size, &parsed_opcode,
                                   &parsed_length) == 1);
            assert(parsed_opcode == opcode && parsed_length == length);
        }
    }
    char empty[PROTOCOL_HEADER_SIZE + 1];
    assert(protocol_encode(empty, sizeof(empty), 2, NULL, 0) == sizeof(empty));
    assert(memcmp(empty, "HHTTT020000\n", sizeof(empty)) == 0);

    /* Payload and frame may share storage. Header writes must not corrupt it. */
    memcpy(storage, "1;PONG", 6);
    assert(protocol_encode(storage, sizeof(storage), 6, storage, 6) == 18);
    assert(memcmp(storage, "HHTTT0600061;PONG\n", 18) == 0);
}

static void test_encode_errors(void) {
    char dest[PROTOCOL_MAX_FRAME];
    char original[sizeof(dest)];
    memset(dest, '!', sizeof(dest));
    memcpy(original, dest, sizeof(dest));
    for (size_t capacity = 0; capacity < 16; ++capacity) {
        assert(protocol_encode(dest, capacity, 6, "PING", 4) == 0);
        assert(memcmp(dest, original, sizeof(dest)) == 0);
    }
    assert(protocol_encode(dest, PROTOCOL_MAX_FRAME - 1, 6,
                           "x", PROTOCOL_MAX_PAYLOAD) == 0);
    assert(protocol_encode(dest, sizeof(dest), -1, "", 0) == 0);
    assert(protocol_encode(dest, sizeof(dest), 100, "", 0) == 0);
    assert(protocol_encode(dest, sizeof(dest), INT_MIN, "", 0) == 0);
    assert(protocol_encode(dest, sizeof(dest), INT_MAX, "", 0) == 0);
    assert(protocol_encode(dest, SIZE_MAX, 6, "x", 10000) == 0);
    assert(protocol_encode(dest, SIZE_MAX, 6, "x", SIZE_MAX) == 0);
    assert(protocol_encode(dest, sizeof(dest), 6, NULL, 1) == 0);
    assert(protocol_encode(NULL, sizeof(dest), 6, "", 0) == 0);
    assert(memcmp(dest, original, sizeof(dest)) == 0);
}

static void test_split(void) {
    Field fields[5];
    const char payload[] = {';', 'a', ';', ';', 'b', ';'};
    assert(protocol_split(payload, sizeof(payload), fields, 5) == 5);
    const size_t offsets[] = {0, 1, 3, 4, 6};
    const size_t sizes[] = {0, 1, 0, 1, 0};
    for (size_t i = 0; i < 5; ++i) {
        assert(fields[i].data == payload + offsets[i]);
        assert(fields[i].size == sizes[i]);
    }
    assert(field_equal(fields[1], "a") && field_equal(fields[3], "b"));
    assert(protocol_split("", 0, fields, 1) == 1);
    assert(field_equal(fields[0], ""));
    assert(protocol_split(NULL, 0, fields, 1) == 1);
    assert(fields[0].data == NULL && fields[0].size == 0);
    assert(protocol_split(";;", 2, fields, 3) == 3);
    assert(fields[0].size == 0 && fields[1].size == 0 && fields[2].size == 0);

    fields[2] = (Field){"guard", 5};
    assert(protocol_split("a;b;", 4, fields, 2) == SIZE_MAX);
    assert(field_equal(fields[2], "guard"));
    assert(protocol_split("a;b;c", 5, fields, 1) == SIZE_MAX);
    assert(protocol_split("", 0, fields, 0) == SIZE_MAX);
    assert(protocol_split("x", 1, NULL, 1) == SIZE_MAX);
    assert(protocol_split(NULL, 1, fields, 5) == SIZE_MAX);

    const char binary[] = {'a', '\0', 'b', ';', 'c'};
    assert(protocol_split(binary, sizeof(binary), fields, 2) == 2);
    assert(fields[0].size == 3 && memcmp(fields[0].data, binary, 3) == 0);
    assert(field_equal(fields[1], "c"));
    assert(!field_equal(fields[0], "a"));
    assert(!field_valid(fields[0], 3));
}

static void test_fields(void) {
    const char exact[] = {'P', 'I', 'N', 'G'};
    const Field ping = {exact, sizeof(exact)};
    assert(field_equal(ping, "PING"));
    assert(!field_equal(ping, "PIN") && !field_equal(ping, "PING;"));
    assert(!field_equal(ping, "ping") && !field_equal(ping, NULL));
    assert(field_equal((Field){NULL, 0}, ""));
    assert(!field_equal((Field){NULL, 1}, "x"));
    assert(!field_valid((Field){NULL, 0}, 32));
    assert(!field_valid((Field){NULL, 1}, 32));
    assert(!field_valid((Field){"", 0}, 32));
    assert(!field_valid(ping, 0) && !field_valid(ping, 3));
    assert(field_valid(ping, 4));
    assert(field_valid((Field){"two words", 9}, 9));
    assert(!field_valid((Field){" leading", 8}, 8));
    assert(!field_valid((Field){"trailing ", 9}, 9));
    assert(!field_valid((Field){" ", 1}, 1));
    for (unsigned int byte = 0; byte <= 255; ++byte) {
        char value[] = {'a', (char)byte, 'z'};
        const bool expected = byte >= 32 && byte <= 126 &&
            byte != ';' && byte != '[' && byte != ']' && byte != ',';
        assert(field_valid((Field){value, sizeof(value)}, 3) == expected);
    }
    char name[129];
    memset(name, 'n', sizeof(name));
    const size_t limits[] = {16, 32, 64, 128};
    for (size_t i = 0; i < sizeof(limits) / sizeof(limits[0]); ++i) {
        assert(field_valid((Field){name, limits[i]}, limits[i]));
        assert(!field_valid((Field){name, limits[i] + 1}, limits[i]));
    }

    char copied[6];
    memset(copied, '!', sizeof(copied));
    assert(field_copy(ping, copied, 5));
    assert(memcmp(copied, "PING\0!", sizeof(copied)) == 0);
    for (size_t cap = 0; cap <= sizeof(exact); ++cap) {
        memset(copied, '!', sizeof(copied));
        assert(!field_copy(ping, copied, cap));
        assert(memcmp(copied, "!!!!!!", sizeof(copied)) == 0);
    }
    assert(!field_copy((Field){"a\0b", 3}, copied, sizeof(copied)));
    assert(!field_copy((Field){NULL, 1}, copied, sizeof(copied)));
    assert(!field_copy((Field){"", SIZE_MAX}, copied, SIZE_MAX));
    assert(!field_copy(ping, NULL, sizeof(copied)));
    assert(memcmp(copied, "!!!!!!", sizeof(copied)) == 0);
    assert(field_copy((Field){NULL, 0}, copied, 1));
    assert(copied[0] == '\0' && copied[1] == '!');
    char overlap[] = "ABCDE";
    assert(field_copy((Field){overlap + 1, 4}, overlap, sizeof(overlap)));
    assert(strcmp(overlap, "BCDE") == 0);
}

static void int_rejected(Field f) {
    int value = 42;
    assert(!field_int(f, &value));
    assert(value == 42);
}

static void test_int(void) {
    const struct { const char *text; int value; } accepted[] = {
        {"0", 0}, {"-0", 0}, {"00000", 0}, {"-000", 0},
        {"1", 1}, {"-1", -1}, {"00012", 12}, {"-00012", -12}
    };
    int value = 42;
    for (size_t i = 0; i < sizeof(accepted) / sizeof(accepted[0]); ++i) {
        assert(field_int((Field){accepted[i].text, strlen(accepted[i].text)}, &value));
        assert(value == accepted[i].value);
    }
    const int boundaries[] = {INT_MIN, INT_MIN + 1, INT_MAX - 1, INT_MAX};
    char number[sizeof(int) * CHAR_BIT + 4];
    for (size_t i = 0; i < sizeof(boundaries) / sizeof(boundaries[0]); ++i) {
        int length = snprintf(number, sizeof(number), "%d", boundaries[i]);
        assert(length > 0 && (size_t)length < sizeof(number));
        assert(field_int((Field){number, (size_t)length}, &value));
        assert(value == boundaries[i]);
    }
    int length = snprintf(number, sizeof(number), "%u", (unsigned int)INT_MAX + 1U);
    assert(length > 0 && (size_t)length < sizeof(number));
    int_rejected((Field){number, (size_t)length});
    const unsigned int below_min = (unsigned int)(-(INT_MIN + 1)) + 2U;
    length = snprintf(number, sizeof(number), "-%u", below_min);
    assert(length > 0 && (size_t)length < sizeof(number));
    int_rejected((Field){number, (size_t)length});
    memset(number, '9', sizeof(number));
    int_rejected((Field){number, sizeof(number)});
    number[0] = '-';
    int_rejected((Field){number, sizeof(number)});
    memset(number, '0', sizeof(number));
    number[sizeof(number) - 1] = '1';
    assert(field_int((Field){number, sizeof(number)}, &value) && value == 1);
    number[0] = '-';
    assert(field_int((Field){number, sizeof(number)}, &value) && value == -1);

    const char *invalid[] = {"", "-", "+0", "+1", " 1", "1 ", "\t1", "1\n",
                             "--1", "-+1", "1-", "0x10", "1.0", "1junk", "1;2"};
    for (size_t i = 0; i < sizeof(invalid) / sizeof(invalid[0]); ++i)
        int_rejected((Field){invalid[i], strlen(invalid[i])});
    const char nul[] = {'1', '\0', '2'};
    const char non_ascii[] = {'1', (char)0xb2};
    int_rejected((Field){nul, sizeof(nul)});
    int_rejected((Field){non_ascii, sizeof(non_ascii)});
    int_rejected((Field){NULL, 0});
    int_rejected((Field){NULL, 1});
    const char exact[] = {'-', '4', '2'};
    assert(field_int((Field){exact, sizeof(exact)}, &value) && value == -42);
    assert(!field_int((Field){exact, sizeof(exact)}, NULL));
}

int main(void) {
    test_header();
    test_encode();
    test_encode_errors();
    test_split();
    test_fields();
    test_int();
    puts("PASS protocol_unit (6 groups)");
    return 0;
}
