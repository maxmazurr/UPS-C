#include "ClientManager.hpp"
#include "ClientConnection.hpp"
#include "UserSession.hpp"
#include "LobbyManager.hpp"
#include "GameManager.hpp"
#include "Constants.hpp"
#include "Logger.hpp"
#include "Utils.hpp"
#include "TicTacToeGame.hpp"


#include <mutex>
#include <list>
#include <string>
#include <sys/socket.h>

using std::string;
using std::mutex;
using std::lock_guard;
using std::make_shared;
using std::shared_ptr;
using std::list;
using std::unordered_map;
using std::to_string;

ClientManager::ClientManager(size_t maxPlayers)
    : maxPlayers(maxPlayers) {}

shared_ptr<ClientConnection> ClientManager::addClient(int socket, const string& address) {
    auto client = make_shared<ClientConnection>(socket, address);
    client->setManager(shared_from_this());
    {
        lock_guard<mutex> lock(client_mutex);
        clients.push_back(client);
    }
    Logger::instance().info("Client added: " + address);
    return client;
}

list<shared_ptr<ClientConnection>>& ClientManager::getClients() {
    return clients;
}

string ClientManager::registerUser(const string& opcode,
                                   const string& login,
                                   const string& password,
                                   const string& name) {
    lock_guard<mutex> lock(client_mutex);

    if (login.empty() || password.empty() || name.empty()) {
        Logger::instance().warn("Invalid registration data");
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    if (users.find(login) != users.end()) {
        Logger::instance().warn("User already exists: " + login);
        return generateNegativeResponse(opcode, USER_ALREADY_EXISTS);
    }

    auto user = make_shared<User>(login, password, name);
    users.emplace(login, user);

    Logger::instance().info("User registered: " + user->toString());
    return generatePositiveResponse(opcode, REGISTER_OK);
}


string ClientManager::loginUser(const string& opcode,
                                const string& login,
                                const string& password,
                                shared_ptr<ClientConnection> client,
                                LobbyManager& lobbyManager)
{
    shared_ptr<UserSession> targetSession;
    bool reconnect = false;

    {
        lock_guard<mutex> lock(client_mutex);

        if (login.empty() || password.empty()) {
            Logger::instance().warn("Invalid login data (empty fields)");
            return generateNegativeResponse(opcode, EMPTY_FIELDS);
        }

        auto it = users.find(login);
        if (it == users.end()) {
            Logger::instance().warn("User not found: " + login);
            return generateNegativeResponse(opcode, USER_NOT_FOUND);
        }

        auto user = it->second;

        if (!trimCompare(password, user->getPassword())) {
            Logger::instance().warn("Invalid credentials for user: " + login);
            return generateNegativeResponse(opcode, INVALID_CREDENTIALS);
        }

        auto sit = sessions.find(login);

        if (sit != sessions.end()) {
            auto existingSession = sit->second;
            auto oldClient = existingSession->getClient().lock();

            using namespace std::chrono;
            long diff = duration_cast<seconds>(
                    steady_clock::now() - existingSession->getDisconnectSince()
            ).count();

            ConnectionState st = existingSession->getState();

            if (oldClient && st == ConnectionState::ONLINE) {
                Logger::instance().warn("User already logged in via another active client: " + login);
                return generateNegativeResponse(opcode, USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT);
            }

            if (st == ConnectionState::SHORT_LOSS && diff <= SHORT_DISCONNECT_LIMIT_SECONDS)
            {
                Logger::instance().info("Short reconnect for user " + login + " (offline " + to_string(diff) + " sec)");

                existingSession->setClient(client);
                client->setSession(existingSession);
                existingSession->resetOnReconnect();
                user->setOnline(true);

                reconnect = true;
                targetSession = existingSession;
            }

            else if (st == ConnectionState::LONG_LOSS && diff <= LONG_DISCONNECT_LIMIT_SECONDS)
            {
                Logger::instance().info("Long reconnect for user " + login + " (offline " + to_string(diff) + " sec)");

                existingSession->setClient(client);
                client->setSession(existingSession);
                existingSession->resetOnReconnect();
                user->setOnline(true);

                reconnect = true;
                targetSession = existingSession;
            }

            else {
                Logger::instance().info("Reconnect window expired for user " + login + " (offline " + to_string(diff) + " sec). Creating new session.");
                sessions.erase(sit);
            }
        }

        if (!reconnect) {

            if (sessions.size() >= maxPlayers) {
                Logger::instance().warn("Max players limit reached (" + std::to_string(maxPlayers) + ")");
                return generateNegativeResponse(opcode, SERVER_FULL);
            }

            auto newSession = make_shared<UserSession>(user);
            newSession->setClient(client);
            client->setSession(newSession);
            sessions[login] = newSession;

            user->setOnline(true);
            targetSession = newSession;

            Logger::instance().info("User logged in successfully (new session): " + login);
        }
    }

    if (reconnect && targetSession)
    {
        {
            string ok = generatePositiveResponse(opcode, LOGIN_OK);
            int skt = client->getClientSocket();
            send(skt, ok.c_str(), ok.size(), MSG_NOSIGNAL);

            Logger::instance().info("LOGIN_OK sent BEFORE RESTORE for reconnect user: " + login);
        }

        auto lobby = lobbyManager.findLobbyByPlayer(targetSession);
        if (!lobby)
            return "";   

        string opponentLogin;

        for (auto& wp : lobby->getPlayers()) {
            auto s = wp.lock();
            if (!s) continue;

            auto u = s->getUser();
            if (!u) continue;

            if (u->getLogin() != targetSession->getUser()->getLogin()) {
                opponentLogin = u->getLogin();
                break;
            }
        }

        if (!opponentLogin.empty()) {
            string msg = generatePositiveResponse(OPCODE_GAME, OPP_BACK);
            sendMessageToUser(opponentLogin, msg);
            Logger::instance().info("[RECONNECT] Sent OPP_BACK to opponent: " + opponentLogin);
        }

        lobby->resumeGameIfPossible();
        GameManager::restoreGameStateForPlayer(lobby, targetSession, *this);

        return "";
    }

    return generatePositiveResponse(opcode, LOGIN_OK);
}


void ClientManager::broadcastLobbyList(LobbyManager& lobbyManager) {
    string lobbyList = lobbyManager.toString(true);
    string response = generatePositiveResponse(OPCODE_LOBBY_LIST, lobbyList);

    lock_guard<mutex> lock(client_mutex);
    for (auto& client : clients) {
        if (!client) continue;
        auto session = client->getSession().lock();
        if (!session) continue;
        auto user = session->getUser();
        if (!user || !user->isOnline()) continue;

        int skt = client->getClientSocket();
        send(skt, response.c_str(), response.size(), MSG_NOSIGNAL);
        Logger::instance().info("Broadcast lobby list to: " + user->getLogin());
    }
}

void ClientManager::sendMessageToUser(const string& login, const string& message) {
    lock_guard<mutex> lock(client_mutex);

    auto it = sessions.find(login);
    if (it == sessions.end()) {
        Logger::instance().warn("sendMessageToUser: no active session for " + login);
        return;
    }

    auto session = it->second;
    if (!session) return;

    auto client = session->getClient().lock();
    if (!client) return;

    int skt = client->getClientSocket();
    if (skt <= 0) return;

    send(skt, message.c_str(), message.size(), MSG_NOSIGNAL);
    Logger::instance().info("Sent message to user: " + login + " | " + message);
}


void ClientManager::broadcastToLobby(const shared_ptr<Lobby>& lobby, const string& message) {
    if (!lobby) return;
    lock_guard<mutex> lock(client_mutex);

    for (auto& weakSession : lobby->getPlayers()) {
        auto session = weakSession.lock();
        if (!session) continue;

        auto user = session->getUser();
        if (!user || !user->isOnline()) continue;

        auto client = session->getClient().lock();
        if (!client) continue;

        int skt = client->getClientSocket();
        if (skt <= 0) continue;

        send(skt, message.c_str(), message.size(), MSG_NOSIGNAL);
        Logger::instance().info("Broadcast to lobby [" + lobby->getName() +
                                "] -> " + user->getLogin());
    }
}


void ClientManager::onClientDisconnect(const shared_ptr<ClientConnection>& client,
                                       LobbyManager& lobbyManager)
{
    shared_ptr<UserSession> session;
    string login;

    {
        lock_guard<mutex> lock(client_mutex);

        session = client->getSession().lock();
        if (!session)
            return;

        auto currentClient = session->getClient().lock();

        if (currentClient && currentClient != client) {
            auto user = session->getUser();
            string u = user ? user->getLogin() : "<unknown>";
            Logger::instance().info(
                "[DISCONNECT] Ignored stale disconnect for user '" + u + "'"
            );
            return;
        }

        if (session->getState() != ConnectionState::ONLINE) {
            auto user = session->getUser();
            string u = user ? user->getLogin() : "<unknown>";
            Logger::instance().info(
                "[DISCONNECT] Ignored disconnect (state not ONLINE) for user '" + u + "'"
            );
            return;
        }

        if (auto user = session->getUser()) {
            login = user->getLogin();
            user->setOnline(false);

            Logger::instance().info(
                "User offline (session preserved for reconnect): " + login
            );
        }

        session->setClient(nullptr);
    }

    session->markShortLoss();

    auto lobby = lobbyManager.findLobbyByPlayer(session);
    if (lobby)
    {
        string msg = generatePositiveResponse(OPCODE_GAME, OPP_SHORT_LOSS);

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

    broadcastLobbyList(lobbyManager);
}

unordered_map<string, shared_ptr<UserSession>> ClientManager::getSessionsSnapshot() {
    std::lock_guard<std::mutex> lock(client_mutex);
    return sessions;
}

void ClientManager::removeSession(const std::string& login)
{
    std::lock_guard<std::mutex> lock(client_mutex);

    auto it = sessions.find(login);
    if (it == sessions.end()) {
        Logger::instance().warn(
            "[removeSession] No session found for user '" + login + "'"
        );
        return;
    }

    auto session = it->second;
    if (!session) {
        sessions.erase(it);
        Logger::instance().warn(
            "[removeSession] Session object was null for '" + login + "' → entry removed"
        );
        return;
    }

    auto user = session->getUser();
    if (user) {
        user->setOnline(false);
    }

    session->setClient(nullptr);

    sessions.erase(it);

    Logger::instance().info(
        "[removeSession] Session for user '" + login + "' permanently removed."
    );
}