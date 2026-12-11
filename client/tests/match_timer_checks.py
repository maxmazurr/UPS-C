"""Real Tk coverage for countdown and explicit timeout results."""
import pathlib
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client.protocol import Frame, parse_server_frame


class MatchTimerChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = TicTacToeApp(pathlib.Path(self.directory.name) / "session.json")
        self.app.connection_state = "connected"
        self.send("STATE;0;Lobby1;0;Other;0;ONLINE;ACTIVE")
        self.send("START;X")
        self.send("TURN;X")
        self.send("TIMER;TURN;X;60000")
        self.app.update()

    def send(self, payload):
        self.app._handle_frame(parse_server_frame(Frame(5, payload)))

    def tearDown(self):
        for callback in self.app.tk.call("after", "info"):
            self.app.after_cancel(callback)
        self.app._close()
        self.directory.cleanup()

    def test_countdown_expiry_and_annulment_keep_final_board(self):
        app = self.app
        self.assertIn("1:00", app.player_states[0].cget("text"))
        app.game.timer_deadline = time.monotonic() - 1
        app._update_match_clock()
        self.assertIn("0:00", app.player_states[0].cget("text"))
        self.assertFalse(app.game.can_move(0, 0))
        self.send("UPDATE;0;0;X")
        self.send("RESULT;CANCEL;INACTIVE;O")
        self.send("STATE;-1;GENERAL;0;;0;NONE;WAITING")
        app.update()
        self.assertEqual(app.result_title.cget("text"), "Game annulled")
        self.assertIn("inactive", app.result_detail.cget("text"))
        self.assertEqual(app._result_board[0][0], "X")
        self.assertFalse(app.canvas.find_withtag("winning-line"))
        app.result_back_button.invoke()
        self.assertEqual(app.page, "rooms")

    def test_recovery_countdown_and_disconnect_win(self):
        app = self.app
        self.send("1;OPP_SHORT_LOSS")
        self.send("TIMER;RECONNECT;O;59000")
        self.assertIn("0:59", app.opponent_status.cget("text"))
        self.send("1;OPP_BACK")
        self.send("TIMER;TURN;X;42000")
        self.assertIn("0:42", app.player_states[0].cget("text"))
        self.send("RESULT;WIN;X;DISCONNECTED")
        self.assertEqual(app.result_title.cget("text"), "You win!")
        self.assertIn("reconnect", app.result_detail.cget("text"))

    def test_own_recovery_does_not_extend_on_repeated_status(self):
        app = self.app
        app._handle_status({"state": "reconnecting"})
        deadline = app._recovery_deadline
        self.assertIsNotNone(deadline)
        self.assertIsNone(app.game.timer_seconds())
        app._handle_status({"state": "reconnecting"})
        self.assertEqual(app._recovery_deadline, deadline)
        app._handle_status({"state": "connected"})
        self.assertIsNone(app._recovery_deadline)


if __name__ == "__main__":
    unittest.main()
