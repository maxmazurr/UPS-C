#include "LobbyManager.hpp"
#include "Constants.hpp"
#include "ClientManager.hpp"
#include "Utils.hpp"
#include "Logger.hpp"
#include "TicTacToeGame.hpp"

#include <sstream>
#include <algorithm>

using std::lock_guard;
using std::mutex;
using std::ostringstream;
using std::string;
using std::make_shared;
using std::to_string;

void LobbyManager::createLobby(int count, const string& namePrefix) {
    lock_guard<mutex> lock(lobbyMutex);

    for (int i = 1; i <= count; ++i) {
        string name = namePrefix + to_string(i);
        if (lobbies.find(name) == lobbies.end()) {
            lobbies[name] = make_shared<Lobby>(name);
        }
    }

    Logger::instance().info("Created " + to_string(count) + " lobbies.");
}

string LobbyManager::addPlayerToLobby(const string& opcode,
                                           const string& lobbyName,
                                           shared_ptr<UserSession>& session,
                                           ClientManager& /*clientManager*/)
{
    std::shared_ptr<Lobby> targetLobby;

    {
        lock_guard<mutex> lock(lobbyMutex);
        auto it = lobbies.find(lobbyName);
        if (it == lobbies.end()) {
            Logger::instance().warn("Lobby not found: " + lobbyName);
            return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);
        }
        targetLobby = it->second;
    }

    {
        lock_guard<mutex> lock(lobbyMutex);
        for (const auto& [_, lobby] : lobbies) {
            for (const auto& wp : lobby->getPlayers()) {
                if (auto existing = wp.lock()) {
                    if (existing == session) {
                        Logger::instance().warn("User already in another lobby: " + lobbyName);
                        return generateNegativeResponse(opcode, YOU_ARE_ALREADY_IN_ANOTHER_LOBBY);
                    }
                }
            }
        }
    }

    if (!targetLobby->addPlayer(session)) {
        Logger::instance().warn("Lobby is full: " + lobbyName);
        return generateNegativeResponse(opcode, LOBBY_IS_FULL);
    }

    Logger::instance().info("[LobbyManager]: Player added to lobby: " + lobbyName);

    targetLobby->setState(LobbyState::WAITING);
    targetLobby->clearReady();

    return generatePositiveResponse(opcode, JOIN_OK);
}

string LobbyManager::removePlayerFromLobby(const string& opcode,
                                           const string& lobbyName,
                                           shared_ptr<UserSession>& session)
{
    shared_ptr<Lobby> targetLobby;

    {
        lock_guard<mutex> lock(lobbyMutex);
        auto it = lobbies.find(lobbyName);
        if (it == lobbies.end()) {
            Logger::instance().warn("Lobby not found: " + lobbyName);
            return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);
        }
        targetLobby = it->second;
    }

    int before = targetLobby->getPlayerCount();
    targetLobby->removePlayer(session);
    int after  = targetLobby->getPlayerCount();

    if (before == after) {
        Logger::instance().warn("User not in lobby: " + lobbyName);
        return generateNegativeResponse(opcode, USER_NOT_IN_LOBBY);
    }

    targetLobby->setState(LobbyState::WAITING);
    targetLobby->clearReady();

    Logger::instance().info("Player removed from lobby: " + lobbyName);
    return generatePositiveResponse(opcode, LEAVE_OK);
}

string LobbyManager::toString(bool shouldBeLocked)
{
    if (shouldBeLocked) {
        lock_guard<mutex> lock(lobbyMutex);
        return toString(false);
    }

    ostringstream out;

    if (!lobbies.empty()) {
        out << "MENU[";
        for (auto it = lobbies.begin(); it != lobbies.end(); ++it) {
            out << it->second->toString();
            if (next(it) != lobbies.end())
                out << ";";
        }
        out << "]";
    } else {
        out << "MENU[" << NO_LOBBIES << "]";
    }

    return out.str();
}

shared_ptr<Lobby> LobbyManager::findLobbyByPlayer(const shared_ptr<UserSession>& session)
{
    lock_guard<mutex> lock(lobbyMutex);

    for (auto& [name, lobby] : lobbies) {
        for (auto& weak : lobby->getPlayers()) {
            if (auto player = weak.lock()) {
                if (player == session)
                    return lobby;
            }
        }
    }
    return nullptr;
}

unordered_map<string, shared_ptr<Lobby>>& LobbyManager::getLobbies() {
    return lobbies;
}

void LobbyManager::tick(ClientManager& clientManager) {
    lock_guard<mutex> lock(lobbyMutex);

    for (auto& [name, lobby] : lobbies) {
        if (lobby->shouldStartGame()) {
            Logger::instance().info("Tick: starting game in lobby: " + name);
            lobby->startGame(clientManager);
        }
    }
}


void LobbyManager::handlePlayerDisconnectedFinal(
    const std::shared_ptr<UserSession>& session,
    ClientManager& clientManager)
{
    if (!session)
        return;

    auto user = session->getUser();
    if (!user)
        return;

    std::string login = user->getLogin();

    Logger::instance().warn(
        "[DISCONNECT_FINAL] Handling final disconnect for user '" + login + "'"
    );

    auto lobby = findLobbyByPlayer(session);

    if (!lobby) {
        Logger::instance().info(
            "[DISCONNECT_FINAL] User '" + login + "' is not in any lobby. Nothing to clean."
        );
        return;
    }

    auto game = lobby->getGame();

    if (!game || !game->getIsActive()) {

        Logger::instance().info(
            "[DISCONNECT_FINAL] User '" + login +
            "' was in a lobby but not in an active game → removing from lobby."
        );

        lobby->removePlayer(session);
        clientManager.broadcastLobbyList(*this);
        return;
    }

    std::shared_ptr<UserSession> alivePlayer = nullptr;
    std::shared_ptr<UserSession> deadPlayer  = session;

    for (auto& wp : lobby->getPlayers()) {
        auto s = wp.lock();
        if (!s) continue;

        if (s == session)
            continue; 

        if (!s->getClient().expired()) {
            alivePlayer = s;
        }
    }

    if (!alivePlayer) {

        Logger::instance().warn(
            "[DISCONNECT_FINAL] Both players offline in lobby '" +
            lobby->getName() + "'. Resetting game."
        );

        lobby->resetGame();
        lobby->removePlayer(session);

        for (auto& wp : lobby->getPlayers()) {
            if (auto s = wp.lock()) {
                if (s->getClient().expired()) {
                    lobby->removePlayer(s);
                }
            }
        }

        clientManager.broadcastLobbyList(*this);
        return;
    }

    auto aliveUser = alivePlayer->getUser();
    string aliveLogin = aliveUser ? aliveUser->getLogin() : "<unknown>";

    {
        std::string notify =
            generatePositiveResponse(OPCODE_GAME, OPP_DISCONNECTED);

        Logger::instance().info(
            "[DISCONNECT_FINAL] Sending OPP_DISCONNECTED to '" +
            aliveLogin + "' (opponent '" + login + "' permanently offline)."
        );

        clientManager.sendMessageToUser(aliveLogin, notify);
    }

    char winnerSymbol = '?';
    int idx = 0;

    for (auto& wp : lobby->getPlayers()) {
        auto s = wp.lock();
        if (!s || !s->getUser()) continue;

        if (s->getUser()->getLogin() == aliveLogin)
            winnerSymbol = (idx == 0 ? PLAYER_SYMBOL_X : PLAYER_SYMBOL_O);

        idx++;
    }

    if (winnerSymbol == '?') {

        Logger::instance().error(
            "[DISCONNECT_FINAL] Cannot determine winner symbol for '" + aliveLogin + "'"
        );

    } else {

    string payload = std::string(GAME_ACTION_END)
                        + MESSAGE_DELIMITER
                        + GAME_RESULT_WIN
                        + MESSAGE_DELIMITER
                        + std::string(1, winnerSymbol);

    string msg = generateGameMessage(OPCODE_GAME, payload);

        Logger::instance().info(
            "[DISCONNECT_FINAL] Sending WIN notification to '" +
            aliveLogin + "' (opponent '" + login + "' timed out permanently)."
        );

        clientManager.sendMessageToUser(aliveLogin, msg);
    }

    lobby->resetGame();
    lobby->removePlayer(session);

    clientManager.broadcastLobbyList(*this);

    Logger::instance().info(
        "[DISCONNECT_FINAL] Cleanup completed for user '" + login + "'."
    );
}


