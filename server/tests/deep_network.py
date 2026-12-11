"""Deterministic adversarial TCP checks. Run with the server binary as argument.

Uses only local test servers and Python's standard library. No interception layer.
"""
import concurrent.futures
import os
import pathlib
import random
import signal
import socket
import struct
import time

from network_smoke import Peer, frame, server


def eof(peer):
    peer.socket.settimeout(2)
    try:
        assert peer.socket.recv(1) == b"", "malformed header stayed open"
    except ConnectionResetError:
        pass


def malformed_and_fragmented():
    rng = random.Random(7141)
    with server(settings=dict(max_players=64)) as (port, process):
        probe = Peer(port)
        try:
            # Reject an invalid byte as soon as it arrives, even in a short header.
            header = frame("06", "PING")[:11]
            cases = 0
            for position in range(11):
                for byte in (0, 10, 32, 47, 58, 127, 128, 255):
                    peer = Peer(port)
                    try:
                        peer.socket.sendall(header[:position] + bytes([byte]))
                        eof(peer)
                        cases += 1
                    finally:
                        peer.close()
            # Every request split, including zero-byte writes, must retain framing.
            packet = frame("06", "PING")
            for split in range(len(packet) + 1):
                probe.socket.sendall(packet[:split])
                probe.socket.sendall(packet[split:])
                probe.expect("1;PONG")
            # Thousands of independently selected fragment boundaries.
            data = packet * 2000
            offset = 0
            while offset < len(data):
                size = rng.randint(1, 43)
                probe.socket.sendall(data[offset:offset + size])
                offset += size
            for _ in range(2000):
                probe.expect("1;PONG")
            for opcode in range(8, 100):
                peer = Peer(port)
                try:
                    peer.request(f"{opcode:02}", "", "0;UNKNOWN_OPCODE")
                finally:
                    peer.close()

            def corrupt(index):
                local = random.Random(99000 + index)
                peer = Peer(port)
                try:
                    length = local.choice([0, 1, 32, 255, 9999])
                    body = bytes(local.randrange(256) for _ in range(length))
                    opcode = local.randrange(100)
                    # Structurally correct frames with arbitrary payload bytes.
                    packet = b"HHTTT" + f"{opcode:02}{length:04}".encode() + body
                    peer.socket.sendall(packet)
                    message = peer.receive()
                    assert message.startswith("0;"), (index, opcode, message)
                    peer.request("06", "PING", "1;PONG")
                finally:
                    peer.close()
            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                list(pool.map(corrupt, range(600)))
            probe.request("06", "PING", "1;PONG")
            assert process.poll() is None
            print(f"PASS malformed/fragmented: {cases} bad headers, 2016 PINGs, "
                  "93 unknown opcodes, 600 random payloads", flush=True)
        finally:
            probe.close()


def identity_and_error_budget():
    with server() as (port, _):
        peer = Peer(port)
        try:
            login, password, name = "u" * 32, "p" * 128, "n" * 64
            peer.request("00", f"{login};{password};{name}", "1;REGISTER_OK")
            peer.request("01", f"{login};{password}", "1;LOGIN_OK")
            peer.request("01", f"{login};wrong", "0;INVALID_CREDENTIALS")
            peer.request("01", f"{login};{password}", "1;LOGIN_OK")
            peer.request("03", "Lobby1", "1;JOIN_OK")
            peer.request("05", "MOVE;2147483648;0", "0;INVALID_MESSAGE_FORMAT")
            peer.request("06", "PING", "1;PONG")
            # Successful commands do not reset the accumulated rejection count.
            peer.socket.sendall(frame("05", "MOVE;-2147483648;0") + frame("06", "PING"))
            peer.expect("0;INVALID_MOVE")
            assert not peer.buffer
            eof(peer)
            recovered = Peer(port)
            try:
                recovered.request("01", f"{login};{password}", "1;LOGIN_OK")
                recovered.expect(f"STATE;0;Lobby1;0;;0;NONE;WAITING")
                recovered.request("06", "PING", "1;PONG")
            finally:
                recovered.close()
            print("PASS credential boundaries, cumulative rejection limit, pipelined close and reconnect", flush=True)
        finally:
            peer.close()


def pending_disconnect_blocks_move(opponent_first=True):
    with server() as (port, process):
        # The outcome must not depend on which socket the server examines first
        # in the poll batch; both connection orders are run.
        if opponent_first:
            opponent, player = Peer(port), Peer(port)
        else:
            player, opponent = Peer(port), Peer(port)
        try:
            player.login("moving_x")
            opponent.login("gone_o")
            player.request("03", "Lobby1", "1;JOIN_OK")
            opponent.request("03", "Lobby1", "1;JOIN_OK")
            for peer in (player, opponent):
                peer.request("05", "READY", "1;READY_OK")
            player.expect("START;X")
            opponent.expect("START;O")
            player.request("06", "PING", "1;PONG")
            os.kill(process.pid, signal.SIGSTOP)
            try:
                opponent.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                opponent.close()
                player.send("05", "MOVE;0;0")
                time.sleep(.05)  # both events pending before one poll dispatch
            finally:
                os.kill(process.pid, signal.SIGCONT)
            player.send("06", "PING")
            messages = []
            while True:
                message = player.receive()
                messages.append(message)
                if message == "1;PONG":
                    break
            assert "1;MOVE_OK" not in messages, messages
            assert "UPDATE;0;0;X" not in messages, messages
            assert "0;GAME_NOT_STARTED" in messages, messages
            if "1;OPP_SHORT_LOSS" not in messages:
                player.expect("1;OPP_SHORT_LOSS")
            recovered = Peer(port)
            try:
                recovered.request("01", "gone_o;test-only", "1;LOGIN_OK")
                recovered.expect("RESTORE;O")
                assert recovered.receive() == "TURN;X", "rejected move changed restored board"
                player.request("05", "MOVE;0;0", "1;MOVE_OK")
            finally:
                recovered.close()
            order = "opponent" if opponent_first else "mover"
            print(f"PASS detected disconnect rejects a move in the same poll batch ({order} connected first)",
                  flush=True)
        finally:
            player.close()
            opponent.close()


def pending_disconnect_blocks_move_mover_first():
    pending_disconnect_blocks_move(opponent_first=False)


def maximum_capacity():
    peers = []
    with server(settings=dict(max_players=1024, lobbies_count=32)) as (port, process):
        fd_directory = pathlib.Path(f"/proc/{process.pid}/fd")
        # The harness's startup probe may still be awaiting EOF cleanup.
        deadline = time.monotonic() + 3
        while True:
            try:
                targets = [path.readlink() for path in fd_directory.iterdir()]
                if sum(str(target).startswith("socket:") for target in targets) == 1:
                    break
            except FileNotFoundError:
                pass  # probe was closed between directory listing and readlink
            assert time.monotonic() < deadline, "startup probe did not close"
            time.sleep(.01)
        baseline_fds = len(targets)
        started = time.monotonic()
        next_keepalive = started + 5
        try:
            for i in range(1024):
                peer = Peer(port)
                peers.append(peer)
                peer.login(f"capacity{i}")
                if time.monotonic() >= next_keepalive:
                    for connected in peers:
                        connected.request("06", "PING", "1;PONG")
                    next_keepalive = time.monotonic() + 5
            extra = Peer(port)
            try:
                extra.request("00", "overflow;test-only;overflow", "1;REGISTER_OK")
                extra.request("01", "overflow;test-only", "0;SERVER_FULL")
            finally:
                extra.close()
            samples = []
            for _ in range(10):
                begin = time.monotonic()
                for peer in peers:
                    peer.socket.sendall(frame("06", "PING") * 10)
                for peer in peers:
                    for _ in range(10):
                        peer.expect("1;PONG")
                samples.append(time.monotonic() - begin)
            # A reconnect reuses the session even when all 1024 slots are occupied.
            for i in range(20):
                peers[i].socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                peers[i].close()
            time.sleep(.1)
            for i in range(20):
                peers[i] = Peer(port)
                peers[i].request("01", f"capacity{i};test-only", "1;LOGIN_OK")
            memory = pathlib.Path(f"/proc/{process.pid}/status").read_text()
            rss = next(line for line in memory.splitlines() if line.startswith("VmRSS:"))
            print(f"PASS capacity: 1024 logged-in clients, 102400 PINGs, 20 reconnects; "
                  f"worst 10240-reply batch {max(samples):.3f}s; {rss.strip()}", flush=True)
        finally:
            for peer in peers:
                peer.close()
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            fds = len(list(pathlib.Path(f"/proc/{process.pid}/fd").iterdir()))
            if fds == baseline_fds:
                break
            time.sleep(.02)
        assert fds == baseline_fds, (baseline_fds, fds)
        print("PASS descriptor count returned to startup baseline", flush=True)


def connection_cap_and_reuse():
    with server(settings=dict(max_players=2)) as (port, _):
        peers = []
        try:
            # Wait for the harness's startup probe to leave the connection table.
            time.sleep(.05)
            for _ in range(20):  # 2 * max_players + 16
                peer = Peer(port)
                peers.append(peer)
                peer.request("06", "PING", "1;PONG")
            for _ in range(4):
                excess = Peer(port)
                try:
                    eof(excess)
                finally:
                    excess.close()
            peers[0].request("06", "PING", "1;PONG")
            for peer in peers[16:]:
                peer.close()
            del peers[16:]
            time.sleep(.05)
            for _ in range(4):
                peer = Peer(port)
                peers.append(peer)
                peer.request("06", "PING", "1;PONG")
            print("PASS connection cap rejects excess peers and reuses released slots", flush=True)
        finally:
            for peer in peers:
                peer.close()


def concurrent_games_and_churn():
    with server(settings=dict(max_players=80, lobbies_count=32)) as (port, process):
        started = time.monotonic()

        def game_pair(index):
            left, right = Peer(port), Peer(port)
            try:
                left.login(f"pair{index}_x")
                right.login(f"pair{index}_o")
                left.socket.settimeout(10)
                right.socket.settimeout(10)
                for round_number in range(4):
                    for peer in (left, right):
                        peer.request("03", f"Lobby{index + 1}", "1;JOIN_OK")
                        peer.request("05", "READY", "1;READY_OK")
                    left.expect("START;X")
                    right.expect("START;O")
                    left.request("05", "MOVE;9;0", "1;MOVE_OK")
                    if round_number == 1:
                        left.close()
                        right.expect("1;OPP_SHORT_LOSS")
                        left = Peer(port)
                        left.socket.settimeout(10)
                        left.request("01", f"pair{index}_x;test-only", "1;LOGIN_OK")
                        left.expect("RESTORE;X")
                        left.expect("UPDATE;9;0;X")
                        left.expect("TURN;O")
                    for column in range(4):
                        right.request("05", f"MOVE;8;{column}", "1;MOVE_OK")
                        left.request("05", f"MOVE;9;{column + 1}", "1;MOVE_OK")
                    right.expect("END;WIN;X")
                    right.expect("STATE;-1;GENERAL;0;;0;NONE;WAITING")
                return 4
            finally:
                left.close()
                right.close()

        def churn(worker):
            for i in range(200):
                with socket.create_connection(("127.0.0.1", port), 5) as peer:
                    peer.sendall(b"HHTTT06x" if i % 2 else frame("06", "PING"))
                    if i % 3 == 0:
                        peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            return worker

        with concurrent.futures.ThreadPoolExecutor(max_workers=40) as pool:
            games = [pool.submit(game_pair, i) for i in range(32)]
            attackers = [pool.submit(churn, i) for i in range(8)]
            assert sum(result.result() for result in games) == 128
            for result in attackers:
                result.result()
        probe = Peer(port)
        try:
            probe.request("06", "PING", "1;PONG")
        finally:
            probe.close()
        assert process.poll() is None
        print(f"PASS 32 concurrent rooms, 128 completed games, 32 mid-game reconnects, "
              f"1600 churning peers ({time.monotonic() - started:.2f}s)", flush=True)


def stalled_output_and_trickled_input():
    with server() as (port, process):
        slow, partial, healthy = Peer(port), Peer(port), Peer(port)
        try:
            slow.login("blocked_reader")
            healthy.login("deadline_observer")
            slow.request("06", "PING", "1;PONG")
            remote_port = slow.socket.getsockname()[1]
            tcp = pathlib.Path(f"/proc/{process.pid}/net/tcp").read_text().splitlines()[1:]
            inode = next(line.split()[9] for line in tcp
                         if int(line.split()[1].split(":")[1], 16) == port
                         and int(line.split()[2].split(":")[1], 16) == remote_port)
            slow.socket.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)
            # 12000 replies are <256KiB: disconnect must be a deadline, not overflow.
            slow.socket.sendall(frame("06", "PING") * 12000)
            started = time.monotonic()
            partial.socket.sendall(b"HHTTT060100")
            partial_closed = False
            refreshed = False
            next_ping = 0
            while time.monotonic() - started < 33:
                elapsed = time.monotonic() - started
                if elapsed >= next_ping:
                    healthy.request("06", "PING", "1;PONG")
                    if elapsed < 8:
                        partial.socket.sendall(b"P")
                    next_ping = elapsed + 2
                if elapsed >= 12 and not partial_closed:
                    eof(partial)
                    partial_closed = True
                # Prevent the authenticated client's idle timeout from masking a
                # stalled-output deadline. Invalid requests do not refresh it.
                if elapsed >= 18 and not refreshed:
                    targets = [str(path.readlink()) for path in pathlib.Path(f"/proc/{process.pid}/fd").iterdir()]
                    assert f"socket:[{inode}]" in targets, "slow client disconnected before send deadline"
                    slow.send("06", "PING")
                    refreshed = True
                time.sleep(.2)
            # TCP may keep delivering already-buffered bytes after close. Inspect
            # fd ownership instead of letting our reads unblock a live server.
            targets = [str(path.readlink()) for path in pathlib.Path(f"/proc/{process.pid}/fd").iterdir()]
            assert f"socket:[{inode}]" not in targets, "stalled client still owned by server after 33s"
            assert process.poll() is None
            print("PASS 10s trickle deadline and 30s stalled-output deadline; healthy PING remained responsive", flush=True)
        finally:
            for peer in (slow, partial, healthy):
                peer.close()


if __name__ == "__main__":
    checks = (malformed_and_fragmented, identity_and_error_budget,
              pending_disconnect_blocks_move, pending_disconnect_blocks_move_mover_first,
              maximum_capacity, connection_cap_and_reuse,
              concurrent_games_and_churn, stalled_output_and_trickled_input)
    selected = os.environ.get("UPS_DEEP_CHECK")
    if selected and selected not in {check.__name__ for check in checks}:
        raise SystemExit("Unknown UPS_DEEP_CHECK: " + selected)
    for check in checks:
        if selected in (None, check.__name__):
            check()
