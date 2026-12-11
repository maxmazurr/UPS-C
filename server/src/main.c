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

/* Usage: TicTacToeServer [config-file]. Without an argument the server reads
 * config.txt from the current directory. */
int main(int argc, char **argv) {
    if (argc > 2) {
        fprintf(stderr, "Usage: %s [config-file]\n",
                argc > 0 && argv[0] ? argv[0] : "TicTacToeServer");
        return 1;
    }
    const char *config_path = argc > 1 ? argv[1] : "config.txt";
    int result = 1, listener = -1;
    char message[256];
    Config config;
    Server server = {0};
    logger_init();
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
