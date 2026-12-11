"""Real-clock (about 125 s) session expiry, paused reconnect and stale-socket checks."""
import socket
import pathlib
import struct
import time
from network_smoke import Peer, frame, server


class TrackedPeer(Peer):
    def __init__(self, port):
        super().__init__(port)
        self.events = []

    def receive(self):
        message = super().receive()
        self.events.append(message)
        return message


with server() as (port, process):
    peers = []

    def connect(name, register=False):
        peer = TrackedPeer(port)
        peers.append(peer)
        if register:
            peer.login(name)
        else:
            peer.request("01", name + ";test-only", "1;LOGIN_OK")
        return peer

    def pair(left, right, room):
        a, b = connect(left, True), connect(right, True)
        for peer in (a, b):
            peer.request("03", room, "1;JOIN_OK")
        for peer in (a, b):
            peer.request("05", "READY", "1;READY_OK")
        a.expect("START;X")
        b.expect("START;O")
        return a, b

    def reject_move(peer):
        peer.request("06", "PING", "1;PONG")
        peer.send("05", "MOVE;0;0")
        assert peer.receive().startswith("0;"), "move accepted during pause"

    try:
        a, b = pair("gap", "gap_opponent", "Lobby1")
        c, d = pair("expired", "expiry_opponent", "Lobby2")
        e, f = pair("silent", "silence_opponent", "Lobby3")
        g, h = pair("both_x", "both_o", "Lobby4")
        partial, anonymous = TrackedPeer(port), TrackedPeer(port)
        peers += [partial, anonymous]
        anonymous.request("00", "unused;test-only;unused", "1;REGISTER_OK")
        for i in range(71):  # fill remaining slots with accounts that never log in
            pending = TrackedPeer(port)
            pending.request("00", f"unused{i};test-only;unused", "1;REGISTER_OK")
            pending.close()
        full = TrackedPeer(port)
        full.request("00", "overflow;test-only;unused", "0;REGISTRATION_FULL")
        full.close()
        partial.socket.sendall(frame("06", "PING")[:-1])
        a.socket.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        a.close()  # RST, not just a graceful FIN
        c.close()
        g.close()
        h.close()
        b.expect("1;OPP_SHORT_LOSS")
        reject_move(b)
        started = time.monotonic()
        next_ping = started
        active = [b, d, f]  # e intentionally remains silent on its original socket
        restored_short = restored_long = False
        partial_closed = False
        while time.monotonic() - started < 123:
            now = time.monotonic()
            if now >= next_ping:
                for peer in active:
                    peer.request("06", "PING", "1;PONG")
                if now - started < 26:
                    anonymous.request("06", "PING", "1;PONG")
                next_ping = now + 5
            elapsed = now - started
            if elapsed >= 12 and not partial_closed:
                assert partial.socket.recv(1) == b"", "incomplete frame deadline not enforced"
                partial_closed = True
                print("PASS incomplete-frame timeout", flush=True)
            if elapsed >= 35 and not restored_short:
                assert anonymous.socket.recv(1) == b"", "PING bypassed authentication deadline"
                reclaimed = connect("unused", True)  # unused registration expired
                active.append(reclaimed)
                a = connect("gap")
                a.expect("RESTORE;X")
                a.expect("TURN;X")
                # The idle old socket must be detached and closed before restore.
                while e.socket.recv(65536):
                    pass
                f.request("06", "PING", "1;PONG")
                assert "1;OPP_SHORT_LOSS" in f.events
                e = connect("silent")
                e.expect("RESTORE;X")
                e.expect("TURN;X")
                g = connect("both_x")
                g.expect("RESTORE;X")
                g.expect("TURN;X")
                reject_move(g)  # opponent is still offline
                active += [a, e, g]
                restored_short = True
                print("PASS RST, idle socket invalidation, reconnect at 35 s, paused moves", flush=True)
            if elapsed >= 65 and not restored_long:
                d.request("06", "PING", "1;PONG")
                assert "RESULT;WIN;O;DISCONNECTED" in d.events, "60-second reconnect deadline missing"
                h = connect("both_o")
                h.expect("RESULT;WIN;X;DISCONNECTED")
                h.expect("STATE;-1;GENERAL;0;;0;NONE;WAITING")
                g.request("05", "MOVE;0;0", "0;LOBBY_NOT_FOUND")
                active.append(h)
                restored_long = True
                print("PASS match ends at 60 s; reconnect at 65 s receives retained result", flush=True)
            time.sleep(.1)
        d.request("06", "PING", "1;PONG")
        assert "RESULT;WIN;O;DISCONNECTED" in d.events
        assert "RESULT;CANCEL;INACTIVE;X" in b.events, "idle turn did not expire after resume"
        d.request("03", "Lobby2", "1;JOIN_OK")  # no retained old membership
        c = connect("expired")  # expired account starts a fresh session
        c.request("03", "Lobby2", "1;JOIN_OK")
        log_path = pathlib.Path(f"/proc/{process.pid}/cwd/server.log")
        expected_logs = ("GAME_RECONNECT_TIMEOUT",
                         "SESSION_EXPIRED user=expired",
                         "REGISTRATION_EXPIRED user=unused")
        deadline = time.monotonic() + 2
        while True:
            log = log_path.read_text()
            if all(event in log for event in expected_logs):
                break
            assert time.monotonic() < deadline, "timeout transitions missing from log"
            time.sleep(.02)
        assert process.poll() is None
        print("PASS final expiry at 120 s, room cleanup, fresh login", flush=True)
    finally:
        for peer in peers:
            peer.close()
