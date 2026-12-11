"""Reproduce lost REGISTER_OK on Linux: python3 registration_loss_probe.py SERVER.

This probe confirms a known failure and successful manual-login workaround.
It is not a passing regression assertion for automatic recovery.
"""
from pathlib import Path
import select
import socket
import sys
import threading
import time
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'server/tests')]
from network_smoke import server
from client.network import NetworkClient

stop = threading.Event()
errors = []
events = []
with server() as (port, process):
    listener = socket.socket()
    listener.bind(('127.0.0.1', 0))
    listener.listen()
    listener.settimeout(.2)

    def proxy():
        first = True
        try:
            while not stop.is_set():
                try:
                    front, _ = listener.accept()
                except socket.timeout:
                    continue
                with front, socket.create_connection(('127.0.0.1', port), 3) as back:
                    front.settimeout(3)
                    back.settimeout(3)
                    if first:
                        request = b''
                        while len(request) < 11 or len(request) < 11+int(request[7:11]):
                            request += front.recv(4096)
                        back.sendall(request)
                        answer = b''
                        while b'REGISTER_OK\n' not in answer:
                            answer += back.recv(4096)
                        first = False
                        continue  # Account exists; confirmation never reaches client.
                    while not stop.is_set():
                        readable, _, _ = select.select([front, back], [], [], .2)
                        ended = False
                        for source in readable:
                            data = source.recv(4096)
                            if not data:
                                ended = True
                                break
                            (back if source is front else front).sendall(data)
                        if ended:
                            break
        except Exception as exc:
            errors.append(str(exc))

    thread = threading.Thread(target=proxy)
    thread.start()
    client = NetworkClient('127.0.0.1', listener.getsockname()[1])
    recovered = NetworkClient('127.0.0.1', port)
    try:
        client.start('lost_registration', 'test-only', 'Lost reply', True)
        deadline = time.monotonic()+8
        while time.monotonic()<deadline:
            events.extend(client.drain_events())
            if any(e.kind=='status' and e.data['state']=='auth_error' for e in events):
                break
            time.sleep(.01)
        print('AFTER_LOST_REGISTER_OK', [(e.kind, str(e.data)) for e in events], flush=True)
        assert any(e.kind=='status' and e.data['state']=='auth_error' for e in events)
        recovered.start('lost_registration', 'test-only')
        deadline = time.monotonic()+3
        while not recovered.connected and time.monotonic()<deadline:
            time.sleep(.01)
        assert recovered.connected
        print('CONFIRMED: automatic registration retry fails USER_ALREADY_EXISTS; manual login succeeds', flush=True)
    finally:
        stop.set()
        client.close()
        recovered.close()
        thread.join(4)
        listener.close()
        for worker in (client, recovered):
            worker._thread.join(4)
        assert not thread.is_alive() and not errors, errors
