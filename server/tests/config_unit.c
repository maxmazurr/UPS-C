#define _POSIX_C_SOURCE 200809L
#include "config.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char defaults[] = "port=12345\nlobbies_count=5\nmax_players=20\n";

static void check(const char *path, const char *text, size_t size, bool expected,
                  const char *ip, int port, int lobbies, int players)
{
    FILE *file = fopen(path, "wb");
    assert(file != NULL);
    assert(fwrite(text, 1, size, file) == size);
    assert(fclose(file) == 0);

    Config config = { .ip = "unchanged", .port = -1,
                      .lobby_count = -2, .max_players = -3 };
    assert(config_load(&config, path) == expected);
    if (!expected) {
        assert(strcmp(config.ip, "unchanged") == 0);
        assert(config.port == -1 && config.lobby_count == -2 && config.max_players == -3);
    } else {
        assert(strcmp(config.ip, ip) == 0);
        assert(config.port == port && config.lobby_count == lobbies && config.max_players == players);
    }
}

int main(void)
{
    char path[] = "/tmp/ups-config-unit-XXXXXX";
    int fd = mkstemp(path);
    assert(fd >= 0);
    assert(close(fd) == 0);

    check(path, defaults, strlen(defaults), true, "0.0.0.0", 12345, 5, 20);
    const char *valid[] = {
        "#comment\r\nignored\nunknown=value\n ip \t= 127.0.0.1 \t\r\n port = 00001 \t\r\nlobbies_count=01\nmax_players=0001",
        "port=bad\nip=bad\nlobbies_count=999999999999999\nmax_players=-1\nip=127.0.0.1\nport=1\nlobbies_count=1\nmax_players=1\n",
        "ip=127.0.0.1\nport=1\nlobbies_count=1\nmax_players=1\nport=\nip=\n#port=9\n",
    };
    for (size_t i = 0; i < sizeof(valid) / sizeof(valid[0]); ++i) {
        check(path, valid[i], strlen(valid[i]), true, "127.0.0.1", 1, 1, 1);
    }
    const char maximum[] = "ip=255.255.255.255\nport=65535\nlobbies_count=32\nmax_players=1024\n";
    check(path, maximum, strlen(maximum), true, "255.255.255.255", 65535, 32, 1024);

    const char *invalid[] = {
        "port=0", "port=65536", "port=-1", "port=+1", "port=1234junk",
        "port=1 2", "port=1=2", "port=0x10", "port=1.0", "port=1 #comment",
        "port= \t\r", "port=\v1", "port=\f1", "port=999999999999999999999999",
        "lobbies_count=0", "lobbies_count=33", "max_players=0", "max_players=1025",
        "max_players=999999999999999", "ip=localhost", "ip=::1", "ip=127.0.0.999",
        "ip=127.0.0.01", "ip= \t", "ip=1111111111111111111111111111111111111111111111111111111111111111111"
    };
    char text[8192];
    for (size_t i = 0; i < sizeof(invalid) / sizeof(invalid[0]); ++i) {
        int size = snprintf(text, sizeof(text), "%s%s\n", defaults, invalid[i]);
        assert(size > 0 && (size_t)size < sizeof(text));
        check(path, text, (size_t)size, false, NULL, 0, 0, 0);
    }
    const char *missing[] = { "", "port=1\n", "lobbies_count=1\nmax_players=1\n",
                             "port=1\nmax_players=1\n", "port=1\nlobbies_count=1\n" };
    for (size_t i = 0; i < sizeof(missing) / sizeof(missing[0]); ++i) {
        check(path, missing[i], strlen(missing[i]), false, NULL, 0, 0, 0);
    }
    const char nul[] = "port=1234\0junk\nlobbies_count=1\nmax_players=1\n";
    check(path, nul, sizeof(nul) - 1, false, NULL, 0, 0, 0);

    memcpy(text, defaults, strlen(defaults));
    size_t length = strlen(defaults);
    memset(text + length, 'x', 4096);
    check(path, text, length + 4095, true, "0.0.0.0", 12345, 5, 20);
    check(path, text, length + 4096, false, NULL, 0, 0, 0);

    Config config = { .ip = "unchanged", .port = -1 };
    assert(!config_load(NULL, path));
    assert(!config_load(&config, NULL));
    assert(!config_load(&config, "/tmp")); /* fopen succeeds, reading fails on Linux. */
    assert(unlink(path) == 0);
    assert(!config_load(&config, path));
    assert(strcmp(config.ip, "unchanged") == 0 && config.port == -1);
    puts("PASS config_unit: bounds, strict parsing, duplicates, trimming, read errors");
    return 0;
}
