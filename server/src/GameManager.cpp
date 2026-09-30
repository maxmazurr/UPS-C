#include "GameManager.hpp"
#include "Logger.hpp"
#include "Constants.hpp"
#include "ClientManager.hpp"
#include "Lobby.hpp"
#include "TicTacToeGame.hpp"
#include "UserSession.hpp"
#include "Utils.hpp"
#include "ClientConnection.hpp"
#include "LobbyManager.hpp"

#include <sstream>
#include <charconv>

using std::string;
using std::shared_ptr;
using std::vector;
using std::to_string;
using std::ostringstream;

namespace {
bool parseMoveCoordinate(const string& value, int& coordinate) {
    if (value.empty()) return false;
    const char* begin = value.data();
    const auto parsed = std::from_chars(begin, begin + value.size(), coordinate);
    return parsed.ec == std::errc{} && parsed.ptr == begin + value.size();
}
}

std::string GameManager::handlePlayerReady(const string& opcode,
                                           shared_ptr<ClientConnection>& client,
                                           ClientManager& clientManager,
                                           LobbyManager& lobbyManager,
                                           const vector<string>& parts)
{
    if (parts.size() != 1)
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);

    auto session = client->getSession().lock();
    if (!session)
        return generateNegativeResponse(opcode, SESSION_EXPIRED);

    auto user = session->getUser();
    if (!user)
        return generateNegativeResponse(opcode, INTERNAL_ERROR);

    auto lobby = lobbyManager.findLobbyByPlayer(session);
    if (!lobby)
        return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);

    if (lobby->getGame() || lobby->getState() != LobbyState::WAITING)
        return generateNegativeResponse(opcode, GAME_ALREADY_STARTED);

    const bool readinessChanged = !lobby->isReady(user->getLogin());
    lobby->markReady(user->getLogin());

    if (readinessChanged) {
        for (const auto& weakPlayer : lobby->getPlayers()) {
            auto opponent = weakPlayer.lock();
            if (!opponent || opponent == session) continue;
            clientManager.sendRoomState(opponent, lobby);
            break;
        }
    }

    Logger::instance().info(
        "Player marked READY in lobby [" + lobby->getName() + "]: " + user->getLogin()
    );

    return generatePositiveResponse(opcode, READY_OK);
}

void GameManager::startGameForLobby(const string& opcode,
                                    shared_ptr<Lobby> lobby,
                                    ClientManager& clientManager)
{
    if (!lobby || !lobby->isFull() || lobby->hasDisconnectedPlayers()) return;
    Logger::instance().info("[GameManager] startGameForLobby for lobby=" + lobby->getName());

    auto game = lobby->getGame();
    if (!game) {
        Logger::instance().warn("[GameManager] game is null");
        return;
    }

    game->start();

    int index = 0;
    for (auto& weak : lobby->getPlayers()) {
        if (auto s = weak.lock()) {
            auto u = s->getUser();
            if (!u) continue;

            char symbol = (index == 0 ? PLAYER_SYMBOL_X : PLAYER_SYMBOL_O);

            string payload = string(GAME_ACTION_START)
                           + MESSAGE_DELIMITER
                           + string(1, symbol);

            string msg = generateGameMessage(opcode, payload);

            Logger::instance().info("[GameManager] Sending START to player " + u->getLogin());

            clientManager.sendMessageToUser(u->getLogin(), msg);
            index++;
        }
    }

    string payload = string(GAME_ACTION_TURN)
                   + MESSAGE_DELIMITER
                   + string(1, PLAYER_SYMBOL_X);

    string msg = generateGameMessage(opcode, payload);

    Logger::instance().info("[GameManager] Broadcasting TURN;X to lobby: " + lobby->getName());

    clientManager.broadcastToLobby(lobby, msg);
}


string GameManager::handleGameMove(const string& opcode,
                                   shared_ptr<ClientConnection>& client,
                                   ClientManager& clientManager,
                                   LobbyManager& lobbyManager,
                                   const vector<string>& parts)
{
    if (parts.size() != 3) {
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    auto session = client->getSession().lock();
    if (!session) {
        return generateNegativeResponse(opcode, SESSION_EXPIRED);
    }

    auto user = session->getUser();
    if (!user) {
        return generateNegativeResponse(opcode, INTERNAL_ERROR);
    }

    std::string login = user->getLogin();

    int row = -1;
    int col = -1;
    if (!parseMoveCoordinate(parts[1], row) || !parseMoveCoordinate(parts[2], col)) {
        return generateNegativeResponse(opcode, INVALID_MESSAGE_FORMAT);
    }

    if (row < 0 || row >= TicTacToeGame::BOARD_SIZE ||
        col < 0 || col >= TicTacToeGame::BOARD_SIZE) {
        return generateNegativeResponse(opcode, INVALID_MOVE);
    }

    auto lobby = lobbyManager.findLobbyByPlayer(session);
    if (!lobby) {
        return generateNegativeResponse(opcode, LOBBY_NOT_FOUND);
    }

    auto game = lobby->getGame();
    if (!game) {
        return generateNegativeResponse(opcode, GAME_NOT_STARTED);
    }

    if (!game->getIsActive()) {
        return generateNegativeResponse(opcode, GAME_NOT_STARTED);
    }
    if (game->getIsPaused()) {
        return generateNegativeResponse(opcode, GAME_NOT_STARTED);
    }

    auto activeClient = session->getClient().lock();
    if (!activeClient || activeClient != client ||
        session->getState() != ConnectionState::ONLINE) {
        return generateNegativeResponse(opcode, SESSION_EXPIRED);
    }

    char playerSymbol = '?';

    auto players = lobby->getPlayers();
    int aliveIndex = 0;

    for (auto& wp : players) {
        auto s = wp.lock();
        if (!s) continue;

        auto u = s->getUser();
        if (!u) continue;

        if (u->getLogin() == login) {
            if (aliveIndex == 0)
                playerSymbol = PLAYER_SYMBOL_X;
            else if (aliveIndex == 1)
                playerSymbol = PLAYER_SYMBOL_O;
            break;
        }

        ++aliveIndex;
    }

    if (playerSymbol != PLAYER_SYMBOL_X && playerSymbol != PLAYER_SYMBOL_O) {
        Logger::instance().warn("[GameManager] Cannot resolve symbol for player: " + login);
        return generateNegativeResponse(opcode, INTERNAL_ERROR);
    }

    if (game->getCurrentTurn() != playerSymbol) {
        return generateNegativeResponse(opcode, NOT_YOUR_TURN);
    }

    if (!game->makeMove(playerSymbol, row, col)) {
        return generateNegativeResponse(opcode, INVALID_MOVE);
    }

    Logger::instance().info(
        "[GameManager] Move accepted: " + login +
        " (" + string(1, playerSymbol) + ") -> " +
        std::to_string(row) + "," + std::to_string(col)
    );

    string ack = generatePositiveResponse(opcode, MOVE_OK);

    {
        string payload = string(GAME_ACTION_UPDATE)
                       + MESSAGE_DELIMITER + std::to_string(row)
                       + MESSAGE_DELIMITER + std::to_string(col)
                       + MESSAGE_DELIMITER + string(1, playerSymbol);

        string msg = generateGameMessage(opcode, payload);

        clientManager.broadcastToLobby(lobby, msg);
    }

    if (game->checkWinner(playerSymbol)) {
        game->end();

        string payload = string(GAME_ACTION_END)
                       + MESSAGE_DELIMITER + GAME_RESULT_WIN
                       + MESSAGE_DELIMITER + string(1, playerSymbol);

        string msg = generateGameMessage(opcode, payload);

        clientManager.broadcastToLobby(lobby, msg);
        lobby->resetGame();
        clientManager.broadcastLobbyList(lobbyManager);
        return ack;
    }

    if (game->isBoardFull()) {
        game->end();

        string payload = string(GAME_ACTION_END) + MESSAGE_DELIMITER + GAME_RESULT_DRAW;

        string msg = generateGameMessage(opcode, payload);

        clientManager.broadcastToLobby(lobby, msg);
        lobby->resetGame();
        clientManager.broadcastLobbyList(lobbyManager);
        return ack;
    }

    game->switchTurn();
    char nextTurn = game->getCurrentTurn();

    {
        string payload = string(GAME_ACTION_TURN) + MESSAGE_DELIMITER + string(1, nextTurn);
        string msg = generateGameMessage(opcode, payload);

        clientManager.broadcastToLobby(lobby, msg);
    }

    return ack;
}

void GameManager::restoreGameStateForPlayer(
    const std::shared_ptr<Lobby>& lobby,
    const std::shared_ptr<UserSession>& targetSession,
    ClientManager& clientManager)
{
    if (!lobby || !targetSession)
        return;

    auto game = lobby->getGame();
    if (!game || !game->getIsActive())
        return;

    auto user = targetSession->getUser();
    if (!user) return;

    string login = user->getLogin();

    char symbol = '?';
    int index = 0;

    for (auto& wp : lobby->getPlayers()) {
        auto s = wp.lock();
        if (!s) continue;

        auto u = s->getUser();
        if (!u) continue;

        if (u->getLogin() == login) {
            symbol = (index == 0 ? PLAYER_SYMBOL_X : PLAYER_SYMBOL_O);
            break;
        }
        index++;
    }

    if (symbol != PLAYER_SYMBOL_X && symbol != PLAYER_SYMBOL_O) {
        Logger::instance().warn(
            "[GameManager] restoreGame: cannot resolve symbol for " + login
        );
        return;
    }

    {
        string payload = string(GAME_ACTION_RESTORE)
                       + MESSAGE_DELIMITER
                       + string(1, symbol);

        string msg = generateGameMessage(OPCODE_GAME, payload);

        clientManager.sendMessageToUser(login, msg);

        Logger::instance().info(
            "[GameManager] Sent RESTORE to " + login +
            " with symbol " + symbol
        );
    }

    const auto& board = game->getBoard();
    for (int row = 0; row < TicTacToeGame::BOARD_SIZE; ++row) {
        for (int col = 0; col < TicTacToeGame::BOARD_SIZE; ++col) {
            if (board[row][col] == ' ') continue;
            const string payload = string(GAME_ACTION_UPDATE) + MESSAGE_DELIMITER +
                to_string(row) + MESSAGE_DELIMITER + to_string(col) +
                MESSAGE_DELIMITER + board[row][col];
            clientManager.sendMessageToUser(login, generateGameMessage(OPCODE_GAME, payload));
        }
    }

    char turn = game->getCurrentTurn();

    {
        string payload = string(GAME_ACTION_TURN)
                       + MESSAGE_DELIMITER
                       + string(1, turn);

        string msg = generateGameMessage(OPCODE_GAME, payload);

        clientManager.sendMessageToUser(login, msg);
    }

    Logger::instance().info(
        "[GameManager] Sent full restore to " + login + ")"
    );
}
