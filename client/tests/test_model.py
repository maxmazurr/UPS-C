import unittest

from client.model import GameState
from client.protocol import Frame, parse_server_frame


class StateTests(unittest.TestCase):
    def setUp(self):
        self.state = GameState()
        self.state.enter_room("Lobby1")
        self.apply("START;X")
        self.apply("TURN;X")

    def apply(self, payload):
        self.state.apply(parse_server_frame(Frame(5, payload)))

    def test_pending_move_blocks_double_click_until_server_update(self):
        self.state.set_pending_move(9, 9)
        self.assertFalse(self.state.can_move(8, 8))
        self.apply("UPDATE;9;9;X")
        self.apply("TURN;O")
        self.assertIsNone(self.state.pending_move)
        self.assertFalse(self.state.can_move(8, 8))
        self.assertFalse(self.state.can_move(9, 9))

    def test_pause_and_recovery_keep_turn(self):
        self.apply("1;OPP_SHORT_LOSS")
        self.assertFalse(self.state.can_move(0, 0))
        self.apply("1;OPP_LONG_LOSS")
        self.assertFalse(self.state.can_move(0, 0))
        self.apply("1;OPP_BACK")
        self.assertTrue(self.state.can_move(0, 0))

    def test_restore_replaces_old_board_and_retains_paused_snapshot(self):
        self.apply("UPDATE;0;0;X")
        self.apply("STATE;0;Lobby1;0;other;0;SHORT_LOSS;PAUSED")
        self.apply("RESTORE;X")
        self.apply("UPDATE;9;9;O")
        self.apply("UPDATE;8;9;X")
        self.apply("TURN;X")
        self.assertIsNone(self.state.board[0][0])
        self.assertEqual(self.state.board[9][9], "O")
        self.assertFalse(self.state.can_move(0, 0))

    def test_result_survives_general_snapshot_until_new_room(self):
        self.apply("END;WIN;X")
        result = self.state.result
        self.apply("STATE;-1;GENERAL;0;;0;NONE;WAITING")
        self.assertTrue(result)
        self.assertEqual(self.state.result, result)
        self.assertFalse(self.state.can_move(0, 0))
        self.state.enter_room("Lobby2")
        self.assertIsNone(self.state.result)

    def test_conflicting_update_rejected(self):
        self.apply("UPDATE;0;0;X")
        with self.assertRaises(ValueError):
            self.apply("UPDATE;0;0;O")


if __name__ == "__main__":
    unittest.main()
