#include "TicTacToeGame.hpp"
#include "Logger.hpp"
#include "Constants.hpp"

#include <sstream>
#include <stdexcept>

TicTacToeGame::TicTacToeGame() {
    reset();
    Logger::instance().info(prefix() + "TicTacToeGame created (default)");
}

TicTacToeGame::TicTacToeGame(std::shared_ptr<Lobby> lobbyPtr)
    : lobby(lobbyPtr)
{
    if (lobbyPtr) {
        lobbyIndex = lobbyPtr->getIndex();
        lobbyName = lobbyPtr->getName();
    }
    reset();
    Logger::instance().info(prefix() + "TicTacToeGame created for lobby");
}

void TicTacToeGame::start() {
    reset();
    isActive = true;
    currentTurn = PLAYER_SYMBOL_X;

    Logger::instance().info(prefix() + "Game started: X begins");
}

void TicTacToeGame::reset() {
    for (auto& row : board)
        row.fill(' ');

    currentTurn = PLAYER_SYMBOL_X;
    isActive = false;
    isPaused = false;

    Logger::instance().info(prefix() + "Board reset");
}

void TicTacToeGame::end() {
    isActive = false;
    isPaused = false;
    Logger::instance().info(prefix() + "Game ended");
}

bool TicTacToeGame::makeMove(char playerSymbol, int row, int col) {
    if (!isActive || isPaused) {
        Logger::instance().warn(prefix() + "Move rejected: game not active or paused");
        return false;
    }

    if (!isValidMove(row, col)) {
        Logger::instance().warn(prefix() + "Invalid move coordinates: (" +
                                std::to_string(row + 1) + "," + std::to_string(col + 1) + ")");
        return false;
    }

    if (board[row][col] != ' ') {
        Logger::instance().warn(prefix() + "Cell already occupied at (" +
                                std::to_string(row + 1) + "," + std::to_string(col + 1) + ")");
        return false;
    }

    if (playerSymbol != currentTurn) {
        Logger::instance().warn(prefix() + "Wrong turn: Player " +
                                std::string(1, playerSymbol) +
                                " tried to move, but current turn is " +
                                std::string(1, currentTurn));
        return false;
    }

    board[row][col] = playerSymbol;

    Logger::instance().info(prefix() + "Move accepted: " + std::string(1, playerSymbol) +
                            " -> (" + std::to_string(row + 1) + "," + std::to_string(col + 1) + ")");

    return true;
}

bool TicTacToeGame::checkWinner(char symbol) const {
    if (symbol != PLAYER_SYMBOL_X && symbol != PLAYER_SYMBOL_O) return false;

    constexpr int directions[4][2] = {
        {0, 1},  // horizontal
        {1, 0},  // vertical
        {1, 1},  // diagonal down-right
        {1, -1}  // diagonal down-left
    };

    for (int row = 0; row < BOARD_SIZE; ++row) {
        for (int col = 0; col < BOARD_SIZE; ++col) {
            if (board[row][col] != symbol) continue;

            for (const auto& direction : directions) {
                int count = 1;
                int nextRow = row + direction[0];
                int nextCol = col + direction[1];

                while (nextRow >= 0 && nextRow < BOARD_SIZE &&
                       nextCol >= 0 && nextCol < BOARD_SIZE &&
                       board[nextRow][nextCol] == symbol) {
                    if (++count >= WIN_LENGTH) return true;
                    nextRow += direction[0];
                    nextCol += direction[1];
                }
            }
        }
    }

    return false;
}

bool TicTacToeGame::isBoardFull() const {
    for (const auto& row : board)
        for (char cell : row)
            if (cell == ' ')
                return false;
    return true;
}

char TicTacToeGame::getCurrentTurn() const {
    return currentTurn;
}

void TicTacToeGame::switchTurn() {
    currentTurn = (currentTurn == PLAYER_SYMBOL_X) ? PLAYER_SYMBOL_O : PLAYER_SYMBOL_X;
    Logger::instance().info(prefix() + "Turn switched: now " + std::string(1, currentTurn));
}



bool TicTacToeGame::getIsActive() const {
    return isActive;
}

std::optional<char> TicTacToeGame::getWinner() const {
    if (checkWinner(PLAYER_SYMBOL_X)) return PLAYER_SYMBOL_X;
    if (checkWinner(PLAYER_SYMBOL_O)) return PLAYER_SYMBOL_O;
    return std::nullopt;
}


void TicTacToeGame::pauseGame(const std::string& reason) {
    if (!isActive) return;
    isPaused = true;
    Logger::instance().warn(prefix() + "Game paused. Reason: " + reason);
}

void TicTacToeGame::resumeGame() {
    if (!isActive) return;
    if (!isPaused) return;
    isPaused = false;
    Logger::instance().info(prefix() + "Game resumed.");
}

bool TicTacToeGame::getIsPaused() const {
    return isPaused;
}

bool TicTacToeGame::isValidMove(int row, int col) const {
    return (row >= 0 && row < BOARD_SIZE && col >= 0 && col < BOARD_SIZE);
}

std::string TicTacToeGame::prefix() const {
    std::ostringstream ss;
    ss << "[" << lobbyName << "] ";
    return ss.str();
}
