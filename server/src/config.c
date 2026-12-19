#include "config.h"

#include <arpa/inet.h>
#include <stdio.h>
#include <string.h>

/* Whitespace around keys and values; '\r' appears in files saved on Windows. */
static bool is_space(char ch)
{
    return ch == ' ' || ch == '\t' || ch == '\r' || ch == '\n';
}

/* Remove surrounding whitespace in place and return the new start of the text. */
static char *trim(char *text)
{
    while (is_space(*text)) {
        ++text;
    }
    size_t length = strlen(text);
    while (length > 0 && is_space(text[length - 1])) {
        text[--length] = '\0';
    }
    return text;
}

/* All accepted settings are positive; zero also marks a missing/invalid value.
 * Checking before multiplication rejects overflow without accepting prefixes.
 */
static int parse_number(const char *text, int maximum)
{
    int value = 0;
    for (; *text != '\0'; ++text) {
        if (*text < '0' || *text > '9') {
            return 0;
        }
        int digit = *text - '0';
        if (value > (maximum - digit) / 10) {
            return 0;
        }
        value = value * 10 + digit;
    }
    return value <= maximum ? value : 0;
}

/* Store one key=value line. Comments, unknown keys and keys
 * without a value are skipped. An invalid value is stored
 * as 0 or an empty string, which config_load rejects. */
static void parse_line(Config *config, char *line)
{
    if (line[0] == '#') {
        return;
    }
    char *separator = strchr(line, '=');
    /* The old getline parser ignores a key followed by a bare '='. */
    if (separator == NULL || separator[1] == '\0') {
        return;
    }
    *separator = '\0';
    char *key = trim(line);
    char *value = trim(separator + 1);

    /* Last occurrence wins, including an invalid value later corrected. */
    if (strcmp(key, "ip") == 0) {
        size_t length = strlen(value);
        config->ip[0] = '\0';
        if (length < sizeof(config->ip)) {
            memcpy(config->ip, value, length + 1);
        }
    } else if (strcmp(key, "port") == 0) {
        config->port = parse_number(value, CONFIG_PORT_MAX);
    } else if (strcmp(key, "lobbies_count") == 0) {
        config->lobby_count = parse_number(value, CONFIG_LOBBIES_MAX);
    } else if (strcmp(key, "max_players") == 0) {
        config->max_players = parse_number(value, CONFIG_PLAYERS_MAX);
    }
}

/* Read the file into a temporary Config and copy it to the caller
 * only when every line and every required setting is valid. */
bool config_load(Config *config, const char *path)
{
    if (config == NULL || path == NULL) {
        return false;
    }
    FILE *file = fopen(path, "r");
    if (file == NULL) {
        return false;
    }

    Config loaded = { .ip = "0.0.0.0" };
    char line[4096];
    size_t length = 0;
    bool valid = true;
    int ch;
    while ((ch = fgetc(file)) != EOF) {
        if (ch == '\n') {
            line[length] = '\0';
            parse_line(&loaded, line);
            length = 0;
        } else if (ch == '\0' || length == sizeof(line) - 1) {
            valid = false;
            break;
        } else {
            line[length++] = (char)ch;
        }
    }
    if (length > 0 && valid) {
        line[length] = '\0';
        parse_line(&loaded, line);
    }
    if (ferror(file)) {
        valid = false;
    }
    if (fclose(file) != 0) {
        valid = false;
    }

    struct in_addr address;
    if (!valid || loaded.port == 0 || loaded.lobby_count == 0 ||
        loaded.max_players == 0 || inet_pton(AF_INET, loaded.ip, &address) != 1) {
        return false;
    }
    *config = loaded;
    return true;
}
