"""Bounded persistent logs, safe failures, and credential-free event records."""
import io
import logging
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from client.event_log import configure_logging, close_logging, logger
from client.model import GameState
from client.network import NetworkClient
from client.protocol import Frame, parse_server_frame


class EventLogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "client.log"
        self.old_handlers = logger.handlers[:]
        logger.handlers.clear()

    def tearDown(self):
        close_logging()
        logger.handlers[:] = self.old_handlers
        self.directory.cleanup()

    def test_persistent_states_results_and_errors_without_credentials(self):
        self.assertEqual(configure_logging(self.path), self.path)
        game = GameState()
        for payload in ("STATE;0;Lobby1;0;peer;0;ONLINE;WAITING", "START;X", "TURN;X",
                        "UPDATE;0;0;X", "TURN;O", "1;OPP_SHORT_LOSS", "1;OPP_BACK",
                        "RESULT;CANCEL;INACTIVE;O", "STATE;-1;GENERAL;0;;0;NONE;WAITING"):
            game.apply(parse_server_frame(Frame(5, payload)))
        with self.assertRaises(ValueError):
            game.apply(parse_server_frame(Frame(5, "UPDATE;1;0;X")))
        client = NetworkClient("127.0.0.1", 5000)
        with patch("client.network.threading.Thread.start"):
            client.start("player", "PASSWORD_CANARY_123")
        client._post("status", state="reconnecting", seconds=60)
        client._post("error", message="Invalid server response: invalid magic")
        client.close()
        guest = NetworkClient("127.0.0.1", 5000)
        with patch("client.network.threading.Thread.start"):
            guest.start_guest("guest", "b" * 64)
        guest.close()
        contents = self.path.read_text(encoding="utf-8")
        for expected in ("peer", "WAITING", "start", "update", "OPP_SHORT_LOSS", "OPP_BACK",
                         "INACTIVE", "reconnecting", "invalid magic", "rejected", "player"):
            self.assertIn(expected, contents)
        self.assertNotIn("PASSWORD_CANARY_123", contents)
        self.assertNotIn("b" * 64, contents)
        self.assertNotIn("HHTTT", contents)

    def test_configuration_is_idempotent_and_rotation_is_bounded(self):
        configure_logging(self.path)
        configure_logging(self.path)
        self.assertEqual(len(logger.handlers), 1)
        handler = logger.handlers[0]
        handler.maxBytes = 160
        logger.info("once-only-marker")
        self.assertEqual(self.path.read_text(encoding="utf-8").count("once-only-marker"), 1)
        for _ in range(30):
            logger.info("bounded log entry " + "x" * 40)
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()),
                         ["client.log", "client.log.1", "client.log.2"])

    def test_unwritable_destination_uses_console_without_crashing(self):
        self.path.write_text("existing file", encoding="utf-8")
        console = io.StringIO()
        with patch("sys.stderr", console):
            self.assertIsNone(configure_logging(self.path / "impossible.log"))
            logger.info("still-alive")
        self.assertIn("log_unavailable", console.getvalue())
        self.assertIn("still-alive", console.getvalue())

    def test_write_failure_falls_back_without_raising_or_retrying(self):
        console = io.StringIO()
        with patch("sys.stderr", console):
            configure_logging(self.path)
            handler = logger.handlers[0]
            with patch.object(handler, "shouldRollover", side_effect=OSError("disk full")) as failing:
                logger.info("first")
                logger.info("second")
                self.assertEqual(failing.call_count, 1)
        self.assertIn("first", console.getvalue())
        self.assertIn("second", console.getvalue())


if __name__ == "__main__":
    unittest.main()
