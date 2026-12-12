"""GUI lifetime, layout and cancellation checks; requires a desktop session."""
import gc
import pathlib
import sys
import threading
import time
import unittest
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import customtkinter as ctk
from client.app import TicTacToeApp
from client.network import NetworkEvent
from client.protocol import Room, ServerEvent


class ConnectedClient:
    connected = True
    fatal_error = None
    running = False

    def drain_events(self):
        return []

    def request_rooms(self):
        return True

    def close(self):
        self.connected = False


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = TicTacToeApp(pathlib.Path(self.directory.name) / 'session.json')
        self.app._show_login()
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))
        self.app.update()

    def tearDown(self):
        # Tk/CustomTkinter timers otherwise outlive the test's root interpreter.
        for callback in self.app.tk.call("after", "info"):
            self.app.after_cancel(callback)
        self.app._close()
        self.directory.cleanup()
        self.assertEqual(self.errors, [])

    def room_state(self, ready=False):
        return ServerEvent("state", 5, {
            "room_id": 0, "room_name": "Lobby1", "self_ready": False,
            "opponent_login": "peer", "opponent_ready": ready,
            "opponent_status": "ONLINE", "phase": "WAITING",
        })

    def test_switching_pages_does_not_accumulate_tcl_callbacks(self):
        app = self.app
        app.rooms = tuple(Room(i, f"Lobby{i+1}", (), 0, 2, False) for i in range(32))
        app.current_room = "Lobby1"
        app._show_game()
        app._show_rooms()
        app.update()
        # Tk exposes cached paper PhotoImages as commands too. Count callbacks,
        # excluding images created while the debounced layout settles.
        def command_count():
            return sum(not name.startswith("pyimage") for name in app.tk.call("info", "commands"))
        before = command_count()
        for _ in range(8):
            app._show_game()
            app._show_rooms()
            app.update_idletasks()
        gc.collect()
        self.assertLessEqual(command_count() - before, 2)

    def test_room_updates_and_pong_keep_existing_widgets(self):
        app = self.app
        rooms = tuple(Room(i, f"Lobby{i+1}", (), 0, 2, False) for i in range(32))
        app.rooms = rooms
        app._show_rooms()
        app.update()
        rows = tuple(app.room_list.winfo_children())
        for _ in range(4):
            app._handle_frame(ServerEvent("room_list", 2, {"rooms": rooms}))
            app._handle_frame(ServerEvent("ack", 6, {"success": True, "message": "PONG"}))
        self.assertEqual(tuple(app.room_list.winfo_children()), rows)
        changed = (Room(0, "Lobby1", ("peer",), 1, 2, False),) + rooms[1:]
        app._handle_frame(ServerEvent("room_list", 2, {"rooms": changed}))
        self.assertEqual(tuple(app.room_list.winfo_children()), rows)
        row = next(w for w in rows if isinstance(w, ctk.CTkFrame))
        self.assertTrue(any("peer" in w.cget("text") for w in row.winfo_children()
                            if isinstance(w, ctk.CTkLabel)))

    def test_state_and_pong_keep_canvas_and_unchanged_board(self):
        app = self.app
        app._handle_frame(self.room_state())
        app.update()
        canvas = app.canvas
        items = canvas.find_all()
        app._handle_frame(self.room_state(True))
        app._handle_frame(ServerEvent("ack", 6, {"success": True, "message": "PONG"}))
        app.update()
        self.assertIs(app.canvas, canvas)
        self.assertEqual(app.canvas.find_all(), items)

    def test_opponent_readiness_is_visible(self):
        app = self.app
        app._handle_frame(self.room_state())
        before = app.player_states[1].cget("text")
        app._handle_frame(self.room_state(True))
        self.assertNotEqual(app.player_states[1].cget("text"), before)
        self.assertEqual(app.player_states[1].cget("text"), "Ready")

    def test_refresh_burst_is_limited_and_can_retry_later(self):
        app = self.app
        app.client = ConnectedClient()
        app._show_rooms()
        with patch("time.monotonic", return_value=100) as clock, \
                patch.object(app.client, "request_rooms", return_value=True) as request:
            for _ in range(20):
                app._request_rooms()
            self.assertEqual(request.call_count, 1)
            clock.return_value = 101
            app._request_rooms()
            self.assertEqual(request.call_count, 2)

    def test_failed_join_is_visible_and_allows_retry(self):
        app = self.app
        app.client = ConnectedClient()
        app.rooms = (Room(0, "Lobby1", (), 0, 2, False),)
        app._show_rooms()
        with patch.object(app.client, "join_room", return_value=False, create=True):
            app._join("Lobby1")
        self.assertIn("Could not", app.room_notice.cget("text"))
        self.assertIsNone(app.pending_action)
        self.assertIsNone(app.pending_join)
        self.assertEqual(app._room_rows["Lobby1"][2].cget("state"), "normal")

    def test_poll_skips_pong_but_renders_changed_batches_once(self):
        app = self.app
        app.client = ConnectedClient()
        app._handle_frame(self.room_state())
        app.update()
        if app._network_timer is not None:
            app.after_cancel(app._network_timer)
            app._network_timer = None
        pong = NetworkEvent("frame", {"event": ServerEvent("ack", 6,
                            {"success": True, "message": "PONG"})})
        ready = NetworkEvent("frame", {"event": self.room_state(True)})
        with patch.object(app.client, "drain_events", return_value=[pong]) as drain, \
                patch.object(app, "_update_game", wraps=app._update_game) as render:
            app._poll_network()
            self.assertEqual(render.call_count, 0)
            if app._network_timer is not None:
                app.after_cancel(app._network_timer)
                app._network_timer = None
            drain.return_value = [pong, ready, pong]
            app._poll_network()
            self.assertEqual(render.call_count, 1)
            self.assertTrue(app.game.opponent_ready)
            if app._network_timer is not None:
                app.after_cancel(app._network_timer)
                app._network_timer = None
            drain.return_value = [NetworkEvent("error", {"message": "test network error"})]
            app._poll_network()
            self.assertEqual(app.game_notice.cget("text"), "test network error")

    def test_offline_app_does_not_schedule_idle_network_poll(self):
        self.assertIsNone(self.app.client)
        self.assertIsNone(self.app._network_timer, "Offline screens must not wake every 60 ms")

    def test_short_and_long_loss_have_different_visible_states(self):
        app = self.app
        app._handle_frame(self.room_state())
        app._handle_frame(ServerEvent("start", 5, {"symbol": "X"}))
        app._handle_frame(ServerEvent("turn", 5, {"symbol": "X"}))
        app._handle_frame(ServerEvent("ack", 5, {"success": True, "message": "OPP_SHORT_LOSS"}))
        short = app.game_status.cget("text") + app.opponent_status.cget("text")
        app._handle_frame(ServerEvent("ack", 5, {"success": True, "message": "OPP_LONG_LOSS"}))
        self.assertNotEqual(app.game_status.cget("text") + app.opponent_status.cget("text"), short)

    def test_connection_failure_is_visible_on_login_form(self):
        self.app._handle_status({"state": "manual", "message": "test connection refused"})
        self.assertIn("test connection refused", self.app.form_notice.cget("text"))

    def test_minimum_window_keeps_login_card_inside_body(self):
        app = self.app
        app.geometry("900x690")
        app.update()
        card = app.body.winfo_children()[0]
        self.assertGreaterEqual(card.winfo_rooty(), app.body.winfo_rooty())
        self.assertLessEqual(card.winfo_rooty() + card.winfo_height(),
                             app.body.winfo_rooty() + app.body.winfo_height())

    def test_long_player_name_does_not_hide_join(self):
        app = self.app
        app.client = ConnectedClient()
        app.geometry("900x690")
        app.rooms = (Room(0, "Lobby1", ("W" * 64,), 1, 2, False),)
        app._show_rooms()
        app.update()
        row = next(w for w in app.room_list.winfo_children() if isinstance(w, ctk.CTkFrame))
        button = next(w for w in row.winfo_children() if isinstance(w, ctk.CTkButton))
        self.assertTrue(button.winfo_ismapped())
        self.assertEqual(button.cget("state"), "normal")
        self.assertLessEqual(button.winfo_rootx() + button.winfo_width(),
                             row.winfo_rootx() + row.winfo_width())

    def test_timeout_notice_clears_after_reconnection_without_rebuilding_rooms(self):
        app = self.app
        app.client = ConnectedClient()
        app.rooms = (Room(0, "Lobby1", (), 0, 2, False),)
        app._show_rooms()
        app.update()
        row = app._room_rows["Lobby1"][0]
        app.client.connected = False
        app._handle_status({"state": "manual", "message": "timed out"})
        app.update()
        self.assertIn("server stopped responding", app.room_notice.cget("text"))
        self.assertTrue(app.room_notice.winfo_ismapped())
        self.assertEqual(app._room_rows["Lobby1"][2].cget("state"), "disabled")
        app.client.connected = True
        app._handle_status({"state": "connected"})
        app.update()
        self.assertEqual(app.room_notice.cget("text"), "")
        self.assertFalse(app.room_notice.winfo_ismapped())
        self.assertIs(app._room_rows["Lobby1"][0], row)
        self.assertEqual(app._room_rows["Lobby1"][2].cget("state"), "normal")

    def test_status_note_keeps_header_actions_visible_with_long_name(self):
        app = self.app
        app.geometry("900x690")
        app.client = ConnectedClient()
        app.settings["name"] = "W" * 32
        app._handle_status({"state": "connected"})
        note = app.connection_indicator
        menu = app.menu_nav_button
        for show in (app._show_menu, app._show_login, app._show_rooms, app._show_game):
            show()
            app.update()
            scale = app._get_widget_scaling()
            self.assertEqual(int(note.grid_info()["row"]), 0)
            self.assertLessEqual(note.winfo_rootx() - app.header.winfo_rootx(), 32 * scale)
            gap = menu.winfo_rootx() - note.winfo_rootx() - note.winfo_width()
            self.assertGreaterEqual(gap, 0)
            self.assertLessEqual(gap, 16 * scale)
            self.assertAlmostEqual(note.winfo_rooty() + note.winfo_height() / 2,
                                   menu.winfo_rooty() + menu.winfo_height() / 2, delta=2)
            for widget in (note, menu, app.rooms_nav_button, app.disconnect_button, app.change_button):
                self.assertTrue(widget.winfo_ismapped())
                self.assertGreaterEqual(widget.winfo_rootx(), app.winfo_rootx())
                self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                     app.winfo_rootx() + app.winfo_width())

    def test_replacing_a_stalled_connection_keeps_one_worker(self):
        app = self.app
        entered = threading.Event()
        release = threading.Event()
        workers = []

        def stalled_connect(*args, **kwargs):
            workers.append(threading.current_thread())
            entered.set()
            release.wait(10)
            raise OSError("test resolver returned")

        app.settings.update(host="audit.invalid", name="tester")
        app._show_login()
        with patch("client.network.socket.create_connection", stalled_connect):
            try:
                app._connect()
                self.assertTrue(entered.wait(2))
                for _ in range(5):
                    app._disconnect()
                    app._connect()
                self.assertEqual(sum(w.is_alive() for w in workers), 1)
                release.set()
                deadline = time.monotonic() + 2
                while len(workers) < 2 and time.monotonic() < deadline:
                    app.update()
                    time.sleep(.01)
                self.assertEqual(len(workers), 2, "queued connection did not start after cancellation")
            finally:
                app._disconnect()
                release.set()
                for worker in set(workers):
                    worker.join(2)
                    self.assertFalse(worker.is_alive())

    def test_protocol_disconnect_in_rooms_keeps_menu_and_reconnect_controls(self):
        app = self.app
        app.geometry("900x690")
        app.client = ConnectedClient()
        app.rooms = (Room(0, "Lobby1", (), 0, 2, False),)
        app._handle_status({"state": "connected"})
        app._show_rooms()
        app.update()
        app._handle_frame(ServerEvent("update", 5, {"row": 0, "column": 0, "symbol": "X"}))
        app.update()
        self.assertIsNone(app.client)
        self.assertEqual(app.connection_state, "manual")
        self.assertEqual(app.page, "rooms")
        self.assertTrue(app.menu_nav_button.winfo_ismapped())
        self.assertTrue(app.reconnect_button.winfo_ismapped())
        self.assertEqual(app.reconnect_button.cget("state"), "normal")
        for widget in (app.connection_indicator, app.menu_nav_button, app.reconnect_button):
            self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                 app.winfo_rootx() + app.winfo_width())
        app.menu_nav_button.invoke()
        app.update()
        self.assertEqual(app.page, "menu")
        self.assertTrue(app.reconnect_button.winfo_ismapped())

    def test_simultaneous_leave_clears_room_and_returns_to_rooms(self):
        app = self.app
        app.client = ConnectedClient()
        app.client.leave_room = lambda name: True
        app.rooms = (Room(0, "Lobby1", (), 0, 2, False),)
        app._handle_status({"state": "connected"})
        app._handle_frame(self.room_state(True))
        app._handle_frame(ServerEvent("start", 5, {"symbol": "O"}))
        app._handle_frame(ServerEvent("turn", 5, {"symbol": "X"}))
        app.update()
        app._leave()
        self.assertEqual(app.pending_action, "leave")
        # Opponent's LEAVE wins the race: server sends forfeit END, GENERAL STATE, then USER_NOT_IN_LOBBY.
        app._handle_frame(ServerEvent("ack", 5, {"success": True, "message": "OPP_DISCONNECTED"}))
        app._handle_frame(ServerEvent("end", 5, {"result": "WIN", "symbol": "O"}))
        app._handle_frame(ServerEvent("state", 5, {
            "room_id": -1, "room_name": "GENERAL", "self_ready": False,
            "opponent_login": "", "opponent_ready": False,
            "opponent_status": "NONE", "phase": "WAITING",
        }))
        app._handle_frame(ServerEvent("ack", 4, {"success": False, "message": "USER_NOT_IN_LOBBY"}))
        app.update()
        self.assertIsNone(app.current_room)
        self.assertEqual(app.game.room_id, -1)
        self.assertIsNone(app.pending_action)
        self.assertEqual(app.rooms_nav_button.cget("text"), "Rooms")
        self.assertNotEqual(app.notice, "USER_NOT_IN_LOBBY")
        app._finish_result_view()
        app.update()
        self.assertEqual(app.page, "rooms")
        self.assertEqual(app._room_rows["Lobby1"][2].cget("state"), "normal")


if __name__ == "__main__":
    unittest.main()
