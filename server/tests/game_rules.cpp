#include "TicTacToeGame.hpp"

#include <cassert>
#include <initializer_list>
#include <utility>

using Move = std::pair<int, int>;

void placeMove(TicTacToeGame& game, char player, int row, int col) {
    const bool accepted = game.makeMove(player, row, col);
    assert(accepted);
    game.switchTurn();
}

void playXs(TicTacToeGame& game,
            std::initializer_list<Move> positions,
            int& nextFillerColumn) {
    for (const auto& position : positions) {
        if (game.getCurrentTurn() == 'O') {
            assert(nextFillerColumn < TicTacToeGame::BOARD_SIZE);
            placeMove(game, 'O', 0, nextFillerColumn);
            nextFillerColumn += 2;
        }

        placeMove(game, 'X', position.first, position.second);
    }
}

bool winsAt(std::initializer_list<Move> positions) {
    TicTacToeGame game;
    game.start();
    int nextFillerColumn = 0;
    playXs(game, positions, nextFillerColumn);
    return game.checkWinner('X');
}

void testDrawBoard() {
    TicTacToeGame game;
    game.start();

    for (int move = 0; move < TicTacToeGame::BOARD_SIZE * TicTacToeGame::BOARD_SIZE; ++move) {
        const char player = game.getCurrentTurn();
        bool placed = false;

        for (int row = 0; row < TicTacToeGame::BOARD_SIZE && !placed; ++row) {
            for (int col = 0; col < TicTacToeGame::BOARD_SIZE; ++col) {
                const char pattern = (row + 2 * col) % 4 < 2 ? 'X' : 'O';
                if (pattern != player || game.getBoard()[row][col] != ' ') continue;

                placeMove(game, player, row, col);
                placed = true;
                break;
            }
        }

        assert(placed);
    }

    assert(game.isBoardFull());
    assert(!game.checkWinner('X'));
    assert(!game.checkWinner('O'));
    assert(!game.checkWinner(' '));
}

int main() {
    static_assert(TicTacToeGame::BOARD_SIZE == 10);
    static_assert(TicTacToeGame::WIN_LENGTH == 5);

    const bool horizontalWin = winsAt({{9, 5}, {9, 6}, {9, 7}, {9, 8}, {9, 9}});
    const bool verticalWin = winsAt({{5, 9}, {6, 9}, {7, 9}, {8, 9}, {9, 9}});
    const bool diagonalWin = winsAt({{5, 5}, {6, 6}, {7, 7}, {8, 8}, {9, 9}});
    const bool reverseDiagonalWin = winsAt({{0, 9}, {1, 8}, {2, 7}, {3, 6}, {4, 5}});
    assert(horizontalWin);
    assert(verticalWin);
    assert(diagonalWin);
    assert(reverseDiagonalWin);

    const bool fourInARowWins = winsAt({{9, 5}, {9, 6}, {9, 7}, {9, 8}});
    const bool separatedMarksWin = winsAt({{9, 4}, {9, 5}, {9, 7}, {9, 8}});
    assert(!fourInARowWins);
    assert(!separatedMarksWin);

    TicTacToeGame extendedWin;
    extendedWin.start();
    int nextFillerColumn = 0;
    playXs(extendedWin, {{9, 4}, {9, 5}, {9, 7}, {9, 8}, {9, 9}}, nextFillerColumn);
    assert(!extendedWin.checkWinner('X'));
    playXs(extendedWin, {{9, 6}}, nextFillerColumn);
    assert(extendedWin.checkWinner('X'));

    testDrawBoard();

    TicTacToeGame paused;
    paused.start();
    paused.pauseGame("test");
    const bool pausedMoveAccepted = paused.makeMove('X', 0, 0);
    assert(!pausedMoveAccepted);
    assert(paused.getBoard()[0][0] == ' ');

    TicTacToeGame bounds;
    bounds.start();
    const bool negativeMoveAccepted = bounds.makeMove('X', -1, 0);
    const bool oversizedMoveAccepted = bounds.makeMove('X', 0, TicTacToeGame::BOARD_SIZE);
    const bool edgeMoveAccepted = bounds.makeMove('X', 9, 9);
    assert(!negativeMoveAccepted);
    assert(!oversizedMoveAccepted);
    assert(edgeMoveAccepted);
}
