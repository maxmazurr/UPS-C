"""Real TCP + real Tk regression checks for invalid server game events."""
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client import app as app_module
from client.event_log import configure_logging, close_logging
from client.protocol import encode_frame


WAITING = "STATE;0;Lobby1;0;peer;0;ONLINE;WAITING"
START = [WAITING, "START;X", "TURN;X"]


class ServerValidationChecks(unittest.TestCase):
    def test_online_entrypoint_initializes_and_flushes_journal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "client.log"
            def create_app():
                app = TicTacToeApp(Path(directory) / "session.json")
                app.withdraw()
                app.after(100, app._close)
                return app
            with patch.object(app_module, "configure_logging", lambda: configure_logging(path)), \
                    patch.object(app_module, "TicTacToeApp", side_effect=create_app):
                app_module.main()
            contents = path.read_text(encoding="utf-8")
            self.assertIn("application_started", contents)
            self.assertIn("application_stopped", contents)

    def exercise(self, payloads, *, rejected=True, expected_marks=0, fragmented=False):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(5)
        port = listener.getsockname()[1]
        stop, closed = threading.Event(), threading.Event()
        errors = []

        def serve():
            try:
                with listener.accept()[0] as peer:
                    peer.settimeout(.2)
                    request = b""
                    while len(request) < 11 or len(request) < 11 + int(request[7:11]):
                        request += peer.recv(4096)
                    packet = encode_frame(7, "1;GUEST_OK") + b"\n"
                    packet += b"".join(encode_frame(5, p) + b"\n" for p in payloads)
                    if rejected:
                        # An event queued after the violation must never reset the board.
                        packet += encode_frame(5, "STATE;1;Lobby2;0;;0;NONE;WAITING") + b"\n"
                    if fragmented:
                        for offset in range(0, len(packet), 7):
                            peer.sendall(packet[offset:offset + 7])
                            time.sleep(.001)
                    else:
                        peer.sendall(packet)
                    while not stop.is_set():
                        try:
                            if peer.recv(4096) == b"":
                                closed.set()
                                break
                        except socket.timeout:
                            pass
            except (BrokenPipeError, ConnectionResetError):
                closed.set()
            except Exception as exc:
                errors.append(str(exc))
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "client.log"
            configure_logging(log)
            app = TicTacToeApp(Path(directory) / "session.json")
            callbacks = []
            app.report_callback_exception = lambda *args: callbacks.append(str(args[1]))
            app.withdraw()
            try:
                app._show_login()
                for key, value in {"host": "127.0.0.1", "port": str(port), "name": "Validation"}.items():
                    app.form_vars[key].set(value)
                app._connect()
                worker = app.client
                until = time.monotonic() + 5
                while time.monotonic() < until:
                    app.update()
                    if rejected and app.connection_state == "manual" and closed.is_set():
                        break
                    if not rejected and app.game.turn == "X" and app.game.board[0][0] == "O":
                        break
                    time.sleep(.01)
                self.assertEqual(callbacks + errors, [])
                if rejected:
                    self.assertEqual(app.connection_state, "manual")
                    self.assertFalse(worker.connected)
                    self.assertTrue(closed.is_set(), "peer did not observe transport closure")
                    self.assertIn("Connection closed", app.notice)
                    visible = app.opponent_status if app.page == "game" else app.room_notice
                    self.assertIn("Connection closed", visible.cget("text"))
                    self.assertNotEqual(app.game.room_name, "Lobby2", "processed event after rejection")
                    self.assertIn("protocol_disconnect", log.read_text(encoding="utf-8"))
                    if app.page == "rooms":
                        self.assertEqual(app.menu_nav_button.winfo_manager(), "grid")
                        self.assertEqual(app.reconnect_button.winfo_manager(), "grid")
                        self.assertEqual(app.reconnect_button.cget("state"), "normal")
                else:
                    self.assertTrue(worker.connected, app.notice)
                    self.assertTrue(app.game.can_move(5, 5))
                    self.assertNotIn("rejected", log.read_text(encoding="utf-8"))
                marks = sum(cell is not None for row in app.game.board for cell in row)
                self.assertEqual(marks, expected_marks)
            finally:
                stop.set()
                app._close_client()
                if app._closing_client:
                    app._closing_client.close()
                    app._closing_client._thread.join(4)
                thread.join(5)
                for callback in app.tk.call("after", "info"):
                    app.after_cancel(callback)
                app._close()
                close_logging()
            self.assertFalse(thread.is_alive())

    def test_lobby_and_wrong_turn_attacks_disconnect(self):
        for payloads in (["STATE;-1;GENERAL;0;;0;NONE;WAITING", "UPDATE;0;0;X", "UPDATE;0;1;X"],
                         START + ["UPDATE;0;0;O", "UPDATE;0;1;O", "UPDATE;0;2;O"],
                         [WAITING, "UPDATE;0;0;X"],
                         START + ["1;OPP_SHORT_LOSS", "UPDATE;0;0;X"]):
            with self.subTest(payloads=payloads):
                self.exercise(payloads)

    def test_duplicates_missing_turn_and_forged_turn_disconnect(self):
        for suffix in (["UPDATE;0;0;X"], ["UPDATE;0;1;X"], ["UPDATE;0;1;O"],
                       ["TURN;X"], ["TURN;O", "UPDATE;0;0;O"]):
            with self.subTest(suffix=suffix):
                self.exercise(START + ["UPDATE;0;0;X"] + suffix, expected_marks=1)

    def test_invalid_restore_is_not_committed(self):
        self.exercise(["STATE;0;Lobby1;0;peer;0;ONLINE;ACTIVE", "RESTORE;X",
                       "UPDATE;0;0;O", "TURN;X"])

    def test_fragmented_valid_restore_keeps_connection_and_log(self):
        self.exercise(["STATE;0;Lobby1;0;peer;0;ONLINE;ACTIVE", "RESTORE;X",
                       "UPDATE;0;0;O", "UPDATE;0;1;O", "UPDATE;9;8;X", "UPDATE;9;9;X",
                       "TURN;X"], rejected=False, expected_marks=4, fragmented=True)


if __name__ == "__main__":
    unittest.main()
