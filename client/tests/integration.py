"""Exercise the real client against the server (Linux, or Windows with WSL)."""
import contextlib
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from client.model import GameState
from client.protocol import FrameDecoder, encode_frame, parse_server_frame
from client.network import NetworkClient


def exercise_worker(port, host="127.0.0.1", disconnect=None):
    clients = [NetworkClient(host, port) for _ in range(2)]
    states = [GameState(), GameState()]
    history = [[], []]

    def pump_until(predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for index, client in enumerate(clients):
                for event in client.drain_events():
                    history[index].append(event)
                    assert event.kind != "error", event
                    if event.kind == "frame":
                        frame = event.data["event"]
                        if frame.kind == "ack" and not frame.data["success"]:
                            raise AssertionError(f"Client {index}: {frame.data['message']}")
                        states[index].apply(event.data["event"])
                assert client.fatal_error is None
            if predicate():
                return
            time.sleep(.02)
        statuses = [[e.data for e in events if e.kind == "status"][-5:] for events in history]
        raise AssertionError(f"Network worker condition timed out; statuses={statuses}")

    def acknowledged(index, message):
        return any(e.kind == "frame" and e.data["event"].kind == "ack"
                   and e.data["event"].data["message"] == message
                   for e in history[index])

    try:
        for index, client in enumerate(clients):
            assert client.start_guest(f"worker_{index}", f"{index + 1:064x}")
        pump_until(lambda: all(c.connected for c in clients)
                   and all(acknowledged(i, "GUEST_OK") for i in range(2)))
        for client in clients:
            assert client.request_rooms()
        pump_until(lambda: all(any(e.kind == "frame" and e.data["event"].kind == "room_list"
                                  for e in events) for events in history))
        for index, client in enumerate(clients):
            assert client.join_room("Lobby3")
            pump_until(lambda: acknowledged(index, "JOIN_OK"))
            states[index].enter_room("Lobby3")
            assert client.ready()
        pump_until(lambda: all(s.turn == "X" for s in states))
        assert clients[0].move(9, 9)
        pump_until(lambda: all(s.board[9][9] == "X" and s.turn == "O" for s in states))
        if disconnect is None:
            # Break only this test-owned connection; the worker reconnects itself.
            with clients[0]._lock:
                clients[0]._socket.shutdown(socket.SHUT_RDWR)
        else:
            disconnect()
        pump_until(lambda: any(e.kind == "status" and e.data.get("restored")
                              for e in history[0]), 25 if disconnect else 8)
        pump_until(lambda: states[0].board[9][9] == "X" and states[1].can_move(8, 9))
        # Finish this restore exchange before the separate cold-start check.
        # InTCPtor retains delayed sends by fd even after close; a replacement
        # transport must not inherit its old queued snapshot bytes.
        restored_at = next(i for i, event in enumerate(history[0])
                           if event.kind == "status" and event.data.get("restored"))
        pump_until(lambda: any(event.kind == "frame" and event.data["event"].kind == "room_list"
                               for event in history[0][restored_at + 1:]))
        barrier_at = len(history[0])
        assert clients[0]._send(6, "PING")
        pump_until(lambda: any(event.kind == "frame" and event.data["event"].kind == "ack"
                               and event.data["event"].data["message"] == "PONG"
                               for event in history[0][barrier_at:]))
        # A replacement worker has no in-memory auth history; the saved key suffices.
        clients[0].close()
        clients[0]._thread.join(4)
        assert not clients[0].running
        clients[0] = NetworkClient(host, port)
        states[0] = GameState()
        assert clients[0].start_guest("worker_0", f"{1:064x}")
        pump_until(lambda: states[0].board[9][9] == "X" and states[0].turn == "O")
        for index, row, column in ((1,8,9),(0,9,8),(1,8,8),(0,9,7),
                                   (1,8,7),(0,9,6),(1,8,6),(0,9,5)):
            assert clients[index].move(row, column)
            if column == 5:
                pump_until(lambda: all(s.result and s.room_name == "GENERAL" for s in states))
            else:
                symbol = "X" if index == 0 else "O"
                pump_until(lambda: all(s.board[row][column] == symbol for s in states))
        # Keep the connections alive long enough to exercise the worker's PING path.
        pump_until(lambda: all(acknowledged(i, "PONG") for i in range(2)), 8)
        print("PASS: guest workers, automatic/cold reconnect, restored board, full game and PING")
    finally:
        for client in clients:
            client.close()
        for client in clients:
            if client._thread:
                client._thread.join(4)
                assert not client._thread.is_alive(), "Network worker leaked"


class Peer:
    def __init__(self, port, host="127.0.0.1"):
        self.socket = socket.create_connection((host, port), 3)
        self.decoder = FrameDecoder()
        self.state = GameState()
        self.events = []

    def close(self):
        self.socket.close()

    def send(self, opcode, payload=""):
        self.socket.sendall(encode_frame(opcode, payload))

    def until(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            while self.events:
                event = self.events.pop(0)
                self.state.apply(event)
                if predicate(event):
                    return event
            data = self.socket.recv(4096)
            if not data:
                raise AssertionError("Unexpected server EOF")
            self.events.extend(parse_server_frame(f) for f in self.decoder.feed(data))
        raise AssertionError("Expected event did not arrive")

    def ack(self, message):
        return self.until(lambda e: e.kind == "ack" and e.data["message"] == message)

    def request(self, opcode, payload, message):
        self.send(opcode, payload)
        event = self.ack(message)
        assert event.data["success"], event


def exercise(port, host="127.0.0.1"):
    peers = []
    try:
        a, b = Peer(port, host), Peer(port, host)
        peers.extend((a, b))
        for peer, name in ((a, "python_a"), (b, "python_b")):
            peer.request(0, f"{name};test-only;{name}", "REGISTER_OK")
            peer.request(1, f"{name};test-only", "LOGIN_OK")
            peer.until(lambda e: e.kind == "state")
            peer.send(2)
            rooms = peer.until(lambda e: e.kind == "room_list").data["rooms"]
            assert len(rooms) == 5
            peer.request(3, "Lobby1", "JOIN_OK")
            peer.state.enter_room("Lobby1")
            peer.request(5, "READY", "READY_OK")
        for peer in (a, b):
            peer.until(lambda e: e.kind == "turn")
        assert a.state.can_move(9, 9) and not b.state.can_move(9, 9)
        a.state.set_pending_move(9, 9)
        assert not a.state.can_move(9, 8)
        a.request(5, "MOVE;9;9", "MOVE_OK")
        b.until(lambda e: e.kind == "turn")
        a.close()
        b.ack("OPP_SHORT_LOSS")
        assert b.state.phase == "PAUSED" and not b.state.can_move(8, 9)
        a = Peer(port, host)
        peers.append(a)
        a.request(1, "python_a;test-only", "LOGIN_OK")
        a.until(lambda e: e.kind == "turn")
        b.ack("OPP_BACK")
        assert a.state.board[9][9] == "X" and a.state.turn == "O"
        assert b.state.can_move(8, 9)
        for actor, row, col in ((b,8,9),(a,9,8),(b,8,8),(a,9,7),
                                (b,8,7),(a,9,6),(b,8,6),(a,9,5)):
            actor.request(5, f"MOVE;{row};{col}", "MOVE_OK")
        b.until(lambda e: e.kind == "state" and e.data["room_id"] == -1)
        for peer in (a, b):
            assert peer.state.result and peer.state.room_name == "GENERAL"
            assert not peer.state.can_move(0, 0)
            peer.request(3, "Lobby2", "JOIN_OK")
        a.request(4, "Lobby2", "LEAVE_OK")
        assert a.state.room_name == "GENERAL"
        # The player left alone keeps waiting in the room for a new opponent.
        b.until(lambda e: e.kind == "state" and e.data["room_name"] == "Lobby2"
                and e.data["opponent_login"] == "")
        assert b.state.room_name == "Lobby2" and b.state.phase == "WAITING"
        print("PASS: real server registration, rooms, early READY, edge moves, recovery, five and leave")
    finally:
        for peer in peers:
            peer.close()


@contextlib.contextmanager
def local_server(binary):
    with tempfile.TemporaryDirectory(prefix="five-client-test-") as directory:
        root = pathlib.Path(directory)
        with socket.socket() as probe:
            probe.bind(("0.0.0.0", 0))
            port = probe.getsockname()[1]
        (root / "config.txt").write_text(
            f"ip=0.0.0.0\nport={port}\nlobbies_count=5\nmax_players=20\n")
        with (root / "server.log").open("w") as log:
            process = subprocess.Popen([str(pathlib.Path(binary).resolve())],
                                       cwd=root, stdout=log, stderr=log)
            try:
                deadline = time.monotonic() + 10
                while True:
                    if process.poll() is not None:
                        raise RuntimeError("Test server exited during startup")
                    try:
                        with socket.create_connection(("127.0.0.1", port), .2):
                            break
                    except OSError:
                        if time.monotonic() > deadline:
                            raise RuntimeError("Test server did not listen")
                        time.sleep(.05)
                yield port
            finally:
                process.terminate()
                try:
                    process.wait(5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                if process.returncode != 0:
                    raise RuntimeError(f"Test server exited with {process.returncode}")


@contextlib.contextmanager
def test_server(binary):
    if sys.platform != "win32":
        with local_server(binary) as port:
            yield port
        return
    script = pathlib.Path(__file__).resolve()
    wsl_script = "/mnt/" + script.drive[0].lower() + script.as_posix()[2:]
    process = subprocess.Popen(
        ["wsl", "-d", "Ubuntu", "--exec", "python3", wsl_script, "--serve", binary],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        line = process.stdout.readline()
        if not line:
            raise RuntimeError(process.stderr.read())
        port = int(line)
        # Listening inside WSL does not mean Windows localhost forwarding is ready.
        deadline = time.monotonic() + 5
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port), .2):
                    break
            except (ConnectionRefusedError, TimeoutError) as error:
                if time.monotonic() >= deadline:
                    raise RuntimeError("WSL server did not become reachable from Windows") from error
                time.sleep(.05)
        yield port
    finally:
        process.stdin.close()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.returncode != 0:
            raise RuntimeError(process.stderr.read())


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--serve":
    with local_server(sys.argv[2]) as selected_port:
        print(selected_port, flush=True)
        sys.stdin.read()
elif __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python client/tests/integration.py /path/to/TicTacToeServer")
    with test_server(sys.argv[1]) as selected_port:
        exercise(selected_port)
        exercise_worker(selected_port)
