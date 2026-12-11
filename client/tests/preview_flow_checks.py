"""Click-through demo checks: actual widgets, no network or identity writes."""
import pathlib
import sys
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.paper_board import winning_segment
from client.preview import InterfaceDemo


class PreviewFlowChecks(unittest.TestCase):
    def setUp(self):
        self.network = patch('client.app.NetworkClient', side_effect=AssertionError('Demo opened a socket'))
        self.identity = patch('client.session.GuestSession.prepare',
                              side_effect=AssertionError('Demo wrote an identity'))
        self.network.start()
        self.identity.start()
        self.addCleanup(self.network.stop)
        self.addCleanup(self.identity.stop)
        self.app = InterfaceDemo()
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))
        self.pump()

    def pump(self, seconds=.2):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.update()
            time.sleep(.01)

    def tearDown(self):
        for callback in self.app.tk.call('after', 'info'):
            self.app.after_cancel(callback)
        self.app._close()
        self.assertEqual(self.errors, [])

    def test_menu_form_rooms_ready_board_and_back_are_clickable(self):
        app = self.app
        self.assertIsNone(app._network_timer)
        app.menu_play_button.invoke()
        self.pump()
        self.assertEqual(app.page, 'login')
        app.form_vars['name'].set('')
        app.join_server_button.invoke()
        self.assertIn('required', app.form_notice.cget('text'))
        app.form_vars['name'].set('Student')
        app.form_vars['port'].set('0')
        app.join_server_button.invoke()
        self.assertTrue(app.connection_expanded)
        self.assertIn('65535', app.form_notice.cget('text'))
        app.form_vars['port'].set('5000')
        app.join_server_button.invoke()
        self.pump()
        self.assertEqual(app.page, 'rooms')
        self.assertEqual(app.settings['name'], 'Student')
        app.rooms_refresh_button.invoke()
        self.pump()
        self.assertEqual(len(app.rooms), 3)
        app._room_rows['Quiet corner'][2].invoke()
        self.pump()
        self.assertEqual(app.game.phase, 'WAITING')
        self.assertEqual(app.player_states[1].cget('text'), 'Ready')
        app.ready_button.invoke()
        self.pump()
        self.assertEqual(app.game.phase, 'ACTIVE')
        self.assertEqual(app.current_room, 'Quiet corner')
        left, top, cell = app.canvas.geometry()
        app.canvas.event_generate('<Button-1>', x=int(left + cell / 2), y=int(top + cell / 2))
        self.pump()
        self.assertEqual(app.game.board[0][0], 'X')
        app.motion_control.set('Off')
        app._set_motion('Off')
        app.leave_button.invoke()
        self.pump()
        self.assertEqual(app.page, 'rooms')
        app.preview_nav['Menu'].invoke()
        app.menu_rooms_button.invoke()
        self.pump()
        self.assertEqual(app.page, 'login')
        self.assertTrue(app.connection_expanded)

    def test_result_and_connection_scenes_use_real_controls_and_can_recover(self):
        app = self.app
        for action, title in (('You win', 'You win!'), ('Opponent wins', 'O wins!'), ('Draw', 'Draw')):
            app.demo_buttons[action].invoke()
            self.pump()
            self.assertEqual(app.result_title.cget('text'), title)
            self.assertTrue(app.result_card.winfo_ismapped())
            self.assertEqual(winning_segment(app.game.board) is None, action == 'Draw')
            app.result_back_button.invoke()
            self.pump()
            self.assertEqual(app.page, 'rooms')
            self.assertIsNone(app._result_timer)
        app.preview_nav['Play'].invoke()
        for action in ('Reconnecting', 'Offline'):
            app.demo_buttons[action].invoke()
            self.pump()
            self.assertEqual(app.game.phase, 'PAUSED')
            self.assertFalse(app.game.can_move(0, 0))
            recovery_control = app.recovery_button if action == 'Offline' else app.demo_buttons['Online']
            self.assertTrue(recovery_control.winfo_ismapped())
            self.assertFalse(app.reconnect_button.winfo_ismapped())
            recovery_control.invoke()
            self.pump()
            self.assertEqual(app.game.phase, 'ACTIVE')
            self.assertTrue(app.game.can_move(0, 0))
        app.disconnect_button.invoke()
        self.pump()
        self.assertEqual(app.page, 'login')
        self.assertEqual(app.form_entries['name'].cget('state'), 'normal')
        app.demo_buttons['Online'].invoke()
        self.assertEqual(app.connection_badge.cget('text'), 'Online')

    def test_demo_bar_and_screens_fit_small_and_large_windows(self):
        app = self.app
        for size in ('900x690', '1920x1080'):
            app.geometry(size)
            self.pump(.5)
            for widget in app.demo_buttons.values():
                self.assertGreaterEqual(widget.winfo_rootx(), app.winfo_rootx())
                self.assertLessEqual(widget.winfo_rootx() + widget.winfo_width(),
                                     app.winfo_rootx() + app.winfo_width())
                text_bounds = widget._canvas.bbox('paper-text')
                self.assertGreaterEqual(text_bounds[0], 10, widget.cget('text'))
                self.assertLessEqual(text_bounds[2], widget.winfo_width() - 10,
                                     widget.cget('text'))
            for action in (app.preview_nav['Play'].invoke, app.demo_buttons['Offline'].invoke,
                           app.demo_buttons['Reconnecting'].invoke, app.demo_buttons['You win'].invoke,
                           lambda: app._demo_login(expanded=True)):
                action()
                self.pump()
                widget = (app.result_back_button if app._result_board else
                          app.motion_control if app.page == 'game' else app.form_notice)
                self.assertGreaterEqual(widget.winfo_rooty(), app.body.winfo_rooty())
                self.assertLessEqual(widget.winfo_rooty() + widget.winfo_height(),
                                     app.demo_bar.winfo_rooty())
                if app.page == 'game':
                    self.assertLessEqual(app.game_sidebar.winfo_rooty() + app.game_sidebar.winfo_height(),
                                         app.demo_bar.winfo_rooty())


if __name__ == '__main__':
    unittest.main()
