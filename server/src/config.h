/**
 * @file config.h
 * @brief Server configuration structure, limits, and strict file/CLI parsing helpers.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef SERVER_CONFIG_H
#define SERVER_CONFIG_H

#include <stdbool.h>

typedef struct {
    char ip[64];
    int port;
    int lobby_count;
    int max_players;
} Config;

/* Every numeric setting is accepted from 1 up to its limit. */
enum { CONFIG_PORT_MAX = 65535, CONFIG_LOBBIES_MAX = 32, CONFIG_PLAYERS_MAX = 1024 };

/* Parse a strict positive decimal integer in [1, maximum].
 * Leaves *out unchanged on failure. */
bool config_parse_int(const char *text, int maximum, int *out);

/* Load and validate IPv4, port, lobbies_count and max_players.
 * Missing ip defaults to 0.0.0.0. On failure, *config is unchanged.
 * Lines are limited to 4095 bytes (excluding newline); NUL bytes are invalid.
 */
bool config_load(Config *config, const char *path);

#endif
