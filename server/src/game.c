/**
 * @file game.c
 * @brief Server-authoritative 10x10 five-in-a-row board logic, win detection, and draw checks.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#include "game.h"

#include <string.h>

/* Clear the board; X always moves first. */
void game_start(Game *game) {
    memset(game->board, ' ', sizeof(game->board));
    game->turn = 'X';
    game->active = true;
    game->paused = false;
}

/* Finish the match but keep the final board. */
void game_end(Game *game) {
    game->active = false;
    game->paused = false;
}

/* Reject moves until game_resume, for example while a player is offline. */
void game_pause(Game *game) {
    if (game->active) game->paused = true;
}

/* Continue a paused match with the same board and turn. */
void game_resume(Game *game) {
    if (game->active) game->paused = false;
}

/* Place a mark if the match is running, it is the player's turn and the cell is
 * empty. The turn is not switched here, so the caller can check for a win first. */
bool game_make_move(Game *game, char player, int row, int column) {
    if (!game->active || game->paused || (player != 'X' && player != 'O') ||
        player != game->turn || row < 0 || row >= GAME_BOARD_SIZE ||
        column < 0 || column >= GAME_BOARD_SIZE || game->board[row][column] != ' ')
        return false;

    game->board[row][column] = player;
    return true;
}

/* Pass the turn to the other player. */
void game_switch_turn(Game *game) {
    game->turn = game->turn == 'X' ? 'O' : 'X';
}

/* Count marks from every cell in four directions: right, down
 * and both diagonals down. The opposite directions are covered
 * because the scan also starts at the other end of a line. */
bool game_has_won(const Game *game, char player) {
    if (player != 'X' && player != 'O') return false;
    static const int directions[4][2] = {{0, 1}, {1, 0}, {1, 1}, {1, -1}};

    for (int row = 0; row < GAME_BOARD_SIZE; ++row) {
        for (int col = 0; col < GAME_BOARD_SIZE; ++col) {
            if (game->board[row][col] != player) continue;
            for (int direction = 0; direction < 4; ++direction) {
                int count = 1;
                int next_row = row + directions[direction][0];
                int next_col = col + directions[direction][1];
                while (next_row >= 0 && next_row < GAME_BOARD_SIZE &&
                       next_col >= 0 && next_col < GAME_BOARD_SIZE &&
                       game->board[next_row][next_col] == player) {
                    if (++count >= GAME_WIN_LENGTH) return true;
                    next_row += directions[direction][0];
                    next_col += directions[direction][1];
                }
            }
        }
    }
    return false;
}

/* No empty cell is left, so without a winner the match is a draw. */
bool game_is_full(const Game *game) {
    for (int row = 0; row < GAME_BOARD_SIZE; ++row)
        for (int col = 0; col < GAME_BOARD_SIZE; ++col)
            if (game->board[row][col] == ' ') return false;
    return true;
}
