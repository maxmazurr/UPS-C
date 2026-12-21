/**
 * @file game.h
 * @brief Pure 10x10 five-in-a-row Tic-Tac-Toe game state and rules interface.
 * @author Maksym Mazur
 * @project KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
 */
#ifndef SERVER_GAME_H
#define SERVER_GAME_H

#include <stdbool.h>

enum { GAME_BOARD_SIZE = 10, GAME_WIN_LENGTH = 5 };

typedef struct Game {
    char board[GAME_BOARD_SIZE][GAME_BOARD_SIZE];
    char turn;
    bool active;
    bool paused;
} Game;

#ifdef __cplusplus
extern "C" {
#endif

/* Caller owns the game. Start initializes every field; no allocation or I/O. */
void game_start(Game *game);
void game_end(Game *game);
void game_pause(Game *game);
void game_resume(Game *game);

/* Rejecting a move leaves state unchanged. The caller advances the turn. */
bool game_make_move(Game *game, char player, int row, int column);
void game_switch_turn(Game *game);
bool game_has_won(const Game *game, char player);
bool game_is_full(const Game *game);

#ifdef __cplusplus
}
#endif

#endif
