#include "Lobby.hpp"
#include "TicTacToeGame.hpp"
#include "ClientManager.hpp"
#include "LobbyManager.hpp"
#include "GameManager.hpp"
#include "Logger.hpp"
#include "Constants.hpp" 
#include "ClientConnection.hpp"
#include "Utils.hpp"

#include <algorithm>
#include <sstream>

using std::list;
using std::weak_ptr;
using std::shared_ptr;
using std::string;
using std::to_string;

int Lobby::nextIndex = 0;

Lobby::Lobby() : index(nextIndex++), name("Lobby id" + to_string(index + 1)) {}

Lobby::Lobby(const string& name) : index(nextIndex++), name(name) {}

int Lobby::getIndex() const { return index; }

string Lobby::getName() const { return name; }

int Lobby::getCapacity() const { return capacity; }

int Lobby::getPlayerCount() const {
    int cnt = 0;
    for (auto& p : players) if (p.lock()) ++cnt;
    return cnt;
}

bool Lobby::addPlayer(const shared_ptr<UserSession>& session) {

    auto login = session && session->getUser()
                 ? session->getUser()->getLogin()
                 : "<unknown>";

    Logger::instance().info("[" + name + "] addPlayer: requested for user '" + login + "'");

    int before = players.size();
    players.remove_if([](const weak_ptr<UserSession>& wp){
        return wp.expired();
    });
    int after = players.size();

    if (before != after) {
        Logger::instance().warn("[" + name + "] cleaned expired players: "+ std::to_string(before) + " → " + std::to_string(after)
        );
    }

    for (auto& wp : players) {
        if (auto p = wp.lock()) {
            if (p == session) {
                Logger::instance().warn(
                    "[" + name + "] user '" + login + "' is already in this lobby"
                );
                return false;
            }
        }
    }

    if ((int)players.size() >= capacity) {
        Logger::instance().warn(
            "[" + name + "] lobby is FULL (" +
            std::to_string(players.size()) + "/" +
            std::to_string(capacity) + "). Rejecting user '" + login + "'."
        );
        return false;
    }

    players.push_back(session);
    session->setLobby(shared_from_this());

    if (auto u = session->getUser()) {
        readyPlayers.erase(u->getLogin());
    }

    Logger::instance().info(
        "[Lobby " + name + "] Player added: '" + login + "' (now "
        + std::to_string(players.size()) + "/" + std::to_string(capacity) + ")"
    );

    return true;
}


void Lobby::removePlayer(const shared_ptr<UserSession>& session) {

    players.remove_if([&](const weak_ptr<UserSession>& wp) {
        return wp.lock() == session;
    });

    if (session) {
        if (session->getLobby().lock().get() == this)
            session->setLobby(nullptr);
        if (auto u = session->getUser())
            readyPlayers.erase(u->getLogin());
    }

    if (game && (int)players.size() < capacity) {
        Logger::instance().info("[Lobby] Player left, resetting game in lobby: " + name);
        game.reset();
        state = LobbyState::WAITING;
        readyPlayers.clear();
    }
}

bool Lobby::isFull() const {
    int cnt = 0;
    for (auto& wp : players) if (wp.lock()) ++cnt;
    return cnt >= capacity;
}



void Lobby::startGame(ClientManager& clientManager) {
    {

        if (game || (int)players.size() < capacity)
            return;

        int onlinePlayers = 0;
        for (const auto& weak : players) {
            auto session = weak.lock();
            auto user = session ? session->getUser() : nullptr;
            if (!session || !user || !user->isOnline() ||
                session->getState() != ConnectionState::ONLINE ||
                session->getClient().expired())
                return;
            ++onlinePlayers;
        }
        if (onlinePlayers != capacity) return;

        game = std::make_shared<TicTacToeGame>(shared_from_this());

        Logger::instance().info("Starting TicTacToe game in lobby: " + name);

        state = LobbyState::IN_GAME;
        readyPlayers.clear();
    }

    GameManager::startGameForLobby(OPCODE_GAME, shared_from_this(), clientManager);
}

void Lobby::resetGame() {
    for (const auto& weak : players) {
        if (auto session = weak.lock()) {
            session->setLobby(nullptr);
            if (auto client = session->getClient().lock())
                client->queueMessage(generateGameMessage(OPCODE_GAME, "STATE;-1;GENERAL;0;;0;NONE;WAITING"));
        }
    }
    players.clear();
    game.reset();
    state = LobbyState::WAITING;
    readyPlayers.clear();
}


string Lobby::toString() const {

    int cnt = 0;
    for (auto& wp : players) if (wp.lock()) ++cnt;

    std::ostringstream out;
    out << "LOBBY[" << index << ";" << name << ";"
        << cnt << "/" << capacity << ";"
        << (game ? "1" : "0") << ";";

    bool first = true;
    for (auto& wp : players) {
        if (auto s = wp.lock()) {
            if (!first) out << ",";
            first = false;

            auto u = s->getUser();
            out << (u ? u->getName() : "unknown");
        }
    }

    out << "]";
    return out.str();
}


void Lobby::markReady(const string& login) {
    readyPlayers.insert(login);
}

bool Lobby::isReady(const string& login) const {
    return readyPlayers.count(login) > 0;
}



void Lobby::clearReady() {
    readyPlayers.clear();
}


list<weak_ptr<UserSession>> Lobby::getPlayers() const {
    return players;
}

shared_ptr<TicTacToeGame> Lobby::getGame() const {
    return game;
}

LobbyState Lobby::getState() const {
    return state;
}

void Lobby::setState(LobbyState s) {
    state = s;
}

bool Lobby::shouldStartGame() const {
    if (state != LobbyState::WAITING || players.size() != static_cast<size_t>(capacity) ||
        readyPlayers.size() != static_cast<size_t>(capacity))
        return false;

    for (const auto& weak : players) {
        auto session = weak.lock();
        auto user = session ? session->getUser() : nullptr;
        if (!session || !user || !user->isOnline() ||
            session->getState() != ConnectionState::ONLINE ||
            session->getClient().expired())
            return false;
    }
    return true;
}

void Lobby::pauseGameForDisconnectedPlayer(const shared_ptr<UserSession>& disconnected)
{

    if (!game || !game->getIsActive())
        return;

    game->pauseGame("player disconnected");

    auto u = disconnected->getUser();
    string login = u ? u->getLogin() : "<unknown>";
    Logger::instance().warn("[Lobby] Pausing game in lobby " + name +
                            " because player '" + login + "' disconnected");
}

void Lobby::resumeGameIfPossible()
{

    if (!game || !game->getIsActive() || !game->getIsPaused())
        return;

    bool allOnline = true;

    for (auto& wp : players)
    {
        if (auto s = wp.lock())
        {
            if (!s->getUser() || !s->getUser()->isOnline())
                allOnline = false;
        }
    }

    if (!allOnline)
        return;

    game->resumeGame();

    Logger::instance().info("[Lobby] Game resumed in lobby " + name);
}

bool Lobby::hasDisconnectedPlayers() const
{

    for (auto& wp : players)
    {
        if (auto s = wp.lock())
        {
            auto user = s->getUser();
            if (!user || !user->isOnline())
                return true;
        }
    }
    return false;
}
