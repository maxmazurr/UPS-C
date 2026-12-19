"""Real Tk checks for the completed-round card and server-authoritative return."""
import pathlib
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client.preview import PaperPreview
from client.protocol import ServerEvent


GENERAL = ServerEvent("state", 5, {
    "room_id": -1, "room_name": "GENERAL", "self_ready": False,
    "opponent_login": "", "opponent_ready": False,
    "opponent_status": "NONE", "phase": "WAITING",
})


class ResultViewChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = TicTacToeApp(pathlib.Path(self.directory.name) / "session.json")
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))
        self.app.game.room_id = 0
        self.app.game.room_name = "Lobby1"
        self.app.current_room = "Lobby1"
        self.app.game.symbol = self.app.game.turn = "X"
        self.app.game.phase = "ACTIVE"
        self.app._show_game()
        self.app.update()

    def tearDown(self):
        for callback in self.app.tk.call("after", "info"):
            self.app.after_cancel(callback)
        self.app._close()
        self.directory.cleanup()
        self.assertEqual(self.errors, [])

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.update()
            time.sleep(.01)

    def finish(self, result="WIN", symbol="X", general=True):
        app = self.app
        if result == "DRAW":
            app.game.board = [
                ["X" if (r + c // 2) % 2 == 0 else "O" for c in range(10)]
                for r in range(10)
            ]
        else:
            for column in range(5):
                app.game.board[2][column] = symbol
        app._draw_board()
        app._handle_frame(ServerEvent("end", 7, {"result": result, "symbol": symbol}))
        if general:
            app._handle_frame(GENERAL)
        app.update()

    def test_win_card_keeps_final_board_and_returns_after_countdown(self):
        app = self.app
        self.finish()
        self.assertEqual(app.result_title.cget("text"), "You win!")
        self.assertTrue(app.result_card.winfo_ismapped())
        self.assertFalse(app.ready_button.winfo_ismapped())
        self.assertIs(app.focus_get(), app.result_back_button._canvas)
        for size in ("900x690", "1920x1080"):
            app.geometry(size)
            self.pump(.2)
            self.assertGreaterEqual(app.game_sidebar.winfo_x(), 0)
            self.assertLessEqual(app.game_sidebar.winfo_rootx() + app.game_sidebar.winfo_width(),
                                 app.winfo_rootx() + app.winfo_width())
            self.assertLessEqual(app.result_back_button.winfo_rooty() + app.result_back_button.winfo_height(),
                                 app.winfo_rooty() + app.winfo_height())
        self.assertTrue(app.canvas.find_withtag("winning-line"))
        self.assertTrue(all(value is None for row in app.game.board for value in row))
        self.pump(1.1)
        self.assertEqual(app.page, "game")
        self.assertIn("4", app.result_countdown.cget("text"))
        self.pump(4.2)
        self.assertEqual(app.page, "rooms")
        self.assertIsNone(app._result_board)
        self.assertIsNone(app._result_timer)

    def test_draw_and_loss_are_clear_and_manual_return_cancels_timer(self):
        app = self.app
        self.finish("DRAW")
        self.assertEqual(app.result_title.cget("text"), "Draw")
        self.assertFalse(app.canvas.find_withtag("winning-line"))
        timer = app._result_timer
        app.result_back_button.invoke()
        app.update()
        self.assertEqual(app.page, "rooms")
        self.assertNotIn(timer, app.tk.call("after", "info"))
        app.game.enter_room("Lobby2")
        app.game.room_id = 1
        app.game.symbol = "X"
        app.game.phase = "ACTIVE"
        app._show_game()
        self.finish(symbol="O")
        self.assertEqual(app.result_title.cget("text"), "O wins!")

    def test_navigation_duplicate_end_and_late_server_state_do_not_steal_focus(self):
        app = self.app
        self.finish(general=False)
        timer = app._result_timer
        app._handle_frame(ServerEvent("end", 7, {"result": "WIN", "symbol": "X"}))
        self.assertEqual(app._result_timer, timer)
        app.result_back_button.invoke()
        app.update()
        self.assertEqual(app.page, "game", "Return must wait for server membership reset")
        self.assertIsNotNone(app._result_board)
        app._handle_frame(GENERAL)
        app.update()
        self.assertEqual(app.page, "rooms")
        self.assertIsNone(app._result_timer)
        app._show_menu()
        self.pump(.1)
        self.assertEqual(app.page, "menu")
        app.game.room_id = 0
        app.game.room_name = "Lobby1"
        app.game.symbol = "X"
        app.game.phase = "ACTIVE"
        app._show_game()
        self.finish(general=False)
        timer = app._result_timer
        app._show_menu()
        app._handle_frame(GENERAL)
        self.pump(.1)
        self.assertEqual(app.page, "menu", "A late reset must respect manual navigation")
        self.assertNotIn(timer, app.tk.call("after", "info"))

    def test_preview_uses_the_same_result_card_and_returns_to_sample_rooms(self):
        app = PaperPreview(start_page="game")
        try:
            app.update()
            app.new_sheet()
            for column in range(4):
                app.game.board[0][column] = "X"
            app._update_game()
            app.update()
            left, top, cell = app.canvas.geometry()
            event = type("Click", (), {"x": left + 4.5 * cell, "y": top + .5 * cell})()
            app._board_click(event)
            app.update()
            self.assertEqual(app.result_title.cget("text"), "X wins!")
            self.assertTrue(app.result_card.winfo_ismapped())
            app.result_back_button.invoke()
            app.update()
            self.assertEqual(app.page, "rooms")
            self.assertEqual(len(app.rooms), 3)
            self.assertIsNone(app._result_timer)
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()


if __name__ == "__main__":
    unittest.main()
