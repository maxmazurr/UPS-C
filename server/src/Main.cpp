#include "Config.hpp"
#include "Logger.hpp"
#include "ClientManager.hpp"
#include "LobbyManager.hpp"
#include "Utils.hpp"
#include "ServerHandler.hpp"


#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <cstring>
#include <fcntl.h>

using namespace std;

int main() {
    
    Config config;
    if (!config.load("config.txt")) {
        Logger::instance().error("Failed to load config.txt");
        return 1;
    }

    string ip = trimEndOfLine(config.get("ip", "0.0.0.0"));
    
    int port = config.getInt("port", -1);
    if (port <= 0 || port > 65535) {
        Logger::instance().error("Invalid port in config.txt");
        return 1;
    }

    int lobbyCount = config.getInt("lobbies_count", -1);
    if (lobbyCount <= 0 || lobbyCount > 32) {
        Logger::instance().error("lobbies_count must be between 1 and 32");
        return 1;
    }

    int maxPlayers = config.getInt("max_players", -1);
    if (maxPlayers <= 0 || maxPlayers > 1024) {
        Logger::instance().error("max_players must be between 1 and 1024");
        return 1;
    }

    Logger::instance().info("Creating " + to_string(lobbyCount) + " lobbies...");

    auto clientManager = make_shared<ClientManager>(maxPlayers);
    LobbyManager lobbyManager;

    lobbyManager.createLobby(lobbyCount, "Lobby");
    Logger::instance().info("Lobbies initialized successfully.");

    int serverSocket = socket(AF_INET, SOCK_STREAM, 0);
    if (serverSocket < 0) {
        Logger::instance().error("Failed to create socket");
        return 1;
    }

    int option = 1;
    setsockopt(serverSocket, SOL_SOCKET, SO_REUSEADDR, &option, sizeof(option));

    sockaddr_in serverAddr{};
    serverAddr.sin_family = AF_INET;
    serverAddr.sin_port = htons(port);
    
    if (inet_pton(AF_INET, ip.c_str(), &serverAddr.sin_addr) != 1) {
        Logger::instance().error("Invalid IP address in config: '" + ip + "'");
        close(serverSocket);
        return 1;
    }

    if (bind(serverSocket, (sockaddr*)&serverAddr, sizeof(serverAddr)) < 0) {
        Logger::instance().error("Failed to bind socket to " + ip + ":" + to_string(port));
        close(serverSocket);
        return 1;
    }

    if (listen(serverSocket, 10) < 0) {
        Logger::instance().error("Failed to listen on port " + to_string(port));
        close(serverSocket);
        return 1;
    }

    int flags = fcntl(serverSocket, F_GETFL, 0);
    if (flags < 0 || fcntl(serverSocket, F_SETFL, flags | O_NONBLOCK) < 0) {
        Logger::instance().error("Failed to make listener nonblocking");
        close(serverSocket);
        return 1;
    }

    Logger::instance().info("Server started on " + ip + ":" + to_string(port));

    const size_t maxConnections = static_cast<size_t>(maxPlayers) * 2 + 16;
    try {
        runServer(serverSocket, maxConnections, clientManager, lobbyManager);
    } catch (const std::exception& error) {
        close(serverSocket);
        Logger::instance().error("Server stopped: " + string(error.what()));
        return 1;
    }
    close(serverSocket);
    return 0;
}
