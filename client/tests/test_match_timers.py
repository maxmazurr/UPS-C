"""Wire deadlines and cancellation behavior, independent of GUI scheduling."""
import unittest
from unittest.mock import patch

from client.model import GameState
from client.protocol import Frame, ProtocolError, parse_server_frame


def event(payload):
    return parse_server_frame(Frame(5, payload))


class MatchTimers(unittest.TestCase):
    def test_timer_validation_and_cancellation(self):
        timer = event("TIMER;TURN;X;60000")
        self.assertEqual(timer.kind, "timer")
        for payload in ("TIMER;TURN;X;60001", "TIMER;TURN;X;-1", "TIMER;TURN;X;1.5",
                        "TIMER;TURN;Y;12", "TIMER;OTHER;X;12", "TIMER;TURN;X;",
                        "TIMER;TURN;X;12;extra", "RESULT;CANCEL;INACTIVE;Y",
                        "END;WIN;O;OTHER", "RESULT;CANCEL;OTHER"):
            with self.subTest(payload=payload), self.assertRaises(ProtocolError):
                event(payload)
        for payload in ("RESULT;CANCEL;INACTIVE;X", "RESULT;CANCEL;DISCONNECTED",
                        "RESULT;WIN;O;DISCONNECTED", "END;WIN;X", "END;DRAW"):
            self.assertEqual(event(payload).kind, "end")

    def test_server_timer_blocks_late_moves_but_does_not_invent_result(self):
        game = GameState()
        game.enter_room("Lobby1")
        with patch("client.model.time.monotonic", return_value=100):
            game.apply(event("START;X"))
            game.apply(event("TURN;X"))
            game.apply(event("TIMER;TURN;X;60000"))
        with patch("client.model.time.monotonic", return_value=159.1):
            self.assertEqual(game.timer_seconds(), 1)
            self.assertTrue(game.can_move(0, 0))
        with patch("client.model.time.monotonic", return_value=160):
            self.assertEqual(game.timer_seconds(), 0)
            self.assertFalse(game.can_move(0, 0))
            self.assertIsNone(game.result)
        game.apply(event("RESULT;CANCEL;INACTIVE;X"))
        self.assertEqual(game.phase, "FINISHED")
        self.assertEqual(game.result, "Game annulled")
        self.assertIsNone(game.timer_seconds())

    def test_pause_resume_and_general_clear_countdown(self):
        game = GameState()
        game.enter_room("Lobby1")
        with patch("client.model.time.monotonic", return_value=100):
            game.apply(event("START;X"))
            game.apply(event("TURN;X"))
            game.apply(event("TIMER;TURN;X;50000"))
            game.apply(event("1;OPP_SHORT_LOSS"))
            game.apply(event("TIMER;RECONNECT;O;60000"))
        with patch("client.model.time.monotonic", return_value=130):
            self.assertEqual(game.timer_seconds(), 30)
            self.assertFalse(game.can_move(0, 0))
            game.apply(event("1;OPP_BACK"))
            game.apply(event("TIMER;TURN;X;50000"))
        with patch("client.model.time.monotonic", return_value=140):
            self.assertEqual(game.timer_seconds(), 40)
            self.assertTrue(game.can_move(0, 0))
        game.apply(event("STATE;-1;GENERAL;0;;0;NONE;WAITING"))
        self.assertIsNone(game.timer_seconds())


if __name__ == "__main__":
    unittest.main()
