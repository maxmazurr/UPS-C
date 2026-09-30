#include "LobbyManager.hpp"
#include "Constants.hpp"
#include "ClientManager.hpp"
#include "ClientConnection.hpp"
#include "Utils.hpp"
#include "Logger.hpp"
#include "TicTacToeGame.hpp"

#include <sstream>
#include <algorithm>

using std::ostringstream;
using std::string;
using std::make_shared;
using std::to_string;

void LobbyManager::createLobby(int count, const string& namePrefix) {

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
        auto it = lobbies.find(lobbyName);
        if (it == lobbies.end()) {
            Logger::instance().warn("Lobby not found: " + lobbyName);
            return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);
        }
        targetLobby = it->second;
    }

    {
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

    return generatePositiveResponse(opcode, JOIN_OK);
}

string LobbyManager::removePlayerFromLobby(const string& opcode,
                                           const string& lobbyName,
                                           shared_ptr<UserSession>& session)
{
    shared_ptr<Lobby> targetLobby;

    {
        auto it = lobbies.find(lobbyName);
        if (it == lobbies.end()) {
            Logger::instance().warn("Lobby not found: " + lobbyName);
            return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);
        }
        targetLobby = it->second;
    }

    auto players = targetLobby->getPlayers();
    bool member = false;
    for (const auto& weak : players)
        if (weak.lock() == session) member = true;
    if (!member) {
        Logger::instance().warn("User not in lobby: " + lobbyName);
        return generateNegativeResponse(opcode, USER_NOT_IN_LOBBY);
    }

    auto game = targetLobby->getGame();
    if (game && game->getIsActive()) {
        int index = 0;
        for (const auto& weak : players) {
            auto player = weak.lock();
            if (!player) continue;
            if (player != session) {
                auto user = player->getUser();
                auto client = player->getClient().lock();
                if (user && user->isOnline() && client) {
                    client->queueMessage(generatePositiveResponse(OPCODE_GAME, OPP_DISCONNECTED));
                    const char symbol = index == 0 ? PLAYER_SYMBOL_X : PLAYER_SYMBOL_O;
                    const string payload = string(GAME_ACTION_END) + MESSAGE_DELIMITER +
                        GAME_RESULT_WIN + MESSAGE_DELIMITER + string(1, symbol);
                    client->queueMessage(generateGameMessage(OPCODE_GAME, payload));
                }
            }
            ++index;
        }
    }

    targetLobby->resetGame();

    Logger::instance().info("Player removed from lobby: " + lobbyName);
    return generatePositiveResponse(opcode, LEAVE_OK);
}

string LobbyManager::toString()
{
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



void LobbyManager::tick(ClientManager& clientManager) {

    for (auto& [name, lobby] : lobbies) {
        if (lobby->shouldStartGame()) {
            Logger::instance().info("Tick: starting game in lobby: " + name);
            lobby->startGame(clientManager);
            clientManager.broadcastLobbyList(*this);
        }
    }
}


void LobbyManager::handlePlayerDisconnectedFinal(
    const std::shared_ptr<UserSession>& session,
    ClientManager& clientManager)
{
    if (!session) return;
    auto user = session->getUser();
    if (!user) return;

    const string login = user->getLogin();
    auto lobby = findLobbyByPlayer(session);
    if (!lobby) return;

    auto game = lobby->getGame();
    const auto players = lobby->getPlayers();
    int index = 0;
    for (const auto& weak : players) {
        auto player = weak.lock();
        if (!player) continue;
        if (player != session) {
            auto opponent = player->getUser();
            if (opponent && opponent->isOnline() && !player->getClient().expired()) {
                const string opponentLogin = opponent->getLogin();
                clientManager.sendMessageToUser(
                    opponentLogin, generatePositiveResponse(OPCODE_GAME, OPP_DISCONNECTED));
                if (game && game->getIsActive()) {
                    const char symbol = index == 0 ? PLAYER_SYMBOL_X : PLAYER_SYMBOL_O;
                    const string payload = string(GAME_ACTION_END) + MESSAGE_DELIMITER +
                        GAME_RESULT_WIN + MESSAGE_DELIMITER + string(1, symbol);
                    clientManager.sendMessageToUser(
                        opponentLogin, generateGameMessage(OPCODE_GAME, payload));
                }
            }
        }
        ++index;
    }

    lobby->resetGame();
    clientManager.broadcastLobbyList(*this);
    Logger::instance().info("[DISCONNECT_FINAL] Returned room members to lobby after '" + login + "' expired");
}


