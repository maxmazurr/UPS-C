#include "Config.hpp"
#include "Logger.hpp"
#include "TicTacToeGame.hpp"
#include "ClientManager.hpp"
#include "ClientConnection.hpp"
#include "MessageProcessor.hpp"
#include "LobbyManager.hpp"
#include "Constants.hpp"
#include "Utils.hpp"
#include "ClientAutoRemove.hpp"
#include "ServerHandler.hpp"


#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <unistd.h>
#include <cstring>
#include <stdexcept>
#include <thread>
#include <unordered_map>
#include <vector>
#include <mutex>
#include <chrono>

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
    if (lobbyCount <= 0) {
        Logger::instance().error("Invalid lobbies_count in config.txt");
        return 1;
    }

    int maxPlayers = config.getInt("max_players", -1);
    if (maxPlayers <= 0) {
        Logger::instance().error("Invalid max_players value");
        return 1;
    }

    Logger::instance().info("Creating " + to_string(lobbyCount) + " lobbies...");

    auto clientManager = make_shared<ClientManager>(maxPlayers);
    LobbyManager lobbyManager;

    lobbyManager.createLobby(lobbyCount, "Lobby");
    Logger::instance().info("Lobbies initialized successfully.");

    thread tickThread([&]() {
        while (true) {
            lobbyManager.tick(*clientManager);
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
    });
    tickThread.detach();

    thread timeoutThread(checkClientsTimeout, clientManager, std::ref(lobbyManager));

    timeoutThread.detach();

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

    Logger::instance().info("Server started on " + ip + ":" + to_string(port));

    sockaddr_in clientAddr{};
    socklen_t clientLen = sizeof(clientAddr);
    unordered_map<int, thread> threads;

    while (true) {
        int clientSocket = accept(serverSocket, (sockaddr*)&clientAddr, &clientLen);
        if (clientSocket < 0) continue;

        char clientIP[INET_ADDRSTRLEN];
        inet_ntop(AF_INET, &clientAddr.sin_addr, clientIP, sizeof(clientIP));

        auto client = clientManager->addClient(clientSocket, clientIP);
        Logger::instance().info("Accepted client: " + string(clientIP));

        thread t(handle_client, client, clientManager, ref(threads), ref(lobbyManager));
        {
            lock_guard<mutex> lock(clientManager->client_mutex);
            threads.emplace(clientSocket, std::move(t));
        }
    }

    close(serverSocket);
    return 0;
}
