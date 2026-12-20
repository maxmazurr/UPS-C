"""Trust-boundary checks through a real local TCP socket."""
import pathlib
import socket
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from client.network import NetworkClient
from client.protocol import encode_frame


class TransportTests(unittest.TestCase):
    def test_first_connection_timeout_has_unavailable_reason(self):
        client = NetworkClient('127.0.0.1', 5000)
        with patch('client.network.socket.create_connection', side_effect=OSError('refused')), \
                patch('client.network.time.monotonic', side_effect=[0, 61]):
            client._run()
        self.assertEqual(client.drain_events()[-1].data.get('reason'), 'server_unavailable')

    def test_authenticated_connection_timeout_has_recovery_reason(self):
        client = NetworkClient('127.0.0.1', 5000)
        client._guest = True
        peer = Mock()
        peer.recv.side_effect = [encode_frame(7, '1;GUEST_OK') + b'\n', b'']
        clock = [0]
        post = client._post

        def record(kind, **data):
            result = post(kind, **data)
            if data.get('state') == 'reconnecting':
                clock[0] = 100
            return result

        with patch('client.network.socket.create_connection', side_effect=[peer, OSError('refused')]), \
                patch('client.network.select.select', return_value=([peer], [], [])), \
                patch('client.network.time.monotonic', side_effect=lambda: clock[0]), \
                patch.object(client._stop, 'wait', return_value=False), \
                patch.object(client, '_post', side_effect=record):
            client._run()
        statuses = [event.data for event in client.drain_events() if event.kind == 'status']
        self.assertEqual([item['state'] for item in statuses], ['connected', 'reconnecting', 'manual'])
        self.assertEqual(statuses[-1].get('reason'), 'recovery_expired')

    def test_guest_retries_same_key_after_lost_reply_and_busy_old_transport(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(5)
        errors, requests = [], []
        key = 'a' * 64

        def serve():
            try:
                for reply in (None, "0;SESSION_IN_USE", "1;GUEST_OK"):
                    with listener.accept()[0] as peer:
                        peer.settimeout(4)
                        packet = b''
                        expected = encode_frame(7, f'Alice;{key}')
                        while len(packet) < len(expected):
                            chunk = peer.recv(4096)
                            if not chunk:
                                raise AssertionError('Guest request was incomplete')
                            packet += chunk
                        requests.append(packet)
                        if reply is not None:
                            peer.sendall(encode_frame(7, reply) + b'\n')
                        if reply == '1;GUEST_OK':
                            peer.recv(4096)
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        client = NetworkClient('127.0.0.1', listener.getsockname()[1])
        events = []
        try:
            self.assertTrue(client.start_guest('Alice', key))
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline:
                events.extend(client.drain_events())
                if client.connected:
                    break
                time.sleep(.01)
            self.assertTrue(client.connected, events)
            self.assertEqual(requests, [encode_frame(7, f'Alice;{key}')] * 3)
        finally:
            client.close()
            thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])

    def test_reconnect_retries_while_server_still_retains_old_transport(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(5)
        port = listener.getsockname()[1]
        errors = []

        def serve():
            try:
                for payload in ("1;LOGIN_OK", "0;USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT", "1;LOGIN_OK"):
                    with listener.accept()[0] as peer:
                        peer.settimeout(4)
                        peer.recv(4096)
                        peer.sendall(encode_frame(1, payload) + b"\n")
                        if payload == "1;LOGIN_OK" and restored.is_set():
                            peer.recv(4096)
                        if payload.startswith("0;"):
                            restored.set()
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        restored = threading.Event()
        thread = threading.Thread(target=serve)
        thread.start()
        client = NetworkClient("127.0.0.1", port)
        events = []
        try:
            client.start("tester", "test-only")
            deadline = time.monotonic() + 7
            while time.monotonic() < deadline:
                events.extend(client.drain_events())
                if any(e.kind == "status" and (e.data.get("restored") or e.data["state"] == "auth_error")
                       for e in events):
                    break
                time.sleep(.01)
            self.assertTrue(any(e.kind == "status" and e.data.get("restored") for e in events), events)
        finally:
            client.close()
            thread.join(6)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])

    def response(self, payload, fragmented=False):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(3)
        errors = []

        def serve():
            try:
                with listener.accept()[0] as peer:
                    peer.settimeout(3)
                    request = b""
                    while len(request) < 11 or len(request) < 11 + int(request[7:11]):
                        request += peer.recv(4096)
                    if fragmented:
                        for byte in payload:
                            peer.sendall(bytes([byte]))
                    else:
                        peer.sendall(payload)
                    while peer.recv(4096):
                        pass
            except (ConnectionResetError, ConnectionAbortedError):
                pass
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        client = NetworkClient("127.0.0.1", listener.getsockname()[1])
        events = []
        try:
            client.start("tester", "test-only")
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                events.extend(client.drain_events())
                if any(e.kind == "status" and e.data["state"] in
                       ("connected", "manual", "auth_error") for e in events):
                    break
                time.sleep(.01)
            return events
        finally:
            client.close()
            thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])

    def test_bad_magic_stops_with_manual_reconnect(self):
        events = self.response(b"WRONG0100091;LOGIN_OK\n")
        self.assertTrue(any(e.kind == "error" for e in events))
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "manual" for e in events))

    def test_fragmented_authentication(self):
        events = self.response(encode_frame(1, "1;LOGIN_OK") + b"\n", fragmented=True)
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "connected" for e in events))

    def test_wrong_opcode_before_login_stops_connection(self):
        events = self.response(encode_frame(6, "1;PONG") + b"\n")
        self.assertTrue(any(e.kind == "error" for e in events))
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "manual" for e in events))

    def test_unexpected_success_does_not_authenticate(self):
        events = self.response(encode_frame(1, "1;READY_OK") + b"\n")
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "auth_error" for e in events))
        self.assertFalse(any(e.kind == "status" and e.data["state"] == "connected" for e in events))

    def test_missing_account_stops_instead_of_retrying_credentials(self):
        events = self.response(encode_frame(1, "0;USER_NOT_FOUND") + b"\n")
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "auth_error" for e in events))
        self.assertFalse(any(e.kind == "status" and e.data["state"] == "connected" for e in events))

    def test_first_login_does_not_retry_an_account_used_elsewhere(self):
        events = self.response(encode_frame(1, "0;USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT") + b"\n")
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "auth_error" for e in events))

    def test_queued_command_wakes_worker_without_select_timeout_delay(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(3)
        received = []
        ready = threading.Event()
        errors = []

        def serve():
            try:
                with listener.accept()[0] as peer:
                    peer.settimeout(3)
                    peer.recv(4096)
                    peer.sendall(encode_frame(7, "1;GUEST_OK") + b"\n")
                    ready.wait(2)
                    data = peer.recv(4096)
                    received.append((time.monotonic(), data))
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        client = NetworkClient("127.0.0.1", listener.getsockname()[1])
        try:
            self.assertTrue(client.start_guest("Alice", "b" * 64))
            deadline = time.monotonic() + 3
            while not client.connected and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertTrue(client.connected)
            time.sleep(0.05)  # Let worker enter select() sleep
            ready.set()
            sent_at = time.monotonic()
            self.assertTrue(client.move(4, 5))
            thread.join(2)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0][1], encode_frame(5, "MOVE;4;5"))
            self.assertLess(received[0][0] - sent_at, 0.12, "Command waited on select timeout instead of waking")
        finally:
            client.close()
            thread.join(2)

    def test_delayed_reconnect_reply_past_60s_stops_as_manual(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(5)
        port = listener.getsockname()[1]
        second_connected = threading.Event()
        release_reply = threading.Event()
        errors = []
        key = "c" * 64

        def serve():
            try:
                with listener.accept()[0] as first:
                    first.settimeout(4)
                    first.recv(4096)
                    first.sendall(encode_frame(7, "1;GUEST_OK") + b"\n")
                # Close immediately to trigger automatic reconnection.
                with listener.accept()[0] as second:
                    second.settimeout(4)
                    second.recv(4096)
                    second_connected.set()
                    release_reply.wait(3)
                    try:
                        second.sendall(encode_frame(7, "1;GUEST_OK") + b"\n")
                    except OSError:
                        pass
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        real_monotonic = time.monotonic
        offset = [0.0]

        def shifted_monotonic():
            return real_monotonic() + offset[0]

        client = NetworkClient("127.0.0.1", port)
        try:
            with patch("client.network.time.monotonic", side_effect=shifted_monotonic):
                self.assertTrue(client.start_guest("Alice", key))
                # Wait until the reconnect socket is open and waiting for GUEST_OK,
                # then jump the clock past the 60 s reconnect limit before replying.
                self.assertTrue(second_connected.wait(4))
                offset[0] = 61.0
                time.sleep(0.05)
                release_reply.set()
                deadline = real_monotonic() + 4
                events = []
                while real_monotonic() < deadline:
                    events.extend(client.drain_events())
                    if any(e.kind == "status" and e.data.get("state") == "manual" for e in events):
                        break
                    time.sleep(0.01)
                statuses = [e.data for e in events if e.kind == "status"]
                self.assertFalse(any(s.get("restored") for s in statuses), statuses)
                self.assertTrue(any(s.get("state") == "manual" and s.get("reason") == "recovery_expired"
                                    for s in statuses), statuses)
        finally:
            release_reply.set()
            client.close()
            thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])

    def test_three_unrecognized_server_events_disconnect_as_protocol_error(self):
        for junk_frames in (
            [encode_frame(99, "FOO") + b"\n"] * 3,
            [encode_frame(5, "UNKNOWN_SUBTYPE;1") + b"\n"] * 3,
            [encode_frame(5, "1;BOGUS_ACK_CODE") + b"\n"] * 3,
        ):
            with self.subTest(sample=junk_frames[0]):
                listener = socket.socket()
                listener.bind(("127.0.0.1", 0))
                listener.listen()
                listener.settimeout(4)
                errors = []

                def serve():
                    try:
                        with listener.accept()[0] as peer:
                            peer.settimeout(4)
                            peer.recv(4096)
                            peer.sendall(encode_frame(7, "1;GUEST_OK") + b"\n" + b"".join(junk_frames))
                            while peer.recv(4096):
                                pass
                    except (ConnectionResetError, ConnectionAbortedError):
                        pass
                    except Exception as exc:
                        errors.append(exc)
                    finally:
                        listener.close()

                thread = threading.Thread(target=serve)
                thread.start()
                client = NetworkClient("127.0.0.1", listener.getsockname()[1])
                events = []
                try:
                    self.assertTrue(client.start_guest("Alice", "d" * 64))
                    deadline = time.monotonic() + 4
                    while time.monotonic() < deadline:
                        events.extend(client.drain_events())
                        if any(e.kind == "status" and e.data.get("state") == "manual" for e in events):
                            break
                        time.sleep(0.01)
                    self.assertTrue(any(e.kind == "error" and "unrecognized" in str(e.data.get("message", ""))
                                        for e in events), events)
                    self.assertTrue(any(e.kind == "status" and e.data.get("state") == "manual"
                                        and e.data.get("reason") == "protocol_error"
                                        for e in events), events)
                finally:
                    client.close()
                    thread.join(4)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(errors, [])

    def test_unanswered_request_triggers_request_timeout_even_with_pongs(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(5)
        port = listener.getsockname()[1]
        request_seen = threading.Event()
        errors = []

        def serve():
            try:
                with listener.accept()[0] as peer:
                    peer.settimeout(4)
                    peer.recv(4096)
                    peer.sendall(encode_frame(7, "1;GUEST_OK") + b"\n")
                    data = peer.recv(4096)
                    if b"Lobby1" in data:
                        request_seen.set()
                    # Reply only with PONG (never JOIN_OK) to verify per-request timeout.
                    peer.sendall(encode_frame(6, "1;PONG") + b"\n")
                    try:
                        while peer.recv(4096):
                            pass
                    except OSError:
                        pass
            except Exception as exc:
                errors.append(exc)
            finally:
                listener.close()

        thread = threading.Thread(target=serve)
        thread.start()
        client = NetworkClient("127.0.0.1", port)
        events = []
        try:
            with patch("client.network.REQUEST_TIMEOUT_SECONDS", 0.25):
                self.assertTrue(client.start_guest("Alice", "e" * 64))
                deadline = time.monotonic() + 3
                while not client.connected and time.monotonic() < deadline:
                    events.extend(client.drain_events())
                    time.sleep(0.01)
                self.assertTrue(client.connected)
                self.assertTrue(client.join_room("Lobby1"))
                self.assertTrue(request_seen.wait(3))
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    events.extend(client.drain_events())
                    if any(e.kind == "status" and e.data.get("state") == "reconnecting"
                           and e.data.get("reason") == "request_timeout" for e in events):
                        break
                    time.sleep(0.01)
                self.assertTrue(any(e.kind == "status" and e.data.get("state") == "reconnecting"
                                    and e.data.get("reason") == "request_timeout"
                                    for e in events), events)
        finally:
            client.close()
            thread.join(4)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])

    def test_client_cli_help_exits_zero(self):
        root = pathlib.Path(__file__).resolve().parents[2]
        for args in ([sys.executable, "-m", "client.app", "--help"],
                     [sys.executable, str(root / "client" / "preview.py"), "--help"]):
            result = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, (args, result.stderr))
            self.assertIn("usage:", result.stdout.lower(), result.stdout)


if __name__ == "__main__":
    unittest.main()
