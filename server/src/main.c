/**
 * @file main.c
 * @brief Server entry point, CLI option parsing, configuration loading, and listener setup.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#include "server.h"
#include "logger.h"

#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

typedef struct {
    bool help;
    const char *config_path;
    const char *ip;
    int port;
    int lobby_count;
    int max_players;
} CliOptions;

/* Print command-line usage and supported options. */
static void print_usage(FILE *stream, const char *program) {
    fprintf(stream,
            "Usage: %s [options] [config-file]\n"
            "\n"
            "Options:\n"
            "  -h, --help                   Show this help message and exit\n"
            "  -c, --config <path>          Configuration file (default: config.txt)\n"
            "  -i, --ip <IPv4>              Bind IPv4 address, e.g. 0.0.0.0 (overrides config)\n"
            "  -p, --port <1-%d>         TCP port (overrides config)\n"
            "  -r, --rooms <1-%d>           Number of game rooms (overrides config)\n"
            "  -m, --max-players <1-%d>   Maximum concurrent players (overrides config)\n",
            program, CONFIG_PORT_MAX, CONFIG_LOBBIES_MAX, CONFIG_PLAYERS_MAX);
}

/* Match "-s", "--long", or "--long=value" and return the option value. */
static bool take_option_value(int argc, char **argv, int *index,
                              const char *short_opt, const char *long_opt,
                              const char **value, bool *missing_value) {
    const char *arg = argv[*index];
    size_t long_len = strlen(long_opt);
    if (strcmp(arg, short_opt) == 0 || strcmp(arg, long_opt) == 0) {
        if (*index + 1 >= argc) {
            *missing_value = true;
            return true;
        }
        *value = argv[++(*index)];
        return true;
    }
    if (strncmp(arg, long_opt, long_len) == 0 && arg[long_len] == '=') {
        if (arg[long_len + 1] == '\0') {
            *missing_value = true;
            return true;
        }
        *value = arg + long_len + 1;
        return true;
    }
    return false;
}

/* Parse optional CLI flags and at most one positional config-file path.
 * Returns true when parsing succeeded (including --help). */
static bool parse_cli(int argc, char **argv, CliOptions *opts, const char *program) {
    *opts = (CliOptions){0};
    for (int i = 1; i < argc; ++i) {
        const char *arg = argv[i];
        if (strcmp(arg, "-h") == 0 || strcmp(arg, "--help") == 0) {
            opts->help = true;
            return true;
        }
        const char *value = NULL;
        bool missing = false;
        if (take_option_value(argc, argv, &i, "-c", "--config", &value, &missing)) {
            if (missing || opts->config_path != NULL) {
                fprintf(stderr, "%s\n", missing ? "Option --config requires a file path."
                                                : "Multiple configuration files specified.");
                print_usage(stderr, program);
                return false;
            }
            opts->config_path = value;
            continue;
        }
        if (take_option_value(argc, argv, &i, "-i", "--ip", &value, &missing)) {
            struct in_addr check;
            if (missing || strlen(value) >= sizeof(((Config *)0)->ip) ||
                inet_pton(AF_INET, value, &check) != 1) {
                fprintf(stderr, "Invalid IPv4 address for --ip: %s\n", missing ? "(missing)" : value);
                print_usage(stderr, program);
                return false;
            }
            opts->ip = value;
            continue;
        }
        if (take_option_value(argc, argv, &i, "-p", "--port", &value, &missing)) {
            if (missing || !config_parse_int(value, CONFIG_PORT_MAX, &opts->port)) {
                fprintf(stderr, "Invalid --port (expected 1-%d): %s\n",
                        CONFIG_PORT_MAX, missing ? "(missing)" : value);
                print_usage(stderr, program);
                return false;
            }
            continue;
        }
        if (take_option_value(argc, argv, &i, "-r", "--rooms", &value, &missing)) {
            if (missing || !config_parse_int(value, CONFIG_LOBBIES_MAX, &opts->lobby_count)) {
                fprintf(stderr, "Invalid --rooms (expected 1-%d): %s\n",
                        CONFIG_LOBBIES_MAX, missing ? "(missing)" : value);
                print_usage(stderr, program);
                return false;
            }
            continue;
        }
        if (take_option_value(argc, argv, &i, "-m", "--max-players", &value, &missing)) {
            if (missing || !config_parse_int(value, CONFIG_PLAYERS_MAX, &opts->max_players)) {
                fprintf(stderr, "Invalid --max-players (expected 1-%d): %s\n",
                        CONFIG_PLAYERS_MAX, missing ? "(missing)" : value);
                print_usage(stderr, program);
                return false;
            }
            continue;
        }
        if (arg[0] == '-' && arg[1] != '\0') {
            fprintf(stderr, "Unknown option: %s\n", arg);
            print_usage(stderr, program);
            return false;
        }
        if (opts->config_path != NULL) {
            print_usage(stderr, program);
            return false;
        }
        opts->config_path = arg;
    }
    return true;
}

/* Usage: TicTacToeServer [options] [config-file]. Without arguments the server
 * reads config.txt from the current directory. CLI flags override config values. */
int main(int argc, char **argv) {
    const char *program = argc > 0 && argv[0] ? argv[0] : "TicTacToeServer";
    CliOptions opts;
    if (!parse_cli(argc, argv, &opts, program)) {
        return 1;
    }
    if (opts.help) {
        print_usage(stdout, program);
        return 0;
    }

    const bool has_override = opts.ip != NULL || opts.port != 0 ||
                              opts.lobby_count != 0 || opts.max_players != 0;
    const char *config_path = opts.config_path != NULL ? opts.config_path : "config.txt";
    int result = 1, listener = -1;
    char message[256];
    Config config = { .ip = "0.0.0.0", .port = 5000, .lobby_count = 5, .max_players = 20 };
    Server server = {0};
    logger_init();

    if (opts.config_path != NULL || !has_override || access(config_path, F_OK) == 0) {
        if (!config_load(&config, config_path)) {
            if (access(config_path, R_OK) != 0)
                snprintf(message, sizeof(message), "Cannot read config file: %s", config_path);
            else
                snprintf(message, sizeof(message), "Invalid config file %s: need ip=<IPv4 address>, "
                         "port=1-%d, lobbies_count=1-%d, max_players=1-%d", config_path,
                         CONFIG_PORT_MAX, CONFIG_LOBBIES_MAX, CONFIG_PLAYERS_MAX);
            logger_error(message);
            goto done;
        }
    }
    if (opts.ip != NULL) {
        size_t len = strlen(opts.ip);
        memcpy(config.ip, opts.ip, len + 1);
    }
    if (opts.port != 0) config.port = opts.port;
    if (opts.lobby_count != 0) config.lobby_count = opts.lobby_count;
    if (opts.max_players != 0) config.max_players = opts.max_players;

    if (!server_init(&server, &config)) {
        logger_error("Cannot allocate server state");
        goto done;
    }
    struct sockaddr_in address = {0};
    address.sin_family = AF_INET;
    address.sin_port = htons((unsigned short)config.port);
    if (inet_pton(AF_INET, config.ip, &address.sin_addr) != 1) {
        logger_error("Invalid IP address in the config file");
        goto done;
    }
    listener = socket(AF_INET, SOCK_STREAM, 0);
    if (listener < 0) { logger_error("Cannot create listener"); goto done; }
    int option = 1;
    if (setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &option, sizeof(option)) < 0 ||
        bind(listener, (struct sockaddr *)&address, sizeof(address)) < 0 ||
        listen(listener, SOMAXCONN) < 0) {
        snprintf(message, sizeof(message), "Cannot listen on %s:%d: %s",
                 config.ip, config.port, strerror(errno));
        logger_error(message);
        goto done;
    }
    int flags = fcntl(listener, F_GETFL, 0);
    if (flags < 0 || fcntl(listener, F_SETFL, flags | O_NONBLOCK) < 0) {
        logger_error("Cannot make listener nonblocking");
        goto done;
    }
    snprintf(message, sizeof(message), "Server started on %s:%d, rooms=%d, max_players=%d",
             config.ip, config.port, config.lobby_count, config.max_players);
    logger_info(message);
    result = server_run(&server, listener);
    if (result) logger_error("Server loop failed");
    else logger_info("Server stopped");
done:
    if (listener >= 0) close(listener);
    server_destroy(&server);
    logger_shutdown();
    return result;
}
