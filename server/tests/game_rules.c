#include "game.h"

#include <assert.h>
#include <limits.h>
#include <stddef.h>

static void place_move(Game *game, char player, int row, int column) {
    const bool accepted = game_make_move(game, player, row, column);
    assert(accepted);
    game_switch_turn(game);
}

static void play_xs(Game *game, const int positions[][2], size_t count,
                    int *filler_column) {
    for (size_t i = 0; i < count; ++i) {
        if (game->turn == 'O') {
            assert(*filler_column < GAME_BOARD_SIZE);
            place_move(game, 'O', 0, *filler_column);
            *filler_column += 2;
        }
        place_move(game, 'X', positions[i][0], positions[i][1]);
    }
}

static bool wins_at(const int positions[][2], size_t count) {
    Game game;
    game_start(&game);
    int filler_column = 0;
    play_xs(&game, positions, count, &filler_column);
    return game_has_won(&game, 'X');
}

static void test_wins(void) {
    const int horizontal[][2] = {{9, 5}, {9, 6}, {9, 7}, {9, 8}, {9, 9}};
    const int vertical[][2] = {{5, 9}, {6, 9}, {7, 9}, {8, 9}, {9, 9}};
    const int diagonal[][2] = {{5, 5}, {6, 6}, {7, 7}, {8, 8}, {9, 9}};
    const int reverse[][2] = {{0, 9}, {1, 8}, {2, 7}, {3, 6}, {4, 5}};
    const int separated[][2] = {{9, 4}, {9, 5}, {9, 7}, {9, 8}, {9, 9}};
    const int bridge[][2] = {{9, 6}};
    assert(wins_at(horizontal, 5));
    assert(wins_at(vertical, 5));
    assert(wins_at(diagonal, 5));
    assert(wins_at(reverse, 5));
    assert(!wins_at(horizontal, 4));
    assert(!wins_at(separated, 4));

    Game game;
    game_start(&game);
    int filler_column = 0;
    play_xs(&game, separated, 5, &filler_column);
    assert(!game_has_won(&game, 'X'));
    play_xs(&game, bridge, 1, &filler_column);
    assert(game_has_won(&game, 'X')); // six connected pieces also win

    game_start(&game);
    for (int col = 0; col < GAME_WIN_LENGTH; ++col) {
        place_move(&game, 'X', 0, col * 2);
        place_move(&game, 'O', 9, col + 5);
    }
    assert(game_has_won(&game, 'O'));
    assert(!game_has_won(&game, 'X'));
}

static void test_draw(void) {
    Game game;
    game_start(&game);
    for (int move = 0; move < GAME_BOARD_SIZE * GAME_BOARD_SIZE; ++move) {
        const char player = game.turn;
        bool placed = false;
        for (int row = 0; row < GAME_BOARD_SIZE && !placed; ++row) {
            for (int col = 0; col < GAME_BOARD_SIZE; ++col) {
                const char pattern = (row + 2 * col) % 4 < 2 ? 'X' : 'O';
                if (pattern != player || game.board[row][col] != ' ') continue;
                place_move(&game, player, row, col);
                placed = true;
                break;
            }
        }
        assert(placed);
    }
    assert(game_is_full(&game));
    assert(!game_has_won(&game, 'X'));
    assert(!game_has_won(&game, 'O'));
    assert(!game_has_won(&game, ' '));
}

static void test_validation_and_lifecycle(void) {
    Game game = {0};
    assert(!game_make_move(&game, 'X', 0, 0));
    game_start(&game);
    assert(game.active && !game.paused && game.turn == 'X');
    assert(!game_is_full(&game));
    assert(!game_make_move(&game, 'X', -1, 0));
    assert(!game_make_move(&game, 'X', 0, GAME_BOARD_SIZE));
    assert(!game_make_move(&game, 'X', INT_MIN, INT_MAX));
    assert(!game_make_move(&game, 'O', 0, 0));
    assert(!game_make_move(&game, '?', 0, 0));
    assert(game_make_move(&game, 'X', 9, 9));
    assert(game.turn == 'X');
    game_switch_turn(&game);
    assert(!game_make_move(&game, 'O', 9, 9));
    assert(game.board[9][9] == 'X');
    game_pause(&game);
    assert(game.paused && !game_make_move(&game, 'O', 0, 0));
    assert(game.board[0][0] == ' ' && game.turn == 'O');
    game_resume(&game);
    assert(!game.paused && game_make_move(&game, 'O', 0, 0));
    game_pause(&game);
    game_end(&game);
    assert(!game.active && !game.paused);
    game_pause(&game);
    game_resume(&game);
    assert(!game.active && !game.paused);
    assert(!game_make_move(&game, 'O', 0, 1));
    game_start(&game);
    assert(game.active && !game.paused && game.turn == 'X');
    for (int row = 0; row < GAME_BOARD_SIZE; ++row)
        for (int col = 0; col < GAME_BOARD_SIZE; ++col)
            assert(game.board[row][col] == ' ');
}

int main(void) {
    _Static_assert(GAME_BOARD_SIZE == 10, "board size changed");
    _Static_assert(GAME_WIN_LENGTH == 5, "win length changed");
    test_wins();
    test_draw();
    test_validation_and_lifecycle();
    return 0;
}
