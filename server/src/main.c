#include "server.h"
#include "logger.h"

#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

int main(void) {
    int result = 1, listener = -1;
    Config config;
    Server server = {0};
    logger_init();
    if (!config_load(&config, "config.txt")) {
        logger_error("Invalid or missing config.txt");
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
        logger_error("Invalid IP address in config.txt");
        goto done;
    }
    listener = socket(AF_INET, SOCK_STREAM, 0);
    if (listener < 0) { logger_error("Cannot create listener"); goto done; }
    int option = 1;
    if (setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &option, sizeof(option)) < 0 ||
        bind(listener, (struct sockaddr *)&address, sizeof(address)) < 0 || listen(listener, 10) < 0) {
        logger_error("Cannot bind or listen on configured address");
        goto done;
    }
    int flags = fcntl(listener, F_GETFL, 0);
    if (flags < 0 || fcntl(listener, F_SETFL, flags | O_NONBLOCK) < 0) {
        logger_error("Cannot make listener nonblocking");
        goto done;
    }
    logger_info("Server started");
    result = server_run(&server, listener);
    if (result) logger_error("Server loop failed");
done:
    if (listener >= 0) close(listener);
    server_destroy(&server);
    logger_shutdown();
    return result;
}
