#include "ClientManager.hpp"
#include "ClientConnection.hpp"
#include "UserSession.hpp"
#include "LobbyManager.hpp"
#include "GameManager.hpp"
#include "Constants.hpp"
#include "Logger.hpp"
#include "Utils.hpp"
#include "TicTacToeGame.hpp"


#include <list>
#include <string>
#include <algorithm>
#include <unistd.h>

using std::string;
using std::make_shared;
using std::shared_ptr;
using std::list;
using std::unordered_map;
using std::to_string;

ClientManager::ClientManager(size_t maxPlayers)
    : maxPlayers(maxPlayers) {}

shared_ptr<ClientConnection> ClientManager::addClient(int socket, const string& address) {
    shared_ptr<ClientConnection> client;
    try {
        client = make_shared<ClientConnection>(socket, address);
    } catch (...) {
        close(socket);
        throw;
    }
    {
        clients.push_back(client);
    }
    Logger::instance().info("Client added: " + address);
    return client;
}

list<shared_ptr<ClientConnection>> ClientManager::getClientsSnapshot() {
    return clients;
}

void ClientManager::removeClient(const shared_ptr<ClientConnection>& client) {
    clients.remove(client);
}

string ClientManager::registerUser(const string& opcode,
                                   const string& login,
                                   const string& password,
                                   const string& name,
                                   ClientConnection& client) {

    expireRegistrations();
    if (client.registeredAccount)
        return generateNegativeResponse(opcode, "REGISTRATION_LIMIT_REACHED");

    if (login.empty() || password.empty() || name.empty()) {
        Logger::instance().warn("Invalid registration data");
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    if (users.find(login) != users.end()) {
        Logger::instance().warn("User already exists: " + login);
        return generateNegativeResponse(opcode, USER_ALREADY_EXISTS);
    }

    if (users.size() >= std::max<size_t>(64, maxPlayers * 4)) {
        Logger::instance().warn("Registration limit reached");
        return generateNegativeResponse(opcode, "REGISTRATION_FULL");
    }

    auto user = make_shared<User>(login, password, name);
    users.emplace(login, user);
    pendingRegistrations.emplace(login, std::chrono::steady_clock::now());
    client.registeredAccount = true;

    Logger::instance().info("User registered: " + user->toString());
    return generatePositiveResponse(opcode, REGISTER_OK);
}

void ClientManager::expireRegistrations() {
    const auto now = std::chrono::steady_clock::now();
    for (auto it = pendingRegistrations.begin(); it != pendingRegistrations.end();) {
        if (now - it->second >= std::chrono::seconds(30)) {
            users.erase(it->first);
            it = pendingRegistrations.erase(it);
        } else {
            ++it;
        }
    }
}


string ClientManager::loginUser(const string& opcode,
                                const string& login,
                                const string& password,
                                shared_ptr<ClientConnection> client,
                                LobbyManager& lobbyManager)
{
    checkSessionTimeouts(lobbyManager);
    if (!client || client->remove || client->getClientSocket() < 0)
        return "";

    shared_ptr<UserSession> targetSession;
    bool reconnect = false;

    {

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

        if (auto attachedSession = client->getSession().lock()) {
            auto attachedUser = attachedSession->getUser();
            if (!attachedUser || attachedUser->getLogin() != login) {
                Logger::instance().warn("Connection attempted to switch login identity");
                return generateNegativeResponse(
                    opcode, USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT);
            }
            return generatePositiveResponse(opcode, LOGIN_OK);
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

            if (st == ConnectionState::SHORT_LOSS || st == ConnectionState::LONG_LOSS)
            {
                Logger::instance().info("Reconnect for user " + login + " (offline " + to_string(diff) + " sec)");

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
            pendingRegistrations.erase(login);

            user->setOnline(true);
            targetSession = newSession;

            Logger::instance().info("User logged in successfully (new session): " + login);
        }
    }

    if (reconnect && targetSession)
    {
        {
            string ok = generatePositiveResponse(opcode, LOGIN_OK);
            client->queueMessage(ok);

            Logger::instance().info("LOGIN_OK sent BEFORE RESTORE for reconnect user: " + login);
        }

        auto lobby = lobbyManager.findLobbyByPlayer(targetSession);
        if (!lobby) {
            client->queueMessage(generateGameMessage(
                OPCODE_GAME, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
            broadcastLobbyList(lobbyManager);
            return "";   
        }

        lobby->resumeGameIfPossible();
        sendRoomState(targetSession, lobby);

        for (const auto& weakPlayer : lobby->getPlayers()) {
            auto opponent = weakPlayer.lock();
            auto opponentUser = opponent ? opponent->getUser() : nullptr;
            if (!opponentUser || opponentUser->getLogin() == login) continue;
            string msg = generatePositiveResponse(OPCODE_GAME, OPP_BACK);
            sendMessageToUser(opponentUser->getLogin(), msg);
            Logger::instance().info(
                "[RECONNECT] Sent OPP_BACK to opponent: " + opponentUser->getLogin());
            break;
        }

        GameManager::restoreGameStateForPlayer(lobby, targetSession, *this);
        broadcastLobbyList(lobbyManager);

        return "";
    }

    client->queueMessage(generatePositiveResponse(opcode, LOGIN_OK));
    client->queueMessage(generateGameMessage(
        OPCODE_GAME, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
    return "";
}


void ClientManager::sendRoomState(const shared_ptr<UserSession>& session,
                                  const shared_ptr<Lobby>& lobby) {
    if (!session || !lobby) return;

    auto client = session->getClient().lock();
    auto selfUser = session->getUser();
    if (!client || !selfUser || client->getClientSocket() < 0) return;

    string opponentLogin;
    shared_ptr<UserSession> opponentSession;
    for (const auto& weakPlayer : lobby->getPlayers()) {
        auto player = weakPlayer.lock();
        auto user = player ? player->getUser() : nullptr;
        if (!user || user->getLogin() == selfUser->getLogin()) continue;
        opponentLogin = user->getLogin();
        opponentSession = player;
        break;
    }

    string opponentReady = "0";
    string opponentStatus = "NONE";
    if (opponentSession) {
        opponentReady = lobby->isReady(opponentLogin) ? "1" : "0";
        auto opponentUser = opponentSession->getUser();
        if (opponentSession->getState() == ConnectionState::SHORT_LOSS)
            opponentStatus = "SHORT_LOSS";
        else if (opponentSession->getState() == ConnectionState::LONG_LOSS)
            opponentStatus = "LONG_LOSS";
        else if (opponentSession->getState() == ConnectionState::DISCONNECTED)
            opponentStatus = "DISCONNECTED";
        else if (opponentUser && opponentUser->isOnline() && !opponentSession->getClient().expired())
            opponentStatus = "ONLINE";
        else
            opponentStatus = "SHORT_LOSS";
    }

    auto game = lobby->getGame();
    string gameStatus = "WAITING";
    if (game && game->getIsActive())
        gameStatus = game->getIsPaused() ? "PAUSED" : "ACTIVE";
    const string statePayload = string("STATE") + MESSAGE_DELIMITER +
        to_string(lobby->getIndex()) + MESSAGE_DELIMITER + lobby->getName() + MESSAGE_DELIMITER +
        (lobby->isReady(selfUser->getLogin()) ? "1" : "0") + MESSAGE_DELIMITER +
        opponentLogin + MESSAGE_DELIMITER + opponentReady + MESSAGE_DELIMITER +
        opponentStatus + MESSAGE_DELIMITER + gameStatus;
    client->queueMessage(generateGameMessage(OPCODE_GAME, statePayload));
}


void ClientManager::broadcastLobbyList(LobbyManager&) {
    lobbyListDirty = true;
}

void ClientManager::flushLobbyList(LobbyManager& lobbyManager) {
    const auto now = std::chrono::steady_clock::now();
    if (!lobbyListDirty || now < nextLobbyBroadcast) return;
    lobbyListDirty = false;
    nextLobbyBroadcast = now + std::chrono::milliseconds(250);
    string lobbyList = lobbyManager.toString();
    string response = generatePositiveResponse(OPCODE_LOBBY_LIST, lobbyList);

    for (auto& client : clients) {
        if (!client) continue;
        auto session = client->getSession().lock();
        if (!session) continue;
        auto user = session->getUser();
        if (!user || !user->isOnline()) continue;

        if (!client->readClosed) client->queueLobbyList(response);
    }
}

void ClientManager::sendMessageToUser(const string& login, const string& message) {

    auto it = sessions.find(login);
    if (it == sessions.end()) {
        Logger::instance().warn("sendMessageToUser: no active session for " + login);
        return;
    }

    auto session = it->second;
    if (!session) return;

    auto client = session->getClient().lock();
    if (!client) return;

    if (client->getClientSocket() < 0) return;
    client->queueMessage(message);
    Logger::instance().info("Sent message to user: " + login + " | " + message);
}


void ClientManager::broadcastToLobby(const shared_ptr<Lobby>& lobby, const string& message) {
    if (!lobby) return;

    for (auto& weakSession : lobby->getPlayers()) {
        auto session = weakSession.lock();
        if (!session) continue;

        auto user = session->getUser();
        if (!user || !user->isOnline()) continue;

        auto client = session->getClient().lock();
        if (!client) continue;

        if (client->getClientSocket() < 0) continue;
        client->queueMessage(message);
        Logger::instance().info("Broadcast to lobby [" + lobby->getName() +
                                "] -> " + user->getLogin());
    }
}


void ClientManager::onClientDisconnect(const shared_ptr<ClientConnection>& client,
                                       LobbyManager& lobbyManager)
{
    if (!client) return;
    shared_ptr<UserSession> session;
    string login;

    {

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
    client->remove = true;
    client->disconnectNotified = true;

    auto lobby = lobbyManager.findLobbyByPlayer(session);
    if (lobby)
    {
        string msg = generatePositiveResponse(OPCODE_GAME, OPP_SHORT_LOSS);

        for (auto& wp : lobby->getPlayers()) {
            auto s = wp.lock();
            if (!s || s == session) continue;

            auto oppClient = s->getClient().lock();
            if (!oppClient) continue;

            oppClient->queueMessage(msg);
        }

        if (auto game = lobby->getGame()) {
            if (game->getIsActive() && !game->getIsPaused()) {
                lobby->pauseGameForDisconnectedPlayer(session);
            }
        }
    }

    broadcastLobbyList(lobbyManager);
}

void ClientManager::checkSessionTimeouts(LobbyManager& lobbyManager) {
    expireRegistrations();
    using namespace std::chrono;
    const auto now = steady_clock::now();

    for (const auto& [login, session] : getSessionsSnapshot()) {
        if (!session) continue;

        const ConnectionState state = session->getState();
        if (state == ConnectionState::ONLINE) {
            if (!session->isInactiveFor(seconds(SHORT_DISCONNECT_LIMIT_SECONDS)))
                continue;

            if (auto client = session->getClient().lock()) {
                onClientDisconnect(client, lobbyManager);
                continue;
            }

            if (auto user = session->getUser()) user->setOnline(false);
            session->setClient(nullptr);
            session->markShortLoss();
            if (auto lobby = lobbyManager.findLobbyByPlayer(session)) {
                broadcastToLobby(lobby, generatePositiveResponse(OPCODE_GAME, OPP_SHORT_LOSS));
                lobby->pauseGameForDisconnectedPlayer(session);
            }
            broadcastLobbyList(lobbyManager);
            continue;
        }

        if (state != ConnectionState::SHORT_LOSS && state != ConnectionState::LONG_LOSS)
            continue;

        const auto disconnectedFor = duration_cast<seconds>(
            now - session->getDisconnectSince()).count();
        if (disconnectedFor >= LONG_DISCONNECT_LIMIT_SECONDS) {
            session->markDisconnectedFinal();
            lobbyManager.handlePlayerDisconnectedFinal(session, *this);
            removeSession(login);
        } else if (state == ConnectionState::SHORT_LOSS &&
                   disconnectedFor >= 2 * SHORT_DISCONNECT_LIMIT_SECONDS) {
            session->markLongLoss();
            if (auto lobby = lobbyManager.findLobbyByPlayer(session))
                broadcastToLobby(lobby, generatePositiveResponse(OPCODE_GAME, OPP_LONG_LOSS));
        }
    }
}

unordered_map<string, shared_ptr<UserSession>> ClientManager::getSessionsSnapshot() {
    return sessions;
}

void ClientManager::removeSession(const std::string& login)
{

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
