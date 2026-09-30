"""Real BSD TCP regression checks; no packages or existing client required."""
import concurrent.futures
import contextlib
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time

BINARY = str(pathlib.Path(sys.argv[1]).resolve())


@contextlib.contextmanager
def server(*, environment=None, extra_files=None, settings=None, file_limit=None):
    with tempfile.TemporaryDirectory(prefix="ttt-network-") as directory:
        root = pathlib.Path(directory)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        config = dict(ip="127.0.0.1", port=port, lobbies_count=5, max_players=20)
        config.update(settings or {})
        (root / "config.txt").write_text("".join(f"{k}={v}\n" for k, v in config.items()))
        for name, contents in (extra_files or {}).items():
            (root / name).write_text(contents)
        def limit_files():
            import resource
            resource.setrlimit(resource.RLIMIT_NOFILE, (file_limit, file_limit))
        with (root / "console.log").open("w") as log:
            process = subprocess.Popen([BINARY], cwd=root, stdout=log, stderr=log, env=environment,
                                       preexec_fn=limit_files if file_limit is not None else None)
            try:
                for attempt in range(100):
                    assert process.poll() is None, "server exited at startup: " + (
                        root / "console.log").read_text(errors="replace")
                    try:
                        probe = socket.create_connection(("127.0.0.1", port), .1)
                        probe.close()
                        break
                    except OSError:
                        time.sleep(.02)
                else:
                    raise AssertionError("server did not listen")
                yield port, process
            finally:
                process.terminate()
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    raise AssertionError("server did not stop after SIGTERM")
                assert process.returncode == 0, f"server exited with {process.returncode}"
                diagnostics = (root / "console.log").read_text(errors="replace")
                assert "AddressSanitizer" not in diagnostics and "runtime error:" not in diagnostics, \
                    "sanitizer reported a server error"


def frame(opcode, payload=""):
    body = payload.encode()
    return b"HHTTT" + opcode.encode() + f"{len(body):04d}".encode() + body


class Peer:
    def __init__(self, port):
        self.socket = socket.create_connection(("127.0.0.1", port), 2)
        self.buffer = b""

    def close(self):
        self.socket.close()

    def send(self, opcode, payload=""):
        self.socket.sendall(frame(opcode, payload))

    def receive(self):
        while len(self.buffer) < 11:
            self.read()
        assert self.buffer[:5] == b"HHTTT", "corrupted output frame"
        size = 12 + int(self.buffer[7:11])  # server responses include trailing LF
        while len(self.buffer) < size:
            self.read()
        message, self.buffer = self.buffer[:size], self.buffer[size:]
        assert message[-1:] == b"\n", "bad output length/terminator"
        return message[11:-1].decode()

    def read(self):
        data = self.socket.recv(getattr(self, "read_chunk_size", 65536))
        assert data, "unexpected EOF"
        self.buffer += data

    def expect(self, text):
        for _ in range(2000):
            message = self.receive()
            if message == text:
                return
        raise AssertionError("missing response: " + text)

    def request(self, opcode, payload, expected):
        self.send(opcode, payload)
        self.expect(expected)

    def login(self, name, display=None):
        self.request("00", name + ";test-only;" + (display or name), "1;REGISTER_OK")
        self.request("01", name + ";test-only", "1;LOGIN_OK")


def slow_reader_does_not_block_others():
    with server() as (port, process):
        fast, slow, observer = Peer(port), Peer(port), Peer(port)
        fast.login("fast")
        slow.login("slow", "B" * 64)
        slow.request("03", "Lobby2", "1;JOIN_OK")
        observer.request("00", "observer;test-only;observer", "1;REGISTER_OK")
        slow.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        stop = threading.Event()

        def drain():
            fast.socket.settimeout(.1)
            while not stop.is_set():
                try:
                    if not fast.socket.recv(65536):
                        return
                except socket.timeout:
                    pass
                except OSError:
                    return

        reader = threading.Thread(target=drain)
        reader.start()
        try:
            # Flood replies only to the slow peer; lobby snapshots are now replaceable.
            slow.socket.sendall(frame("06", "PING") * 40000)
            time.sleep(1)
            # LOGIN requires the shared state lock in the old implementation.
            observer.request("01", "observer;test-only",
                             "1;LOGIN_OK")
            assert process.poll() is None
            slow.socket.settimeout(3)
            try:
                while slow.socket.recv(65536):
                    pass  # Mandatory replies still enforce the output memory cap.
            except ConnectionResetError:
                pass  # unread abusive input may make close send RST
        finally:
            stop.set()
            slow.close()
            reader.join(timeout=2)
            fast.close()
            observer.close()


def framing_game_and_reconnect():
    with server() as (port, process):
        a, b = Peer(port), Peer(port)
        for byte in frame("06", "PING"):
            a.socket.sendall(bytes([byte]))
        a.expect("1;PONG")
        a.socket.sendall(frame("06", "PING") * 100)
        for _ in range(100):
            a.expect("1;PONG")
        a.login("alpha")
        b.login("beta")
        for peer in (a, b):
            peer.request("03", "Lobby1", "1;JOIN_OK")
        for peer in (a, b):
            peer.request("05", "READY", "1;READY_OK")
        a.expect("START;X")
        b.expect("START;O")
        a.request("05", "MOVE;0;0", "1;MOVE_OK")
        a.close()
        b.expect("1;OPP_SHORT_LOSS")
        a = Peer(port)
        a.request("01", "alpha;test-only", "1;LOGIN_OK")
        a.expect("RESTORE;X")
        a.expect("UPDATE;0;0;X")
        a.expect("TURN;O")
        for peer, move in [(b, "1;0"), (a, "0;1"), (b, "1;1"), (a, "0;2"),
                           (b, "1;2"), (a, "0;3"), (b, "1;3"), (a, "0;4")]:
            peer.request("05", "MOVE;" + move, "1;MOVE_OK")
        b.expect("END;WIN;X")
        assert process.poll() is None
        a.close()
        b.close()


def connection_churn_and_bad_header():
    with server() as (port, process):
        def churn(_):
            for _ in range(100):
                with socket.create_connection(("127.0.0.1", port), 2) as peer:
                    peer.sendall(b"INVALID0000")
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
            list(workers.map(churn, range(8)))
        assert process.poll() is None, "server crashed during connection churn"
        good = Peer(port)
        good.request("06", "PING", "1;PONG")
        good.close()


def coalesced_half_close_and_partial_writes():
    with server() as (port, process):
        peer = Peer(port)
        peer.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
        peer.read_chunk_size = 37
        count = 3000
        peer.socket.sendall(frame("06", "PING") * count)
        peer.socket.shutdown(socket.SHUT_WR)
        time.sleep(.2)
        for _ in range(count):
            peer.expect("1;PONG")
        assert process.poll() is None, "server exited after TCP half-close"
        peer.close()


def malformed_header_and_graceful_stop():
    with server() as (port, process):
        bad = socket.create_connection(("127.0.0.1", port), 2)
        bad.sendall(b"HH\xffTT06000")
        bad.settimeout(2)
        assert bad.recv(16) == b"", "malformed high-byte header was not closed"
        bad.close()
        good = Peer(port)
        good.request("06", "PING", "1;PONG")
        good.close()
        tasks = pathlib.Path(f"/proc/{process.pid}/task")
        if tasks.exists():
            assert len(list(tasks.iterdir())) == 1, "server is not single-threaded"
        process.terminate()
        process.wait(timeout=3)
        assert process.returncode == 0, "SIGTERM did not produce a clean exit"


def half_closed_slow_reader_does_not_spin():
    with server() as (port, process):
        peer = Peer(port)
        try:
            peer.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            peer.socket.sendall(frame("06", "PING") * 12000)
            peer.socket.shutdown(socket.SHUT_WR)
            time.sleep(1)
            stat = pathlib.Path(f"/proc/{process.pid}/stat")
            if stat.exists():
                import os
                def cpu_ticks():
                    return sum(map(int, stat.read_text().split()[13:15]))
                before = cpu_ticks()
                time.sleep(.5)
                assert cpu_ticks() - before < os.sysconf("SC_CLK_TCK") * .2, \
                    "half-closed socket spins while waiting for a slow reader"
        finally:
            peer.close()


def file_descriptor_exhaustion():
    with server(settings=dict(max_players=64), file_limit=64) as (port, process):
        good = Peer(port)
        good.login("survivor")
        connections = []
        try:
            for _ in range(80):
                try:
                    connections.append(socket.create_connection(("127.0.0.1", port), .05))
                    time.sleep(.01)
                except socket.timeout:
                    continue
            assert len(list(pathlib.Path(f"/proc/{process.pid}/fd").iterdir())) == 64, \
                "test did not reach the descriptor limit"
            good.request("06", "PING", "1;PONG")
            assert process.poll() is None, "accept resource exhaustion stopped the server"
        finally:
            for connection in connections:
                connection.close()
        time.sleep(1.2)
        recovered = Peer(port)
        recovered.request("06", "PING", "1;PONG")
        recovered.close()
        good.close()


if __name__ == "__main__":
    for test in (slow_reader_does_not_block_others, framing_game_and_reconnect,
                 connection_churn_and_bad_header,
                 coalesced_half_close_and_partial_writes,
                 malformed_header_and_graceful_stop,
                 half_closed_slow_reader_does_not_spin, file_descriptor_exhaustion):
        test()
        print("PASS", test.__name__, flush=True)
