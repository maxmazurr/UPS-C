#include "game.h"

#include <string.h>

void game_start(Game *game) {
    memset(game->board, ' ', sizeof(game->board));
    game->turn = 'X';
    game->active = true;
    game->paused = false;
}

void game_end(Game *game) {
    game->active = false;
    game->paused = false;
}

void game_pause(Game *game) {
    if (game->active) game->paused = true;
}

void game_resume(Game *game) {
    if (game->active) game->paused = false;
}

bool game_make_move(Game *game, char player, int row, int column) {
    if (!game->active || game->paused || (player != 'X' && player != 'O') ||
        player != game->turn || row < 0 || row >= GAME_BOARD_SIZE ||
        column < 0 || column >= GAME_BOARD_SIZE || game->board[row][column] != ' ')
        return false;

    game->board[row][column] = player;
    return true;
}

void game_switch_turn(Game *game) {
    game->turn = game->turn == 'X' ? 'O' : 'X';
}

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

bool game_is_full(const Game *game) {
    for (int row = 0; row < GAME_BOARD_SIZE; ++row)
        for (int col = 0; col < GAME_BOARD_SIZE; ++col)
            if (game->board[row][col] == ' ') return false;
    return true;
}
