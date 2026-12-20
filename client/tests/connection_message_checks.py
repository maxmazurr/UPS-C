"""Connection explanations and next actions through the real Tk screens."""
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client.protocol import ServerEvent


class ConnectionMessageChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = TicTacToeApp(pathlib.Path(self.directory.name) / 'session.json')
        if self.app._network_timer is not None:
            self.app.after_cancel(self.app._network_timer)
            self.app._network_timer = None
        self.app.settings['name'] = 'Alice'
        self.app.client = Mock(connected=False, running=False)
        self.app._show_login()
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))

    def tearDown(self):
        for callback in self.app.tk.call('after', 'info'):
            self.app.after_cancel(callback)
        self.app._close()
        self.directory.cleanup()
        self.assertEqual(self.errors, [])

    def state(self, room_id=0, phase='ACTIVE'):
        self.app._handle_frame(ServerEvent('state', 5, {
            'room_id': room_id, 'room_name': 'GENERAL' if room_id == -1 else 'Lobby1',
            'self_ready': False, 'opponent_login': 'Jamie', 'opponent_ready': True,
            'opponent_status': 'ONLINE', 'phase': phase,
        }))

    def test_unavailable_has_retry_and_auto_attempt_can_be_cancelled(self):
        app = self.app
        app._handle_status({'state': 'connecting', 'reason': 'server_unavailable'})
        self.assertIn('Server unavailable', app.form_notice.cget('text'))
        self.assertEqual(app.join_server_button.cget('text'), 'Cancel')
        with patch.object(app, '_disconnect') as cancel:
            app._refresh()
            app.join_server_button.invoke()
            cancel.assert_called_once()
        app._handle_status({'state': 'manual', 'reason': 'server_unavailable'})
        self.assertIn('Server settings', app.form_notice.cget('text'))
        self.assertEqual(app.join_server_button.cget('text'), 'Retry')
        self.assertEqual(app.connection_toggle.cget('state'), 'normal')

    def test_name_conflict_focuses_editable_name_and_does_not_auto_retry(self):
        app = self.app
        app._handle_status({'state': 'connecting'})
        app._handle_frame(ServerEvent('ack', 7, {'success': False, 'message': 'NAME_IN_USE'}))
        app._handle_status({'state': 'auth_error', 'reason': 'NAME_IN_USE'})
        app.update()
        self.assertIn('another name', app.form_notice.cget('text'))
        self.assertIn('Play', app.form_notice.cget('text'))
        self.assertEqual(app.form_entries['name'].cget('state'), 'normal')
        self.assertEqual(app.form_vars['name'].get(), 'Alice')
        self.assertTrue(app.form_entries['name']._entry.selection_present())
        self.assertIsNone(app.client)

    def test_recovery_expiry_has_one_card_and_preserves_board_until_server_state(self):
        app = self.app
        self.state()
        app.game.board[2][3] = 'X'
        app._handle_status({'state': 'reconnecting'})
        self.assertIn('automatically', app.opponent_status.cget('text'))
        app._handle_status({'state': 'manual', 'reason': 'recovery_expired'})
        app.update()
        self.assertIn('timed out', app.opponent_status.cget('text'))
        self.assertIn('Reconnect', app.opponent_status.cget('text'))
        self.assertFalse(app.connection_label.winfo_ismapped())
        self.assertFalse(app.game_notice.winfo_ismapped())
        self.assertTrue(app.recovery_button.winfo_ismapped())
        self.assertEqual(app.game.board[2][3], 'X')
        app.client.connected = True
        app._handle_status({'state': 'connected'})
        self.state()
        self.assertEqual(app.notice, '')
        self.assertNotIn('timed out', app.opponent_status.cget('text'))

    def test_missing_session_returns_to_rooms_with_honest_explanation(self):
        app = self.app
        self.state()
        app.game.board[2][3] = 'X'
        app._handle_status({'state': 'reconnecting'})
        app.client.connected = True
        app._handle_status({'state': 'connected'})
        self.state(-1)
        self.assertEqual(app.page, 'rooms')
        text = app.room_notice.cget('text')
        self.assertIn('may have restarted', text)
        self.assertIn('Choose a room', text)
        self.assertIsNone(app.current_room)
        self.assertTrue(all(cell is None for row in app.game.board for cell in row))
        app._handle_frame(ServerEvent('state', 5, {
            'room_id': -1, 'room_name': 'GENERAL', 'self_ready': False,
            'opponent_login': '', 'opponent_ready': False,
            'opponent_status': 'NONE', 'phase': 'WAITING',
        }))
        self.assertEqual(app.room_notice.cget('text'), text, 'A duplicate STATE must not erase the explanation')
        app.rooms = ()
        app._next_room_request = 0
        app._request_rooms()
        self.assertEqual(app.room_notice.cget('text'), '')

    def test_normal_result_and_first_login_are_not_reported_as_lost_sessions(self):
        app = self.app
        app.client.connected = True
        app._handle_status({'state': 'connected'})
        self.state(-1)
        self.assertNotIn('restarted', app._notice_text())
        self.state()
        app._handle_status({'state': 'reconnecting'})
        app._handle_frame(ServerEvent('end', 5, {'symbol': 'X', 'result': 'WIN'}))
        app._handle_status({'state': 'connected'})
        self.state(-1)
        self.assertNotIn('restarted', app._notice_text())

    def test_request_timeout_unlocks_controls_and_reports_no_response(self):
        app = self.app
        app.client.connected = True
        app._handle_status({'state': 'connected'})
        app.pending_action = 'join:Lobby1'
        app.pending_join = 'Lobby1'
        app._handle_status({'state': 'reconnecting', 'reason': 'request_timeout'})
        self.assertIsNone(app.pending_action)
        self.assertIsNone(app.pending_join)
        self.assertIn('did not respond', app.notice)
        self.state()
        app._handle_status({'state': 'reconnecting', 'reason': 'request_timeout'})
        self.assertIn('did not respond', app.opponent_status.cget('text'))

    def test_interrupted_restore_reconnect_accepts_pending_end(self):
        app = self.app
        app.client.connected = True
        self.state()
        app._handle_frame(ServerEvent('restore', 5, {'symbol': 'X'}))
        app._handle_frame(ServerEvent('update', 5, {'row': 0, 'column': 0, 'symbol': 'X'}))
        # Connection drops before TURN arrives, then reconnects to a retained END;WIN.
        app._handle_status({'state': 'reconnecting'})
        app._handle_status({'state': 'connected'})
        app._handle_frame(ServerEvent('end', 5, {'symbol': 'O', 'result': 'WIN'}))
        self.state(-1)
        self.assertEqual(app.connection_state, 'connected')
        self.assertIsNone(app.current_room)
        self.assertIsNotNone(app._result_board)
        app._finish_result_view()
        self.assertEqual(app.page, 'rooms')


if __name__ == '__main__':
    unittest.main()
