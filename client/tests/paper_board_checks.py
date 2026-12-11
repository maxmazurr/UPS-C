"""Real Tk checks for incremental rendering and bounded pencil animation."""
import pathlib
import sys
import time
import unittest

from PIL import ImageStat

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client.paper_board import mark_image, winning_segment
from client.protocol import ServerEvent


def ink_average(image, threshold=128):
    """Average colour of the solid ink, ignoring soft edges and transparency."""
    solid = image.getchannel("A").point(lambda value: 255 if value > threshold else 0)
    return tuple(ImageStat.Stat(image.convert("RGB"), solid).mean)


class PaperBoardChecks(unittest.TestCase):
    def setUp(self):
        self.app = TicTacToeApp()
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))
        self.app._show_game()
        self.app.update()

    def tearDown(self):
        for callback in self.app.tk.call("after", "info"):
            self.app.after_cancel(callback)
        self.app._close()
        self.assertEqual(self.errors, [])

    def pump(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            self.app.update()
            time.sleep(.01)

    def test_new_move_preserves_paper_and_existing_marks(self):
        app = self.app
        app.game.board[2][3] = "X"
        app._draw_board()
        paper = app.canvas.find_withtag("paper")
        old_piece = app.canvas.find_withtag("piece-2-3")
        self.assertTrue(paper, "board needs a cached paper layer")
        self.assertTrue(old_piece)
        app.game.board[4][5] = "O"
        app._draw_board()
        self.assertEqual(app.canvas.find_withtag("paper"), paper)
        self.assertEqual(app.canvas.find_withtag("piece-2-3"), old_piece)
        self.assertTrue(app.canvas.find_withtag("piece-4-5"))

    def test_last_move_wash_follows_single_moves_and_clears_on_new_board(self):
        app, canvas = self.app, self.app.canvas

        def washed_cell():
            items = canvas.find_withtag("last-move")
            if not items:
                return None
            x1, y1, x2, y2 = canvas.coords(items[0])
            return canvas.cell_at((x1 + x2) / 2, (y1 + y2) / 2)

        app._draw_board()
        self.assertIsNone(washed_cell())
        for key, symbol in (((2, 3), "X"), ((4, 5), "O")):
            app.game.board[key[0]][key[1]] = symbol
            app._draw_board()
            self.assertEqual(washed_cell(), key)
        order = canvas.find_all()
        wash = order.index(canvas.find_withtag("last-move")[0])
        self.assertLess(max(map(order.index, canvas.find_withtag("paper"))), wash, "above the grid")
        self.assertLess(wash, min(map(order.index, canvas.find_withtag("piece"))), "under the ink")
        app.geometry("900x690")
        app.update()
        app._draw_board()
        self.assertEqual(washed_cell(), (4, 5), "resize keeps the mark")
        app.game.clear_board()
        app._draw_board()
        self.assertIsNone(washed_cell(), "a new game clears the mark")

    def test_marks_keep_distinct_ink_colors_through_animation_and_resize(self):
        app = self.app
        app.game.board[2][3], app.game.board[4][5] = "X", "O"
        app._draw_board()
        for size in (None, "900x690"):
            if size:
                app.geometry(size)
                app.update()
                app._draw_board()
            cell = app.canvas.geometry()[2]
            for key, symbol in (((2, 3), "X"), ((4, 5), "O")):
                app.canvas._cache_poses(key)
                items = app.canvas.find_withtag(f"piece-{key[0]}-{key[1]}")
                self.assertEqual(len(items), 4, "one cached image per boil pose")
                self.assertTrue(all(app.canvas.type(item) == "image" for item in items))
                for pose in range(4):
                    red, _, blue = ink_average(mark_image(symbol, cell, app.canvas._seed(key, symbol), pose))
                    if symbol == "X":
                        self.assertGreater(red, blue, "Cross strokes must use red ink in every pose")
                    else:
                        self.assertGreater(blue, red, "Nought strokes must retain blue ink")

    def test_ink_tapers_and_draws_progressively(self):
        cell = 56
        full = mark_image("X", cell, 11)
        alpha = full.getchannel("A")
        self.assertGreater(alpha.getextrema()[1], 200, "a solid ink body")
        self.assertEqual(alpha.getpixel((0, 0)), 0, "transparent around the mark")
        coverage = [sum(value > 64 for value in mark_image("O", cell, 7, progress=p).getchannel("A").tobytes())
                    for p in (0, .3, .7, 1)]
        self.assertEqual(coverage[0], 0)
        self.assertEqual(coverage, sorted(coverage), "the stroke only grows while drawing")
        poses = [mark_image("X", cell, 11, pose).getchannel("A").getbbox() for pose in range(4)]
        self.assertGreater(len(set(poses)), 1, "boil poses redraw the mark slightly")
        for pose in poses:
            self.assertTrue(all(abs(a - b) <= cell * .08 for a, b in zip(pose, poses[0])),
                            "boil stays a gentle redraw, not a jump")

    def test_drawing_finishes_and_short_boil_stops_in_idle(self):
        app = self.app
        app.game.board[4][4] = "X"
        app._draw_board()
        self.assertIsNotNone(getattr(app.canvas, "animation_timer", None),
                             "new moves should draw a pencil stroke")
        self.pump(1.9)
        self.assertIsNone(app.canvas.animation_timer)
        ids = app.canvas.find_withtag("piece-4-4")

        def shown():
            return tuple((app.canvas.coords(item), app.canvas.itemcget(item, "image"),
                          app.canvas.itemcget(item, "state")) for item in ids)
        before = shown()
        self.pump(.2)
        self.assertEqual(shown(), before)

    def test_hiding_or_disabling_motion_cancels_animation(self):
        app = self.app
        app.game.board[1][1] = "O"
        app._draw_board()
        self.assertIsNotNone(getattr(app.canvas, "animation_timer", None))
        app._show_rooms()
        self.assertIsNone(app.canvas.animation_timer)
        app._show_game()
        app.update()
        app.canvas.set_motion("Off")
        app.game.board[5][5] = "X"
        app._draw_board()
        self.assertIsNone(app.canvas.animation_timer)
        self.assertTrue(app.canvas.find_withtag("piece-5-5"))

    def test_restore_and_resize_do_not_animate_a_full_board(self):
        app = self.app
        for row in range(10):
            for column in range(10):
                app.game.board[row][column] = "X" if (row + column) % 2 else "O"
        app._draw_board()
        self.assertIsNone(getattr(app.canvas, "animation_timer", None))
        self.assertTrue(app.canvas.find_withtag("piece-9-9"))
        app.geometry("900x690")
        app.update()
        self.assertIsNone(app.canvas.animation_timer)
        self.assertTrue(app.canvas.find_withtag("piece-0-0"))

    def test_winning_runs_draw_once_stop_and_clear_for_a_new_game(self):
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            board = [[None] * 10 for _ in range(10)]
            start = (1, 6) if dc == -1 else (1, 1)
            for index in range(5):
                board[start[0] + dr * index][start[1] + dc * index] = "X"
            end = start[0] + dr * 4, start[1] + dc * 4
            self.assertEqual(winning_segment(board), (start, end))
            board[end[0]][end[1]] = None
            self.assertIsNone(winning_segment(board))
        app = self.app
        for column in range(5):
            app.game.board[3][column] = "O"
        app._draw_board()
        self.assertFalse(app.canvas.find_withtag("winning-line"), "only a confirmed result crosses marks")
        app.game.result = "Ничья"
        app._draw_board()
        self.assertFalse(app.canvas.find_withtag("winning-line"), "draws must not cross any marks")
        app.game.result = "Победил O"
        app._draw_board()
        self.assertTrue(app.canvas.find_withtag("winning-line"))
        self.assertIsNotNone(app.canvas.animation_timer)
        self.pump(.65)
        self.assertIsNone(app.canvas.animation_timer)
        items = app.canvas.find_withtag("winning-line")
        self.assertEqual(app.canvas.itemcget(items[-1], "state"), "normal")
        stroke = app.canvas._win_image(1)
        red, green, blue = ink_average(stroke, threshold=200)
        self.assertLess(max(red, green, blue) - min(red, green, blue), 12, "neutral graphite")
        self.assertLess(red, 64, "Winning stroke must be black")
        cell = app.canvas.geometry()[2]
        left, top, right, bottom = stroke.getchannel("A").getbbox()
        self.assertGreater(right - left, cell * 4.5, "the stroke crosses the whole run")
        self.assertGreaterEqual(bottom - top, max(3.2, cell * .085), "a bold stroke")
        coordinates, image = app.canvas.coords(items[-1]), app.canvas.itemcget(items[-1], "image")
        app._draw_board()
        self.assertEqual(app.canvas.find_withtag("winning-line"), items)
        self.assertEqual(app.canvas.coords(items[-1]), coordinates)
        self.assertEqual(app.canvas.itemcget(items[-1], "image"), image)
        app.game.clear_board()
        app.game.result = None
        app._draw_board()
        self.assertFalse(app.canvas.find_withtag("winning-line"))
        app.canvas.set_motion("Off")
        for column in range(5):
            app.game.board[0][column] = "X"
        app.game.result = "Победа"
        app._draw_board()
        self.assertTrue(app.canvas.find_withtag("winning-line"))
        self.assertIsNone(app.canvas.animation_timer)

    def test_server_end_and_general_state_keep_the_winning_board_briefly(self):
        app = self.app
        app.game.enter_room("Lobby1")
        app.game.room_id, app.current_room = 0, "Lobby1"
        app.game.phase = "ACTIVE"
        app.game.symbol = app.game.turn = "X"
        for column in range(4):
            app.game.board[0][column] = "X"
            app.game.board[1][column] = "O"
        app._draw_board()
        app._processing_events = True
        app._handle_frame(ServerEvent("update", 5, {"row": 0, "column": 4, "symbol": "X"}))
        app._handle_frame(ServerEvent("end", 5, {"result": "WIN", "symbol": "X"}))
        app._handle_frame(ServerEvent("state", 5, {"room_id": -1, "room_name": "GENERAL",
            "self_ready": False, "opponent_login": "", "opponent_ready": False,
            "opponent_status": "NONE", "phase": "WAITING"}))
        app._processing_events = False
        app._refresh()
        app.update()
        self.assertEqual(app.game.room_id, -1, "the model must accept server state immediately")
        self.assertTrue(all(value is None for row in app.game.board for value in row))
        self.assertEqual(app.page, "game")
        self.assertTrue(app.canvas.find_withtag("winning-line"))
        self.assertEqual(app._result_board[0][4], "X")
        self.pump(1.35)
        self.assertEqual(app.page, "game", "Keep the result long enough to read it")
        app.result_back_button.invoke()
        self.assertEqual(app.page, "rooms")
        self.assertIsNone(app._result_board)
        self.assertIsNone(app.canvas.animation_timer)

    def test_mark_pool_bounds_cached_photos_across_full_board(self):
        app = self.app
        for row in range(10):
            for column in range(10):
                app.game.board[row][column] = "X" if (row + column) % 2 else "O"
        app._draw_board()
        for key in list(app.canvas._pieces):
            app.canvas._cache_poses(key)
        # 11 variants x 2 symbols x 4 boil poses = at most 88 cached PhotoImages for 100 marks.
        self.assertLessEqual(len(app.canvas._ink), 88)
        self.assertGreater(len(app.canvas._ink), 20)


if __name__ == "__main__":
    unittest.main()
