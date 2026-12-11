"""Real Tk checks for player readiness, turn emphasis and one recovery card."""
import pathlib
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.app import TicTacToeApp
from client.protocol import ServerEvent


class PlayerCardChecks(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app = TicTacToeApp(pathlib.Path(self.directory.name) / 'session.json')
        if self.app._network_timer is not None:
            self.app.after_cancel(self.app._network_timer)
            self.app._network_timer = None
        self.app.client = Mock(connected=True, running=False)
        self.app.connection_state = 'connected'
        self.app.settings['name'] = 'Alice'
        self.app.game.opponent_login = 'Jamie'
        self.errors = []
        self.app.report_callback_exception = lambda *args: self.errors.append(str(args[1]))
        self.state()
        self.pump()

    def tearDown(self):
        for callback in self.app.tk.call('after', 'info'):
            self.app.after_cancel(callback)
        self.app._close()
        self.directory.cleanup()
        self.assertEqual(self.errors, [])

    def pump(self, seconds=.2):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.update()
            time.sleep(.01)

    def state(self, peer_ready=False):
        self.app._handle_frame(ServerEvent('state', 5, {
            'room_id': 0, 'room_name': 'Quiet corner', 'self_ready': False,
            'opponent_login': 'Jamie', 'opponent_ready': peer_ready,
            'opponent_status': 'ONLINE', 'phase': 'WAITING',
        }))

    def start(self):
        self.app._handle_frame(ServerEvent('start', 5, {'symbol': 'X'}))
        self.app._handle_frame(ServerEvent('turn', 5, {'symbol': 'X'}))
        self.pump()

    def test_names_and_ready_badges_follow_acknowledged_state(self):
        app = self.app
        self.assertEqual([w.cget('text') for w in app.player_names], ['You · Alice', 'Jamie'])
        self.assertEqual([w.cget('text') for w in app.player_states], ['Not ready', 'Not ready'])
        self.assertTrue(all(w.winfo_ismapped() for w in app.player_cards))
        self.assertEqual(app.ready_button.cget('text'), 'Ready to play')
        app.ready_button.invoke()
        self.assertEqual(app.player_states[0].cget('text'), 'Not ready', 'Do not claim readiness before ACK')
        app._handle_frame(ServerEvent('ack', 6, {'success': True, 'message': 'READY_OK'}))
        self.assertEqual(app.player_states[0].cget('text'), 'Ready')
        self.assertEqual(app.ready_button.cget('state'), 'disabled')
        self.state(peer_ready=True)
        self.assertEqual(app.player_states[1].cget('text'), 'Ready')
        self.assertFalse(any(w.lifted for w in app.player_cards))

    def test_opponent_leaving_a_waiting_room_keeps_you_in_it(self):
        app = self.app
        app.current_room = 'Quiet corner'
        app._handle_frame(ServerEvent('ack', 5, {'success': True, 'message': 'READY_OK'}))
        # The server keeps you in the room, now alone, with your readiness.
        app._handle_frame(ServerEvent('state', 5, {
            'room_id': 0, 'room_name': 'Quiet corner', 'self_ready': True,
            'opponent_login': '', 'opponent_ready': False,
            'opponent_status': 'NONE', 'phase': 'WAITING',
        }))
        self.pump()
        self.assertEqual(app.page, 'game')
        self.assertEqual(app.current_room, 'Quiet corner')
        self.assertEqual(app.player_names[1].cget('text'), 'Waiting for player')
        self.assertEqual(app.player_states[0].cget('text'), 'Ready')
        self.assertEqual(app.ready_button.cget('text'), 'Ready · waiting')
        self.assertEqual(app.leave_button.cget('state'), 'normal')

    def test_only_current_player_lifts_and_reuses_static_paper(self):
        app = self.app
        self.start()
        self.assertEqual([w.lifted for w in app.player_cards], [True, False])
        self.assertEqual(app.player_marks[0].cget('text_color'), '#A33F36')
        first = app.player_cards[0]._paper_photo
        self.pump(.3)
        self.assertIs(app.player_cards[0]._paper_photo, first)
        app._handle_frame(ServerEvent('update', 5, {'row': 0, 'column': 0, 'symbol': 'X'}))
        app._handle_frame(ServerEvent('turn', 5, {'symbol': 'O'}))
        self.pump()
        self.assertEqual([w.lifted for w in app.player_cards], [False, True])
        self.assertEqual(app.player_states[1].cget('text'), 'Their turn')
        app._handle_frame(ServerEvent('update', 5, {'row': 1, 'column': 0, 'symbol': 'O'}))
        app._handle_frame(ServerEvent('turn', 5, {'symbol': 'X'}))
        self.pump()
        self.assertIs(app.player_cards[0]._paper_photo, first)

    def test_recovery_has_one_message_and_reconnect_keeps_the_game_page(self):
        app = self.app
        self.start()
        app.game.board[2][3] = 'X'
        app.client.connected = False
        app._handle_status({'state': 'reconnecting'})
        self.pump()
        self.assertEqual(app.game_status.cget('text'), 'Game paused')
        self.assertTrue(app.opponent_status.winfo_ismapped())
        self.assertFalse(app.connection_label.winfo_ismapped())
        self.assertFalse(app.game_notice.winfo_ismapped())
        self.assertFalse(app.reconnect_button.winfo_ismapped())
        self.assertFalse(any(w.lifted for w in app.player_cards))
        self.assertFalse(app.game.can_move(0, 0))
        app._handle_status({'state': 'manual', 'message': 'timed out'})
        self.pump()
        self.assertTrue(app.recovery_button.winfo_ismapped())
        self.assertIn('Reconnect', app.opponent_status.cget('text'))
        with patch.object(app, '_connect') as connect:
            app.recovery_button.invoke()
            connect.assert_called_once()
            self.assertEqual(app.page, 'game')
        self.assertEqual(app.game.board[2][3], 'X')
        app.client.connected = True
        app._handle_status({'state': 'connected'})
        self.pump()
        self.assertFalse(any(w.lifted for w in app.player_cards), 'Wait for the authoritative TURN')
        app._handle_frame(ServerEvent('turn', 5, {'symbol': 'O'}))
        self.pump()
        self.assertFalse(app.opponent_status.winfo_ismapped())
        self.assertTrue(app.connection_label.winfo_ismapped())
        self.assertEqual([w.lifted for w in app.player_cards], [False, True])


if __name__ == '__main__':
    unittest.main()
