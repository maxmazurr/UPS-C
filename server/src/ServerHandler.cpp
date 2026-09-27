#include "ServerHandler.hpp"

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
#include "UserSession.hpp"

#include <sys/socket.h>
#include <unistd.h>
#include <vector>
#include <thread>
#include <cstring>
#include <algorithm>
#include <cctype>

#include <chrono>
#include <map>

using namespace std;

void handle_client(std::shared_ptr<ClientConnection> client,
                   std::shared_ptr<ClientManager> clientManager,
                   std::unordered_map<int, std::thread>& threads,
                   LobbyManager& lobbyManager)
{
    bool connected = true;

    try {
        ClientAutoRemove guard(
            clientManager->getClients(),
            client,
            clientManager->client_mutex,
            lobbyManager
        );

        int skt = client->getClientSocket();
        const std::string& ip = client->getAddr();

        Logger::instance().info("Client connected: " + ip);

        std::vector<char> buffer;
        buffer.reserve(1024);

        while (connected) {

            while (buffer.size() < HEADER_SIZE) {
                char tmp[256];
                int r = recv(skt, tmp, sizeof(tmp), 0);

                if (r <= 0) {
                    connected = false;
                    break;
                }

                buffer.insert(buffer.end(), tmp, tmp + r);
            }
            if (!connected) break;

            if (strncmp(buffer.data(), VALID_HEADER, VALID_HEADER_LENGTH) != 0) {
                Logger::instance().warn("Invalid header from " + ip);
                break;
            }

            std::string opcode(
                buffer.begin() + OPCODE_OFFSET,
                buffer.begin() + OPCODE_OFFSET + 2
            );

            std::string lengthStr(
                buffer.begin() + DATA_LENGTH_OFFSET,
                buffer.begin() + DATA_LENGTH_OFFSET + 4
            );

            if (!std::all_of(lengthStr.begin(), lengthStr.end(), ::isdigit)) {
                Logger::instance().warn("Invalid length field from " + ip);
                break;
            }

            int payloadLen = std::stoi(lengthStr);
            size_t fullLen = HEADER_SIZE + payloadLen;

            while (buffer.size() < fullLen) {
                char tmp[256];
                int r = recv(skt, tmp, sizeof(tmp), 0);

                if (r <= 0) {
                    connected = false;
                    break;
                }

                buffer.insert(buffer.end(), tmp, tmp + r);
            }
            if (!connected) break;

            std::string payload(
                buffer.begin() + HEADER_SIZE,
                buffer.begin() + fullLen
            );

            Logger::instance().info(
                "Received from " + ip +
                " | opcode=" + opcode +
                " | data=" + payload
            );

            if (IS_DEBUG) {
                std::string rawMessage(
                    buffer.begin(),
                    buffer.begin() + fullLen
                );

                Logger::instance().info(
                    "[RAW] Received full message from " + ip + ": " + rawMessage
                );
            }

            if (auto session = client->getSession().lock()) {
                session->updateLastSeen();
            }

            std::string response = MessageProcessor::processMessage(
                opcode, payload, client, *clientManager, lobbyManager
            );

            if (!response.empty()) {
                send(skt, response.c_str(), response.size(), MSG_NOSIGNAL);
            }

            buffer.erase(buffer.begin(), buffer.begin() + fullLen);
        }

        client->closeSocket();
        Logger::instance().info("Connection closed for: " + ip);

        {
            std::lock_guard<std::mutex> lock(clientManager->client_mutex);
            auto it = threads.find(skt);
            if (it != threads.end()) {
                if (it->second.joinable())
                    it->second.detach();
                threads.erase(it);
            }
        }

    } catch (...) {
        Logger::instance().error("Exception in handle_client");
        client->closeSocket();
    }
}


static void handleSessionTimeout(const std::string& login,
                                 const std::shared_ptr<UserSession>& session,
                                 LobbyManager& lobbyManager,
                                 ClientManager& clientManager)
{
    using namespace std::chrono;

    if (!session) return;

    static std::unordered_map<std::string, steady_clock::time_point> lastLogs;

    auto now       = steady_clock::now();
    auto& lastLog  = lastLogs[login];
    bool canLog    = (now - lastLog >= seconds(15));

    bool connected = !session->getClient().expired();
    bool inactive  = session->isInactiveFor(seconds(30));

    if (connected && !inactive) {
        return;
    }

    if (session->getState() == ConnectionState::ONLINE) {

        session->markShortLoss();

        Logger::instance().warn(
            "[EVENT] SHORT_LOSS triggered for user '" + login);
        lastLog = now;

        if (auto lobby = lobbyManager.findLobbyByPlayer(session)) {

            std::string msg = generatePositiveResponse(OPCODE_GAME, OPP_SHORT_LOSS);

            for (auto& wp : lobby->getPlayers()) {
                auto s = wp.lock();
                if (!s || s == session) continue;

                auto oppClient = s->getClient().lock();
                if (!oppClient) continue;

                send(oppClient->getClientSocket(), msg.c_str(), msg.size(), MSG_NOSIGNAL);
            }

            if (auto game = lobby->getGame()) {
                if (game->getIsActive() && !game->getIsPaused()) {
                    lobby->pauseGameForDisconnectedPlayer(session);
                }
            }
        }

        return;
    }

    if (session->getState() == ConnectionState::SHORT_LOSS) {

        long diff = duration_cast<seconds>(now - session->getDisconnectSince()).count();

        if (diff >= 2 * SHORT_DISCONNECT_LIMIT_SECONDS) {
            session->markLongLoss();

            auto ts = system_clock::to_time_t(system_clock::now());
            Logger::instance().warn(
                "[EVENT] LONG_LOSS triggered for user '" + login);
            lastLog = now;

            if (auto lobby = lobbyManager.findLobbyByPlayer(session)) {

                std::string msg = generatePositiveResponse(OPCODE_GAME, OPP_LONG_LOSS);

                for (auto& wp : lobby->getPlayers()) {
                    auto s = wp.lock();
                    if (!s || s == session) continue;

                    auto oppClient = s->getClient().lock();
                    if (!oppClient) continue;

                    send(oppClient->getClientSocket(), msg.c_str(), msg.size(), MSG_NOSIGNAL);
                }
            }

            return;
        }

        if (canLog) {
            Logger::instance().warn(
                "[TIMEOUT] User '" + login + "' still inactive (SHORT_LOSS, "
                + std::to_string(diff) + " sec)"
            );
            lastLog = now;
        }

        return;
    }

    if (session->getState() == ConnectionState::LONG_LOSS) {

        long diff = duration_cast<seconds>(now - session->getDisconnectSince()).count();

        if (diff >= LONG_DISCONNECT_LIMIT_SECONDS) {

            session->markDisconnectedFinal();

            Logger::instance().warn(
                "[EVENT] DISCONNECTED triggered for user '" + login +
                "' after " + std::to_string(diff) + " sec offline."
            );

            lobbyManager.handlePlayerDisconnectedFinal(session, clientManager);
            clientManager.removeSession(login);

            return;
        }

        if (canLog) {
            Logger::instance().warn(
                "[TIMEOUT] User '" + login + "' still inactive (LONG_LOSS, "
                + std::to_string(diff) + " sec)"
            );
            lastLog = now;
        }

        return;
    }
}




void checkClientsTimeout(std::shared_ptr<ClientManager> clientManager,
                         LobbyManager& lobbyManager)
{
    (void)lobbyManager; 

    using namespace std::chrono_literals;

    while (true) {
        std::this_thread::sleep_for(3s);

        auto sessions = clientManager->getSessionsSnapshot();

        for (auto& [login, session] : sessions) {
            handleSessionTimeout(login, session, lobbyManager, *clientManager);
        }
    }
}
