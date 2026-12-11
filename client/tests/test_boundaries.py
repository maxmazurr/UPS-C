"""Limits and malformed server input not covered by normal game scenarios."""
import unittest

from client.network import NetworkClient
from client.protocol import (Frame, FrameDecoder, ProtocolError, encode_frame,
                             parse_room_list, parse_server_frame, validate_field)


class BoundaryTests(unittest.TestCase):
    def test_account_fields_accept_limits_and_reject_bad_bytes(self):
        for limit in (32, 64, 128):
            self.assertEqual(validate_field('x' * limit, limit), 'x' * limit)
            for value in ('', 'x' * (limit + 1), ' name', 'name ', 'a;b', 'a[b',
                          'a]b', 'a,b', 'a\x00b', 'a\x7fb', 'имя', None):
                with self.subTest(limit=limit, value=value), self.assertRaises(ValueError):
                    validate_field(value, limit)

    def test_encoder_rejects_invalid_types_and_oversized_payload(self):
        for opcode, body in ((True, ''), (-1, ''), (100, ''), ('1', ''), (1, None),
                             (1, 'я'), (1, '\n'), (1, 'x' * 10000)):
            with self.subTest(opcode=opcode), self.assertRaises(ValueError):
                encode_frame(opcode, body)
        body = 'x' * 9999
        self.assertEqual(FrameDecoder().feed(encode_frame(99, body) + b'\n'), [Frame(99, body)])

    def test_decoder_bounds_and_invalid_headers(self):
        for data in (b'x' * 65537, b'HHTTTx10000\n', b'HHTTT010001\x80\n',
                     b'HHTTT010001\x00\n', b'HHTTT010000X'):
            with self.subTest(data=data[:20]), self.assertRaises(ProtocolError):
                FrameDecoder().feed(data)
        with self.assertRaises(TypeError):
            FrameDecoder().feed('not bytes')

    def test_malformed_room_lists_are_rejected(self):
        for body in ('junk', 'LOBBY[', 'LOBBY[[x]', 'LOBBY[0;A;0/2;0]',
                     'LOBBY[0;A;bad;0;]', 'LOBBY[0;A;3/2;0;a,b,c]',
                     'LOBBY[0;A;0/2;9;]', 'LOBBY[0;A;1/2;0; bad]',
                     'LOBBY[0;A;0/2;0;]LOBBY[1;B;0/2;0;]',
                     ';'.join(f'LOBBY[{i};R{i};0/2;0;]' for i in range(33))):
            with self.subTest(body=body[:40]), self.assertRaises(ProtocolError):
                parse_room_list(f'1;MENU[{body}]')
        with self.assertRaises(ProtocolError):
            parse_room_list('wrong envelope')
        self.assertEqual(parse_room_list('1;MENU[NO_LOBBIES]'), ())

    def test_malformed_game_events_are_rejected(self):
        for payload in ('STATE;0', 'STATE;0;A;2;;0;NONE;WAITING',
                        'STATE;0;A;0;;0;INVALID;WAITING', 'STATE;0;A;0;;0;NONE;INVALID',
                        'STATE;-1;A;0;;0;NONE;WAITING', 'START;Z', 'RESTORE;', 'TURN;Z',
                        'UPDATE;0;0', 'UPDATE;0;0;Z', 'END;WIN;Z'):
            with self.subTest(payload=payload), self.assertRaises(ProtocolError):
                parse_server_frame(Frame(5, payload))
        self.assertEqual(parse_server_frame(Frame(5, 'END;DRAW')).data, {'result': 'DRAW'})
        for opcode, payload in ((99, 'FUTURE'), (5, 'FUTURE;x')):
            self.assertEqual(parse_server_frame(Frame(opcode, payload)).kind, 'unknown')

    def test_invalid_connection_parameters_and_moves(self):
        for host, port in (('', 5000), ('bad host', 5000), ('x'*254, 5000),
                           ('localhost', 0), ('localhost', 65536), ('localhost', True)):
            with self.subTest(host=host, port=port), self.assertRaises(ValueError):
                NetworkClient(host, port)
        client = NetworkClient('localhost', 5000)
        for row, col in ((-1, 0), (10, 0), (0, 10), (True, 0), (0, 1.0)):
            self.assertFalse(client.move(row, col))
        self.assertFalse(client.request_rooms())

    def test_queues_are_bounded_and_overflow_stops_connection(self):
        client = NetworkClient('localhost', 5000)
        client._set_connected(True)
        for _ in range(64):
            self.assertTrue(client.request_rooms())
        self.assertFalse(client.request_rooms())
        client._discard_commands()
        self.assertTrue(client.request_rooms())
        for _ in range(256):
            self.assertTrue(client._post('test'))
        self.assertFalse(client._post('overflow'))
        self.assertIsNotNone(client.fatal_error)
        self.assertFalse(client.connected)
        self.assertFalse(client.request_rooms())
        self.assertEqual(len(client.drain_events(1000)), 256)
        self.assertEqual(client.drain_events(), [])


if __name__ == '__main__':
    unittest.main()
