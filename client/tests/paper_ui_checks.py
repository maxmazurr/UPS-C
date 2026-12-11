"""Desktop checks for generated paper controls and their keyboard behavior."""
import pathlib
import sys
import unittest
import time
import tempfile
from unittest.mock import Mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
import customtkinter as ctk
from client.paper_ui import INK, PaperButton, PaperChoices, PaperPanel, assets_for
from client.preview import PaperPreview
from client.app import TicTacToeApp
from client.protocol import Room


class PaperUiTests(unittest.TestCase):
    def test_torn_sheet_keeps_background_grid_and_cached_surface(self):
        backdrop = PaperPanel(self.root, ruled=True)
        backdrop.pack(fill="both", expand=True)
        sheet = PaperPanel(backdrop, width=300, height=160, torn=True, binding=True)
        sheet.place(x=35, y=25)
        self.root.update()
        assets = assets_for(sheet)
        bitmap = assets._torn_piece(300, 160, pose="strip-sheet")
        self.assertEqual(bitmap.mode, 'RGBA')
        self.assertLess(bitmap.getpixel((0, 0))[3], 10)
        self.assertEqual(bitmap.getpixel((150, 80))[3], 255)
        self.assertTrue(any(0 < alpha < 220 for alpha in bitmap.getchannel('A').tobytes()))
        self.assertEqual(len(sheet._canvas.find_withtag('paper-backdrop')), 1)
        rules = sheet._canvas.find_withtag('paper-rule')
        self.assertTrue(rules, 'Grid must remain visible outside torn edges')
        first = sheet._canvas.coords(rules[0])
        step = round(backdrop._apply_widget_scaling(26))
        self.assertAlmostEqual((first[0] + sheet.winfo_x()) % step, 0)
        image = sheet._paper_photo
        items = sheet._canvas.find_all()
        sheet._draw()
        self.assertIs(sheet._paper_photo, image)
        self.assertEqual(sheet._canvas.find_all(), items)
        sheet.place(x=49, y=31)
        self.root.update()
        self.assertIs(sheet._paper_photo, image, 'Moving the sheet must reuse its bitmap')
        rules = sheet._canvas.find_withtag('paper-rule')
        first = sheet._canvas.coords(rules[0])
        self.assertAlmostEqual((first[0] + sheet.winfo_x()) % step, 0)

    def setUp(self):
        self.root = ctk.CTk()
        self.root.geometry("420x240")

    def tearDown(self):
        for callback in self.root.tk.call("after", "info"):
            self.root.after_cancel(callback)
        self.root.destroy()

    def run_for(self, milliseconds):
        self.root.after(milliseconds, self.root.quit)
        self.root.mainloop()

    def test_hover_cycles_cached_paper_without_moving_text(self):
        button = PaperButton(self.root, text="Play", width=240)
        button.pack()
        self.root.update()
        button._on_enter()
        items = button._canvas.find_all()
        position = button._canvas.coords("paper-text")
        frames = [button._paper_photo]
        for _ in range(3):
            self.run_for(150)
            frames.append(button._paper_photo)
            self.assertEqual(button._canvas.coords("paper-text"), position)
            self.assertEqual(button._canvas.find_all(), items)
        self.assertEqual(len({id(frame) for frame in frames}), 3)
        self.assertIs(frames[0], frames[3], "Playback must reuse its prepared frames")

    def test_hover_timer_stops_on_leave_disable_hide_press_and_destroy(self):
        errors = []
        self.root.report_callback_exception = lambda *args: errors.append(str(args[1]))
        for action in (lambda b: b._on_leave(), lambda b: b.configure(state="disabled"),
                       lambda b: b.pack_forget(), lambda b: self.root.withdraw(),
                       lambda b: b._on_press(), lambda b: b.destroy()):
            self.root.deiconify()
            button = PaperButton(self.root, text="Play")
            button.pack()
            self.root.update()
            button._on_enter()
            timer = getattr(button, "_hover_timer", None)
            self.assertIsNotNone(timer, "Hover must start a bounded frame loop")
            button._on_enter()
            self.assertEqual(button._hover_timer, timer, "Repeated enter must not duplicate timers")
            action(button)
            self.root.update()
            self.assertNotIn(timer, self.root.tk.call("after", "info"))
            if button.winfo_exists():
                button.destroy()
        self.root.deiconify()
        self.root._paper_motion = False
        button = PaperButton(self.root, text="Play")
        button.pack()
        self.root.update()
        button._on_enter()
        self.assertIsNone(button._hover_timer, "Motion Off must keep hover static")
        self.run_for(180)
        self.assertFalse(errors, errors)

    def test_live_text_disabled_state_and_keyboard_activation(self):
        calls = []
        button = PaperButton(self.root, text="Sign in", command=lambda: calls.append(1))
        button.pack()
        self.root.update()
        self.assertIsInstance(button, ctk.CTkButton)
        button.configure(text="Join room")
        self.assertEqual(button._canvas.itemcget("paper-text", "text"), "Join room")
        button.focus_force()
        button._canvas.event_generate("<Return>")
        self.root.update()
        self.assertEqual(calls, [1])
        button.configure(state="disabled")
        button.invoke()
        button._canvas.event_generate("<space>")
        self.root.update()
        self.assertEqual(calls, [1])
        button.configure(state="normal", emphasis=True)
        self.assertEqual(button._canvas.itemcget("paper-text", "fill"), INK)
        self.assertFalse(button._canvas.find_withtag("ink-fill"))
        button._focus_changed(False)
        resting = button._paper_photo
        button.configure(emphasis=False)
        self.assertIs(button._paper_photo, resting, "Primary buttons share the resting paper and shadow")
        items = button._canvas.find_all()
        button._canvas.event_generate("<Enter>")
        raised = button._paper_photo
        self.assertIsNot(raised, resting)
        resting_y = button._canvas.coords("paper-text")[1]
        button._canvas.event_generate("<ButtonPress-1>")
        self.assertGreater(button._canvas.coords("paper-text")[1], resting_y)
        self.assertIsNot(button._paper_photo, raised)
        button._canvas.event_generate("<ButtonRelease-1>")
        self.assertEqual(calls, [1, 1])
        self.assertEqual(button._canvas.coords("paper-text")[1], resting_y)
        button._on_leave()
        button._focus_changed(False)
        self.assertIsNot(button._paper_photo, raised)
        self.assertEqual(button._canvas.find_all(), items)

    def test_assets_are_shared_and_repainting_keeps_cached_image(self):
        panel = PaperPanel(self.root, width=320, height=180, ruled=True)
        panel.pack()
        self.root.update()
        assets = assets_for(panel)
        self.assertIs(assets, assets_for(self.root))
        self.assertIs(assets.photo("strip", 160, 44), assets.photo("strip", 160, 44))
        image = panel._paper_photo
        panel._draw()
        self.assertIs(panel._paper_photo, image)
        self.assertEqual(len(panel._canvas.find_withtag("paper-texture")), 1)
        self.assertTrue(panel._canvas.find_withtag("paper-rule"))

    def test_player_paper_lift_is_static_and_cached(self):
        panel = PaperPanel(self.root, torn=True, width=300, height=70)
        panel.pack()
        self.root.update()
        resting = panel._paper_photo
        panel.configure(lifted=True)
        raised = panel._paper_photo
        self.assertIsNot(raised, resting)
        items = panel._canvas.find_all()
        for _ in range(3):
            panel.configure(lifted=True)
            panel._draw()
            self.assertIs(panel._paper_photo, raised)
            self.assertEqual(panel._canvas.find_all(), items)
        panel.configure(lifted=False)
        self.assertIs(panel._paper_photo, resting)

    def test_button_states_use_paper_without_stacking_underlines(self):
        button = PaperButton(self.root, text="Rooms", tab=True)
        button.pack()
        self.root.update()
        resting = button._paper_photo
        button.configure(emphasis=True)
        self.assertIsNot(button._paper_photo, resting, "Selected tabs must stay visible at rest")
        selected = button._paper_photo
        items = button._canvas.find_all()
        for _ in range(3):
            button._focus_changed(True)
            button._on_enter()
            button._on_press()
            button._on_leave()
            button._focus_changed(False)
            button._draw()
            self.assertIs(button._paper_photo, selected)
            self.assertEqual(button._canvas.find_all(), items)
            for tag in ("ink-underline", "ink-selected", "ink-focus"):
                self.assertFalse(button._canvas.find_withtag(tag))
        button.configure(emphasis=False)
        self.assertIs(button._paper_photo, resting)
        button._focus_changed(True)
        self.assertIsNot(button._paper_photo, resting, "Keyboard focus must remain visible")
        button.configure(state="disabled")
        self.assertIs(button._paper_photo, resting)


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.session_path = pathlib.Path(self.directory.name) / 'session.json'

    def tearDown(self):
        self.directory.cleanup()

    def wait_until(self, app, predicate):
        # X11/WSLg acknowledges native size and focus asynchronously.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            app.update()
            if predicate():
                return
            time.sleep(.01)
        self.fail(f'Window did not settle: geometry={app.geometry()}, focus={app.focus_get()}')

    def wait_for_size(self, app, size):
        width, height = (round(int(value) * app._get_window_scaling())
                         for value in size.split('x'))
        self.wait_until(app, lambda: (app.winfo_width(), app.winfo_height()) == (width, height)
                        and app._layout_timer is None)

    def test_entry_text_stays_inside_paper_and_keeps_native_editing(self):
        app = TicTacToeApp(self.session_path)
        try:
            app._show_login()
            app._toggle_connection()
            self.wait_for_size(app, '1120x790')
            for scale in (1, 1.15, 1.5, 2):
                ctk.set_widget_scaling(scale)
                app.update_idletasks()
                for field in app.form_entries.values():
                    editor = field._entry
                    inset = round(6 * scale)
                    self.assertGreaterEqual(editor.winfo_y(), inset)
                    self.assertLessEqual(editor.winfo_y() + editor.winfo_height(),
                                         field.winfo_height() - inset)
                    field._draw()
                    self.assertFalse(field._canvas.find_withtag("entry-line"))
            ctk.set_widget_scaling(1)
            app.update_idletasks()
            name = app.form_entries["name"]
            name.delete(0, "end")
            name.insert(0, "paper_user")
            self.assertEqual(app.form_vars["name"].get(), "paper_user")
            name._entry.selection_range(0, 5)
            self.assertTrue(name._entry.selection_present())
            name.configure(state="disabled")
            name.insert(0, "blocked")
            self.assertEqual(name.get(), "paper_user")
            name.configure(state="normal")
            name.focus_force()
            self.wait_until(app, lambda: app.focus_get() is name._entry)
            name._draw()
            self.assertFalse(name._canvas.find_withtag("entry-line"))
            name._entry.event_generate("<Tab>")
            self.wait_until(app, lambda: app.focus_get() is app.form_entries['host']._entry)
            self.assertIs(app.focus_get(), app.form_entries["host"]._entry)
            calls = []
            app.join_server_button.configure(command=lambda: calls.append("play"))
            app.form_entries["host"]._entry.event_generate("<Return>")
            app.update()
            self.assertEqual(calls, ["play"])
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_online_menu_play_opens_name_entry_and_preserves_form_draft(self):
        app = TicTacToeApp(self.session_path)
        try:
            app.update()
            self.assertEqual(app.page, "menu")
            self.assertEqual(app.menu_play_button.cget("text"), "Play")
            self.assertIsNone(app.client)
            self.assertEqual(app.rooms_nav_button.cget("state"), "disabled")
            app.menu_play_button.invoke()
            app.update()
            self.assertEqual(app.page, "login")
            self.assertIsNone(app.client, "Play must wait for a name before opening a socket")
            app.form_vars["name"].set("draft-user")
            app.menu_nav_button.invoke()
            app.menu_rooms_button.invoke()
            app.update()
            self.assertEqual(app.page, "login")
            self.assertEqual(app.form_vars["name"].get(), "draft-user")
            self.assertTrue(app.connection_fields.winfo_ismapped())
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_online_play_uses_authenticated_rooms_and_keeps_server_game(self):
        app = TicTacToeApp(self.session_path)
        try:
            app.client = Mock(connected=True, running=False, fatal_error=None)
            app.client.drain_events.return_value = []
            app._handle_status({"state": "connected"})
            app.menu_play_button.invoke()
            app.geometry("900x690")
            self.wait_for_size(app, '900x690')
            self.assertEqual(app.page, "rooms")
            for button in (app.menu_nav_button, app.rooms_nav_button, app.disconnect_button, app.change_button):
                self.assertGreaterEqual(button.winfo_rootx(), app.header.winfo_rootx())
                self.assertLessEqual(button.winfo_rootx() + button.winfo_width(),
                                     app.header.winfo_rootx() + app.header.winfo_width())
            self.assertIsNone(app.current_room)
            app.client.join_room.assert_not_called()
            app.game.enter_room("Online room")
            app.current_room = "Online room"
            app.game.board[2][3] = "O"
            app._show_menu()
            app.menu_play_button.invoke()
            app.update()
            self.assertEqual(app.page, "game")
            self.assertEqual(app.game.board[2][3], "O")
            self.assertEqual(app.rooms_nav_button.cget("text"), "Game")
            app._disconnect()
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_fullscreen_and_resizing_keep_controls_stable_and_restore(self):
        app = PaperPreview()
        try:
            app.geometry("1120x790")
            self.wait_for_size(app, '1120x790')
            original = app.geometry()
            app._toggle_fullscreen()
            self.wait_until(app, lambda: bool(app.attributes('-fullscreen')))
            self.assertTrue(app._fullscreen)
            self.assertTrue(app.attributes("-fullscreen"))
            app._exit_fullscreen()
            self.wait_for_size(app, '1120x790')
            self.assertFalse(app._fullscreen)
            self.assertEqual(app.geometry(), original)
            for size in ("1920x1080", "1280x1350", "900x690"):
                app.geometry(size)
                self.wait_for_size(app, size)
                scale = app._get_window_scaling()
                self.assertAlmostEqual(app.menu_card.winfo_width(), 520 * scale, delta=4)
                self.assertGreater(app.menu_play_button.winfo_height(), app.menu_rooms_button.winfo_height())
                self.assertEqual(app.menu_play_button.winfo_width(), app.menu_rooms_button.winfo_width())
                title_center = app.menu_title.winfo_x() + app.menu_title.winfo_width() / 2
                self.assertAlmostEqual(title_center, app.menu_card.winfo_width() / 2, delta=2)
                bottom_gap = app.menu_card.winfo_height() - (
                    app.menu_rooms_button.winfo_y() + app.menu_rooms_button.winfo_height())
                self.assertGreaterEqual(bottom_gap, 40 * scale)
                self.assertGreaterEqual(app.menu_card.winfo_x(), 0)
                self.assertGreaterEqual(app.menu_card.winfo_y(), 0)
                self.assertLessEqual(app.menu_card.winfo_x() + app.menu_card.winfo_width(), app.body.winfo_width())
                self.assertLessEqual(app.menu_card.winfo_y() + app.menu_card.winfo_height(), app.body.winfo_height())
                self.assertAlmostEqual(app.menu_card.winfo_y() + app.menu_card.winfo_height() / 2,
                                       app.body.winfo_height() * .44, delta=2)
                app.menu_play_button.invoke()
                self.wait_until(app, lambda: app._layout_timer is None)
                self.assertAlmostEqual(app.canvas.winfo_width(), app.canvas.winfo_height(), delta=2)
                self.assertLessEqual(app.game_sidebar.winfo_rooty() + app.game_sidebar.winfo_height(),
                                     app.body.winfo_rooty() + app.body.winfo_height())
                app._preview_menu()
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_rooms_sheet_is_bounded_and_paper_fills_scrolling_viewport(self):
        app = PaperPreview()
        try:
            app._preview_rooms()
            for size in ("900x690", "1120x790", "1920x1080", "1280x1350"):
                app.geometry(size)
                self.wait_for_size(app, size)
                scale = app._get_widget_scaling()
                panel = app.rooms_panel
                self.assertLessEqual(panel.winfo_width(), 920 * scale + 2)
                self.assertLessEqual(panel.winfo_height(), 640 * scale + 2)
                self.assertGreaterEqual(panel.winfo_x(), 16 * scale)
                self.assertGreaterEqual(panel.winfo_y(), 16 * scale)
                self.assertLessEqual(panel.winfo_y() + panel.winfo_height(), app.body.winfo_height() - 16 * scale)
                self.assertAlmostEqual(panel.winfo_x() + panel.winfo_width() / 2,
                                       app.body.winfo_width() / 2, delta=2)
                viewport = app.room_scroll._parent_canvas
                self.assertGreaterEqual(app.room_list.winfo_height(), viewport.winfo_height())
                self.assertTrue(app.room_list._canvas.find_withtag("paper-texture"))
                self.assertEqual(app.room_list._paper_photo.height(), app.room_list.winfo_height())
            if sys.platform == "win32":
                app.state("zoomed")
                self.wait_until(app, lambda: app.state() == "zoomed" and app._layout_timer is None)
                self.assertLessEqual(panel.winfo_width(), 920 * app._get_widget_scaling() + 2)
                self.assertLessEqual(panel.winfo_height(), 640 * app._get_widget_scaling() + 2)
                app.state("normal")
                app.geometry("1120x790")
                self.wait_for_size(app, "1120x790")
            app.rooms = tuple(Room(i, f"Room {i}", (), 0, 2, False) for i in range(32))
            app._render_rooms()
            app.update()
            self.assertGreater(app.room_list.winfo_height(), viewport.winfo_height())
            viewport.yview_moveto(1)
            app.update()
            self.assertGreater(viewport.yview()[0], 0)
            last = app._room_rows["Room 31"][2]
            self.assertGreaterEqual(last.winfo_rooty(), viewport.winfo_rooty())
            self.assertLessEqual(last.winfo_rooty() + last.winfo_height(),
                                 viewport.winfo_rooty() + viewport.winfo_height())
            app.rooms = ()
            app._render_rooms()
            app.update()
            self.assertTrue(app.empty_rooms_label.winfo_ismapped())
            self.assertGreaterEqual(app.room_list.winfo_height(), viewport.winfo_height())
            self.assertEqual(viewport.yview(), (0.0, 1.0))
        finally:
            app._close()

    def test_connection_indicator_follows_authentication_and_disconnect(self):
        app = TicTacToeApp(self.session_path)
        app._show_login()
        try:
            app.geometry("900x690")
            self.wait_for_size(app, '900x690')
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
            app.client = Mock(connected=True, running=False, fatal_error=None)
            app.client.drain_events.return_value = []
            app._handle_status({"state": "connecting"})
            self.assertEqual(app.connection_badge.cget("text"), "Connecting")
            self.assertEqual(app.join_server_button.cget("text"), "Cancel")
            self.assertEqual(app.join_server_button.cget("state"), "normal")
            app._handle_status({"state": "connected"})
            self.assertEqual(app.connection_badge.cget("text"), "Online")
            self.assertIn("server", app.connection_label.cget("text"))
            online_dot = app.connection_dot.itemcget("status-dot", "fill")
            app._handle_status({"state": "reconnecting"})
            self.assertEqual(app.connection_badge.cget("text"), "Reconnecting")
            self.assertNotEqual(app.connection_dot.itemcget("status-dot", "fill"), online_dot)
            app._handle_status({"state": "manual"})
            app._handle_status({"state": "closed"})
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
            self.assertIn("Reconnect", app.connection_label.cget("text"))
            app._handle_status({"state": "auth_error"})
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
            self.assertEqual(app.join_server_button.cget("state"), "normal")
            app.connection_state = "connected"
            app._set_connection_text("Connected to server")
            app.form_vars["port"].set("invalid")
            app._connect()
            app.update()
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
            self.assertLessEqual(app.login_card.winfo_y() + app.login_card.winfo_height(), app.body.winfo_height())
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_compact_game_and_clear_actions_fit_the_minimum_window(self):
        app = PaperPreview(start_page="game")
        try:
            for size in ("1120x790", "900x690", "1600x900"):
                app.geometry(size)
                self.wait_for_size(app, size)
                self.assertAlmostEqual(app.canvas.winfo_width(), app.canvas.winfo_height(), delta=2)
                self.assertGreaterEqual(app.canvas.winfo_width(), 320 * app._get_window_scaling())
                for widget in (app.canvas.master, app.ready_button.master):
                    self.assertGreaterEqual(widget.winfo_rootx(), app.body.winfo_rootx())
                    self.assertGreaterEqual(widget.winfo_rooty(), app.body.winfo_rooty())
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                         app.body.winfo_rootx() + app.body.winfo_width())
                    self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                         app.body.winfo_rooty() + app.body.winfo_height())
                for button in (*app.preview_nav.values(), app.ready_button, app.leave_button):
                    self.assertGreaterEqual(button.winfo_height(), 52)
                    x1, _, x2, _ = button._canvas.bbox("paper-text")
                    self.assertGreaterEqual(x1, 6)
                    self.assertLessEqual(x2, button.winfo_width() - 6)
                self.assertLessEqual(app.motion_control.winfo_y() + app.motion_control.winfo_height(),
                                     app.ready_button.master.winfo_height())
            self.assertEqual(app.ready_button.cget("text"), "New game")
            self.assertEqual(app.leave_button.cget("text"), "Back to rooms")
            app.ready_button.invoke()
            app.update()
            self.assertTrue(all(value is None for row in app.game.board for value in row))
            self.assertEqual(app.game_status.cget("text"), "X's turn")
            app.leave_button.invoke()
            app.update()
            self.assertEqual(app.page, "rooms")
            self.assertIsNone(app.canvas.animation_timer)
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_resize_roundtrips_keep_controls_stable_and_demo_compact(self):
        app = PaperPreview(start_page="game")
        try:
            self.wait_for_size(app, '1120x790')
            original_board = app.canvas
            font = app.ready_button._canvas.itemcget('paper-text', 'font')
            height = app.ready_button.winfo_height()
            for size in ('1920x1080', '900x690', '1600x900', '1280x1350', '1120x790'):
                app.geometry(size)
                self.wait_for_size(app, size)
                self.assertEqual(app.ready_button.winfo_height(), height)
                self.assertEqual(app.ready_button._canvas.itemcget('paper-text', 'font'), font)
                self.assertIs(app.canvas, original_board)
                self.assertAlmostEqual(app.canvas.winfo_width(), app.canvas.winfo_height(), delta=2)
                self.assertLessEqual(app.game_sidebar.winfo_height(), 440 * app._get_window_scaling())
                for widget in (app.canvas.master, app.game_sidebar):
                    self.assertGreaterEqual(widget.winfo_rootx(), app.body.winfo_rootx())
                    self.assertGreaterEqual(widget.winfo_rooty(), app.body.winfo_rooty())
                    self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                         app.body.winfo_rootx() + app.body.winfo_width())
                    self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                         app.body.winfo_rooty() + app.body.winfo_height())
            self.assertEqual(app.opponent_status.cget('text'), '')
            self.assertFalse(app.opponent_status.winfo_ismapped())
            self.assertFalse(app.game_notice.winfo_ismapped())
            if sys.platform == 'win32':
                app.state('zoomed')
                self.wait_until(app, lambda: app.state() == 'zoomed' and app._layout_timer is None)
                self.assertEqual(app.ready_button.winfo_height(), height)
                self.assertEqual(app.ready_button._canvas.itemcget('paper-text', 'font'), font)
                self.assertGreaterEqual(app.game_sidebar.winfo_rooty(), app.body.winfo_rooty())
                self.assertLessEqual(app.game_sidebar.winfo_rooty() + app.game_sidebar.winfo_height(),
                                     app.body.winfo_rooty() + app.body.winfo_height())
                app.state('normal')
                self.wait_for_size(app, '1120x790')
                self.assertEqual(app.ready_button.winfo_height(), height)
        finally:
            for callback in app.tk.call('after', 'info'):
                app.after_cancel(callback)
            app._close()

    def test_guest_entry_has_one_name_field_and_optional_server_settings(self):
        app = TicTacToeApp(self.session_path)
        app._show_login()
        try:
            app.geometry("900x690")
            self.wait_for_size(app, '900x690')
            for button in (app.reconnect_button, app.disconnect_button, app.change_button):
                x1, _, x2, _ = button._canvas.bbox("paper-text")
                self.assertGreaterEqual(x1, 6)
                self.assertLessEqual(x2, button.cget("width") - 6)
            self.assertEqual(set(app.form_entries), {"name", "host", "port"})
            self.assertTrue(app.form_entries["name"].winfo_ismapped())
            self.assertFalse(app.form_entries["host"].winfo_ismapped())
            self.assertTrue(app.join_server_button.winfo_ismapped())
            self.assertEqual(app.join_server_button.cget("text"), "Play")
            app.form_vars["name"].set("same-user")
            app._toggle_connection()
            app.update()
            self.assertTrue(app.form_entries["host"].winfo_ismapped())
            self.assertEqual(app.form_vars["name"].get(), "same-user")
            self.assertGreaterEqual(app.login_card.winfo_y(), 0)
            self.assertLessEqual(app.login_card.winfo_y() + app.login_card.winfo_height(), app.body.winfo_height())
            app.form_vars["port"].set("invalid")
            app._toggle_connection()
            self.assertFalse(app._read_form())
            app.update()
            self.assertTrue(app.connection_fields.winfo_ismapped())
            app.notice = "NAME_IN_USE"
            app._refresh()
            self.assertIn("Choose another name", app.form_notice.cget("text"))
            self.assertEqual(app.notice, "NAME_IN_USE")
            app.update()
            self.assertLessEqual(app.login_card.winfo_y() + app.login_card.winfo_height(), app.body.winfo_height())
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_menu_rooms_and_play_are_available_without_a_server(self):
        app = PaperPreview()
        errors = []
        app.report_callback_exception = lambda *args: errors.append(str(args[1]))
        try:
            app.update()
            self.assertEqual(app.page, "menu")
            self.assertEqual(app.connection_badge.cget("text"), "Offline")
            self.assertIn("Local play", app.connection_label.cget("text"))
            self.assertFalse(app.login_card.winfo_ismapped())
            self.assertTrue(app.menu_card.winfo_ismapped())
            self.assertFalse(hasattr(app, "brand_canvas"))
            self.assertTrue(app.preview_nav["Menu"].emphasis)
            self.assertFalse(app.preview_nav["Rooms"].emphasis)
            self.assertIsNone(app._network_timer)
            app.menu_rooms_button.invoke()
            app.update()
            self.assertEqual(app.page, "rooms")
            self.assertFalse(hasattr(app, "brand_canvas"))
            self.assertFalse(app.preview_nav["Menu"].emphasis)
            self.assertTrue(app.preview_nav["Rooms"].emphasis)
            self.assertEqual(app._room_rows["Lunch break"][2].cget("state"), "disabled")
            app._room_rows["Fresh page"][2].invoke()
            app.update()
            self.assertEqual(app.page, "game")
            self.assertEqual(app.current_room, "Fresh page")
            left, top, cell = app.canvas.geometry()
            app.canvas.event_generate("<Button-1>", x=int(left + cell / 2), y=int(top + cell / 2))
            app.update()
            self.assertEqual(app.game.board[0][0], "X")
            self.assertIsNotNone(app.canvas.animation_timer)
            app.motion_control._buttons["Off"].invoke()
            self.assertEqual(app.motion_control.get(), "Off")
            self.assertIsNone(app.canvas.animation_timer)
            app._preview_menu()
            app.update()
            self.assertIsNone(app.canvas.animation_timer)
            app.preview_nav["Play"].invoke()
            app.update()
            self.assertEqual(app.game.board[0][0], "X", "navigation must retain the game")
            self.assertEqual(app.game_notice.cget("text"), "")
            self.assertEqual(app.game_status.cget("text"), "O's turn")
            app._preview_menu()
            app.menu_play_button.invoke()
            app.update()
            self.assertEqual(app.page, "game")
            self.assertTrue(all(value is None for row in app.game.board for value in row))
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()
        self.assertEqual(errors, [])

    def test_offline_menu_keyboard_focus_and_game_status_layout(self):
        app = PaperPreview()
        try:
            app.geometry("900x690")
            self.wait_for_size(app, '900x690')
            app.focus_force()
            app.menu_play_button.focus_set()
            self.wait_until(app, lambda: app.focus_get() is app.menu_play_button._canvas)
            self.assertIs(app.focus_get(), app.menu_play_button._canvas)
            app.menu_play_button._canvas.event_generate("<Tab>")
            self.wait_until(app, lambda: app.focus_get() is app.menu_rooms_button._canvas)
            self.assertIs(app.focus_get(), app.menu_rooms_button._canvas)
            self.assertTrue(app.menu_rooms_button._ink_focus)
            self.assertFalse(app.menu_rooms_button._canvas.find_withtag("ink-focus"))
            self.assertFalse(app.menu_card.winfo_y() < 0)
            self.assertLessEqual(app.menu_card.winfo_y() + app.menu_card.winfo_height(), app.body.winfo_height())
            app.menu_play_button.invoke()
            app.update()
            self.assertIn("Five in a row", app.board_rule.cget("text"))
            self.assertEqual(app.turn_mark.cget("text"), "X")
            self.assertEqual(app.turn_mark.cget("text_color"), "#A33F36")
            app.game.symbol = app.game.turn = "O"
            app._update_game()
            app.update()
            self.assertEqual(app.turn_mark.cget("text"), "O")
            self.assertEqual(app.turn_mark.cget("text_color"), INK)
            canvas_size = app.canvas.winfo_width(), app.canvas.winfo_height()
            app.game.result = "O wins!"
            app.game.phase = "FINISHED"
            app.notice = "Select New game to play again."
            app._update_game()
            app.update()
            self.assertEqual(app.turn_mark.cget("text"), "O")
            self.assertEqual(canvas_size, (app.canvas.winfo_width(), app.canvas.winfo_height()))
            self.assertLessEqual(app.motion_control.winfo_rooty() + app.motion_control.winfo_height(),
                                 app.game_sidebar.winfo_rooty() + app.game_sidebar.winfo_height())
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()

    def test_online_sidebar_keeps_actions_visible_with_long_names_and_pause(self):
        app = TicTacToeApp()
        try:
            app.geometry("900x690")
            app.game.symbol = app.game.turn = "X"
            app.game.opponent_login = "W" * 64
            app._show_game()
            for phase, loss in (("WAITING", "ONLINE"), ("ACTIVE", "ONLINE"),
                                ("PAUSED", "SHORT_LOSS"), ("PAUSED", "LONG_LOSS")):
                app.game.phase, app.game.opponent_status = phase, loss
                app.notice = "Wait for both players to be ready and connected."
                app._update_game()
                app.update()
                self.assertTrue(app.motion_control.winfo_ismapped())
                self.assertGreaterEqual(app.motion_control.winfo_height(), 38)
                self.assertLessEqual(app.motion_control.winfo_rooty() + app.motion_control.winfo_height(),
                                     app.game_sidebar.winfo_rooty() + app.game_sidebar.winfo_height())
            self.assertIn("Opponent is offline", app.opponent_status.cget("text"))
            app.game.result = "Победил " + "W" * 64
            app.game.phase = "FINISHED"
            app._update_game()
            app.update()
            self.assertIn("Winner:", app.game_status.cget("text"))
            self.assertGreaterEqual(app.motion_control.winfo_height(), 38)
        finally:
            for callback in app.tk.call("after", "info"):
                app.after_cancel(callback)
            app._close()


if __name__ == "__main__":
    unittest.main()
