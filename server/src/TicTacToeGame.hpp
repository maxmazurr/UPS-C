#ifndef SERVER_TICTACTOEGAME_HPP
#define SERVER_TICTACTOEGAME_HPP

#include <array>
#include <memory>
#include <string>
#include <optional>
#include "Lobby.hpp"

class Lobby;

/**
 * @brief Represents a single instance of a Tic-Tac-Toe game.
 *
 * Each Lobby owns exactly one TicTacToeGame instance once both players join.
 * The class manages the game board, turn order, validation of moves,
 * and win/draw detection. It also caches lobby information for logging,
 * so that multiple parallel games can be easily distinguished in logs.
 */
class TicTacToeGame {
private:
    std::weak_ptr<Lobby> lobby;          ///< Weak reference to the parent lobby (non-owning)
    int lobbyIndex = -1;                 ///< Cached lobby index for identification
    std::string lobbyName = "Unknown";   ///< Cached lobby name for identification in logs

    std::array<std::array<char, 3>, 3> board{};  ///< 3x3 board: 'X', 'O', or ' ' (empty)
    char currentTurn = 'X';                      ///< Symbol of the player whose turn it is
    bool isActive = false;                       ///< True if the game is currently in progress
    bool isPaused = false;

public:
    /**
     * @brief Default constructor.
     * Initializes an empty board and sets inactive state.
     */
    TicTacToeGame();

    /**
     * @brief Constructs a TicTacToeGame associated with a given Lobby.
     * Caches lobby information (index and name) for logging purposes.
     * @param lobbyPtr Shared pointer to the parent lobby.
     */
    explicit TicTacToeGame(std::shared_ptr<Lobby> lobbyPtr);

    /**
     * @brief Starts a new game session.
     * Clears the board, activates the game, and sets the first turn to 'X'.
     */
    void start();

    /**
     * @brief Resets the board and state without starting a new game.
     * Useful when reusing the same game instance after a match ends.
     */
    void reset();

    /**
     * @brief Ends the current game and marks it as inactive.
     */
    void end();

    /**
     * @brief Attempts to make a move for the given player.
     * Validates bounds, cell availability, and turn order.
     *
     * @param playerSymbol The symbol of the player ('X' or 'O').
     * @param row The row index (0–2).
     * @param col The column index (0–2).
     * @return true if the move is valid and applied; false otherwise.
     */
    bool makeMove(char playerSymbol, int row, int col);

    /**
     * @brief Checks whether the given player has a winning combination.
     * @param symbol The player symbol ('X' or 'O').
     * @return true if the player has won; false otherwise.
     */
    bool checkWinner(char symbol) const;

    /**
     * @brief Checks if the board is completely filled.
     * @return true if no empty cells remain (draw condition).
     */
    bool isBoardFull() const;

    /**
     * @brief Returns the symbol of the player whose turn it currently is.
     */
    char getCurrentTurn() const;

    /**
     * @brief Switches the turn to the opposite player.
     * 'X' -> 'O' or 'O' -> 'X'.
     */
    void switchTurn();

    /**
     * @brief Serializes the current board state into a comma-separated string.
     * Example output: "X,O,_,_,X,_,_,O,X"
     * @return A string representing the board state.
     */
    std::string serializeBoard() const;

    /**
     * @brief Returns whether the game is currently active.
     */
    bool getIsActive() const;

    /**
     * @brief Returns the winner if one exists.
     * @return 'X' or 'O' if there is a winner; std::nullopt otherwise.
     */
    std::optional<char> getWinner() const;

/**
     * @brief Temporarily pauses the game.
     *
     * @param reason Human-readable reason for pausing (used for logging).
     */
    void pauseGame(const std::string& reason);

    /**
     * @brief Resumes a previously paused game.
     *
     */
    void resumeGame();

    /**
     * @brief Indicates whether the game is currently paused.
     *
     * @return true if the game is paused; false otherwise.
     */
    bool getIsPaused() const;

private:
    /**
     * @brief Validates that the move coordinates are within bounds.
     * @param row Row index (0–2).
     * @param col Column index (0–2).
     * @return true if coordinates are valid.
     */
    bool isValidMove(int row, int col) const;

    /**
     * @brief Returns a logging prefix identifying the lobby this game belongs to.
     * Example: "[Lobby 2 - RoomAlpha] "
     *
     * Used internally in all Logger outputs to distinguish between concurrent games.
     */
    std::string prefix() const;
};

#endif // SERVER_TICTACTOEGAME_HPP
