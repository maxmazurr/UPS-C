"""Stateful validation of server moves, including unordered restore snapshots."""
import copy
import unittest

from client.model import GameState
from client.protocol import Frame, parse_server_frame


def apply(game, payload):
    game.apply(parse_server_frame(Frame(5, payload)))


def started():
    game = GameState()
    apply(game, "STATE;0;Lobby1;0;peer;0;ONLINE;WAITING")
    apply(game, "START;X")
    apply(game, "TURN;X")
    return game


class ServerMoveValidation(unittest.TestCase):
    def rejected(self, game, payload):
        before = copy.deepcopy(game.__dict__)
        with self.assertRaises(ValueError, msg=payload):
            apply(game, payload)
        self.assertEqual(game.__dict__, before, "rejected event mutated the game")

    def test_updates_require_a_running_game_and_announced_turn(self):
        for phase in ("GENERAL", "WAITING", "PAUSED", "FINISHED", "NO_TURN"):
            with self.subTest(phase=phase):
                game = GameState() if phase == "GENERAL" else started()
                if phase == "WAITING":
                    game.enter_room("Lobby1")
                elif phase == "PAUSED":
                    apply(game, "1;OPP_SHORT_LOSS")
                elif phase == "FINISHED":
                    apply(game, "RESULT;CANCEL;INACTIVE;X")
                elif phase == "NO_TURN":
                    game.turn = None
                self.rejected(game, "UPDATE;0;0;X")

    def test_wrong_symbol_duplicate_and_missing_turn_are_rejected(self):
        game = started()
        self.rejected(game, "UPDATE;0;0;O")
        apply(game, "UPDATE;0;0;X")
        self.assertIsNone(game.turn)
        self.rejected(game, "UPDATE;0;1;X")
        self.rejected(game, "UPDATE;0;1;O")
        self.rejected(game, "TURN;X")
        apply(game, "TURN;O")
        self.rejected(game, "UPDATE;0;0;X")
        self.rejected(game, "UPDATE;0;0;O")
        apply(game, "UPDATE;1;0;O")
        apply(game, "TURN;X")
        self.assertTrue(game.can_move(0, 1))

    def test_cannot_restart_or_restore_live_game_without_snapshot(self):
        for payload in ("START;X", "RESTORE;X"):
            self.rejected(GameState(), payload)
            self.rejected(started(), payload)
        self.rejected(GameState(), "TURN;X")

    def test_restore_is_unordered_and_unplayable_until_validated(self):
        game = started()
        apply(game, "STATE;0;Lobby1;0;peer;0;ONLINE;ACTIVE")
        apply(game, "RESTORE;X")
        # The server sends cells by coordinates, not chronological move order.
        for payload in ("UPDATE;0;0;O", "UPDATE;0;1;O", "UPDATE;9;8;X", "UPDATE;9;9;X"):
            apply(game, payload)
            self.assertFalse(game.can_move(5, 5))
        apply(game, "TURN;X")
        self.assertEqual(game.board[0][:2], ["O", "O"])
        self.assertTrue(game.can_move(5, 5))
        self.rejected(game, "UPDATE;5;5;O")

    def test_invalid_restore_count_turn_and_duplicate_are_rejected(self):
        for updates, turn in ((["UPDATE;0;0;O"], "X"),
                              (["UPDATE;0;0;X", "UPDATE;0;1;X"], "O"),
                              (["UPDATE;0;0;X"], "X")):
            with self.subTest(updates=updates, turn=turn):
                game = GameState()
                apply(game, "STATE;0;Lobby1;0;peer;0;SHORT_LOSS;PAUSED")
                apply(game, "RESTORE;O")
                for update in updates:
                    apply(game, update)
                self.rejected(game, "TURN;" + turn)
                self.assertTrue(all(cell is None for row in game.board for cell in row))
        self.rejected(game, updates[-1])

    def test_no_turn_or_move_after_five_in_a_row(self):
        game = started()
        for column in range(5):
            apply(game, f"UPDATE;0;{column};X")
            if column < 4:
                apply(game, "TURN;O")
                apply(game, f"UPDATE;1;{column};O")
                apply(game, "TURN;X")
        self.rejected(game, "TURN;O")
        self.rejected(game, "UPDATE;2;0;O")
        apply(game, "END;WIN;X")
        apply(game, "STATE;-1;GENERAL;0;;0;NONE;WAITING")
        self.rejected(game, "UPDATE;2;0;X")
        apply(game, "STATE;1;Lobby2;0;peer;0;ONLINE;WAITING")
        apply(game, "START;O")
        apply(game, "TURN;X")

    def test_terminal_restore_boards_are_rejected(self):
        boards = []
        for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
            board = [[None] * 10 for _ in range(10)]
            for i in range(5):
                board[1 + i * dr][5 + i * dc] = "X"
            for i in range(4):
                board[9][i] = "O"
            boards.append(board)
        boards.append([["X" if (row + column // 2) % 2 == 0 else "O"
                        for column in range(10)] for row in range(10)])
        for board in boards:
            game = GameState()
            apply(game, "STATE;0;Lobby1;0;peer;0;ONLINE;ACTIVE")
            apply(game, "RESTORE;X")
            for row, cells in enumerate(board):
                for column, symbol in enumerate(cells):
                    if symbol:
                        apply(game, f"UPDATE;{row};{column};{symbol}")
            self.rejected(game, "TURN;X")
            self.rejected(game, "TURN;O")

    def test_offline_timeout_result_may_precede_general_on_cold_login(self):
        for result in ("RESULT;CANCEL;INACTIVE;X", "RESULT;WIN;O;DISCONNECTED",
                       "RESULT;CANCEL;DISCONNECTED"):
            game = GameState()
            apply(game, result)
            self.assertEqual(game.phase, "FINISHED")
            apply(game, "STATE;-1;GENERAL;0;;0;NONE;WAITING")
            self.assertIsNotNone(game.result)

    def test_timer_and_draw_must_match_game_state(self):
        waiting = GameState()
        waiting.enter_room("Lobby1")
        self.rejected(waiting, "TIMER;TURN;X;60000")
        self.rejected(waiting, "END;DRAW")
        self.rejected(waiting, "END;WIN;X")

        game = started()
        # Wrong player's TURN timer and RECONNECT timer while active are rejected.
        self.rejected(game, "TIMER;TURN;O;0")
        self.rejected(game, "TIMER;RECONNECT;O;60000")
        # Draw on an empty or partial board is rejected.
        self.rejected(game, "END;DRAW")
        apply(game, "UPDATE;0;0;X")
        apply(game, "TURN;O")
        self.rejected(game, "END;DRAW")
        # While paused, TURN timer and own RECONNECT timer are rejected.
        apply(game, "1;OPP_SHORT_LOSS")
        self.rejected(game, "TIMER;TURN;O;50000")
        self.rejected(game, "TIMER;RECONNECT;X;60000")
        apply(game, "TIMER;RECONNECT;O;60000")

        # A full 10x10 board without five in a row accepts END;DRAW.
        draw_game = started()
        pattern = [["X" if (r + c // 2) % 2 == 0 else "O" for c in range(10)] for r in range(10)]
        draw_game.board = pattern
        draw_game.turn = None
        apply(draw_game, "END;DRAW")
        self.assertEqual(draw_game.phase, "FINISHED")
        self.assertEqual(draw_game.result, "Ничья")

        # A full board that already contains five in a row rejects END;DRAW.
        won_full = started()
        won_full.board = [row[:] for row in pattern]
        for c in range(5):
            won_full.board[0][c] = "X"
        won_full.turn = None
        self.rejected(won_full, "END;DRAW")

    def test_interrupted_restore_reset_allows_retained_end_on_reconnect(self):
        game = GameState()
        apply(game, "STATE;0;Lobby1;0;peer;0;ONLINE;ACTIVE")
        apply(game, "RESTORE;X")
        apply(game, "UPDATE;0;0;X")
        # Connection drops before TURN arrives; reconnecting resets pending restore state.
        game.reset_pending_restore()
        apply(game, "END;WIN;O")
        self.assertEqual(game.phase, "FINISHED")
        apply(game, "STATE;-1;GENERAL;0;;0;NONE;WAITING")
        self.assertEqual(game.room_name, "GENERAL")


if __name__ == "__main__":
    unittest.main()
