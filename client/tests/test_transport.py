"""Trust-boundary checks through a real local TCP socket."""
import socket
import threading
import time
import unittest

from client.network import NetworkClient
from client.protocol import encode_frame


class TransportTests(unittest.TestCase):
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

    def test_missing_account_stops_instead_of_retrying_credentials(self):
        events = self.response(encode_frame(1, "0;USER_NOT_FOUND") + b"\n")
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "auth_error" for e in events))
        self.assertFalse(any(e.kind == "status" and e.data["state"] == "connected" for e in events))

    def test_first_login_does_not_retry_an_account_used_elsewhere(self):
        events = self.response(encode_frame(1, "0;USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT") + b"\n")
        self.assertTrue(any(e.kind == "status" and e.data["state"] == "auth_error" for e in events))


if __name__ == "__main__":
    unittest.main()
