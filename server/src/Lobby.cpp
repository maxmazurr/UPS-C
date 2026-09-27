#include "Lobby.hpp"
#include "TicTacToeGame.hpp"
#include "ClientManager.hpp"
#include "LobbyManager.hpp"
#include "GameManager.hpp"
#include "Logger.hpp"
#include "Constants.hpp" 

#include <algorithm>
#include <sstream>

using std::list;
using std::weak_ptr;
using std::lock_guard;
using std::mutex;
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
    lock_guard<mutex> lock(lobbyMutex);
    int cnt = 0;
    for (auto& p : players) if (p.lock()) ++cnt;
    return cnt;
}

bool Lobby::addPlayer(const shared_ptr<UserSession>& session) {
    lock_guard<mutex> lock(lobbyMutex);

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
    lock_guard<mutex> lock(lobbyMutex);

    players.remove_if([&](const weak_ptr<UserSession>& wp) {
        return wp.lock() == session;
    });

    if (auto u = session->getUser())
        readyPlayers.erase(u->getLogin());

    if (game && (int)players.size() < capacity) {
        Logger::instance().info("[Lobby] Player left, resetting game in lobby: " + name);
        game.reset();
        state = LobbyState::WAITING;
        readyPlayers.clear();
    }
}

bool Lobby::isFull() const {
    lock_guard<mutex> lock(lobbyMutex);
    int cnt = 0;
    for (auto& wp : players) if (wp.lock()) ++cnt;
    return cnt >= capacity;
}



void Lobby::startGame(ClientManager& clientManager) {
    shared_ptr<UserSession> firstPlayer;
    {
        lock_guard<mutex> lock(lobbyMutex);

        if (game || (int)players.size() < capacity)
            return;

        firstPlayer = players.front().lock();
        if (!firstPlayer) {
            Logger::instance().warn("[Lobby] First player expired in lobby " + name);
            return;
        }

        game = std::make_shared<TicTacToeGame>(shared_from_this());

        Logger::instance().info("Starting TicTacToe game in lobby: " + name);

        state = LobbyState::IN_GAME;
        readyPlayers.clear();
    }

    GameManager::startGameForLobby(OPCODE_GAME, shared_from_this(), clientManager);
}

void Lobby::resetGame() {
    lock_guard<mutex> lock(lobbyMutex);
    game.reset();
    state = LobbyState::WAITING;
    readyPlayers.clear();
}


string Lobby::toString() const {
    lock_guard<mutex> lock(lobbyMutex);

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
    lock_guard<mutex> lock(lobbyMutex);
    readyPlayers.insert(login);
}

bool Lobby::isReady(const string& login) const {
    lock_guard<mutex> lock(lobbyMutex);
    return readyPlayers.count(login) > 0;
}

bool Lobby::allReady() const {
    lock_guard<mutex> lock(lobbyMutex);

    int alive = 0;
    for (auto& wp : players) if (wp.lock()) ++alive;

    return (alive == capacity) && (readyPlayers.size() == capacity);
}

void Lobby::clearReady() {
    lock_guard<mutex> lock(lobbyMutex);
    readyPlayers.clear();
}


list<weak_ptr<UserSession>> Lobby::getPlayers() const {
    lock_guard<mutex> lock(lobbyMutex);
    return players;
}

shared_ptr<TicTacToeGame> Lobby::getGame() const {
    lock_guard<mutex> lock(lobbyMutex);
    return game;
}

LobbyState Lobby::getState() const {
    lock_guard<mutex> lock(lobbyMutex);
    return state;
}

void Lobby::setState(LobbyState s) {
    lock_guard<mutex> lock(lobbyMutex);
    state = s;
}

bool Lobby::shouldStartGame() const {
    lock_guard<mutex> lock(lobbyMutex);
    return (state == LobbyState::WAITING &&
            players.size() == capacity &&
            readyPlayers.size() == capacity);
}

void Lobby::pauseGameForDisconnectedPlayer(const shared_ptr<UserSession>& disconnected)
{
    lock_guard<mutex> lock(lobbyMutex);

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
    lock_guard<mutex> lock(lobbyMutex);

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
    lock_guard<mutex> lock(lobbyMutex);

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
