"""Regression scenarios from the four server audit findings (stdlib only)."""
import concurrent.futures
import socket
import threading
import time
from network_smoke import Peer, frame, server


def each_list_has_a_reply():
    with server() as (port, _):
        peer = Peer(port)
        try:
            peer.login("list_requests")
            peer.request("06", "PING", "1;PONG")
            peer.socket.sendall(frame("02") * 12 + frame("06", "PING"))
            replies = []
            while True:
                message = peer.receive()
                if message == "1;PONG":
                    break
                replies.append(message)
            assert len(replies) == 12 and all(message.startswith("1;MENU[") for message in replies), replies
            assert not peer.buffer
            peer.socket.settimeout(1)
            try:
                unexpected = peer.socket.recv(1)
            except socket.timeout:
                pass
            else:
                raise AssertionError(f"Idle server sent data or closed: {unexpected!r}")
        finally:
            peer.close()


def replies_before_bad_framing_are_delivered():
    with server() as (port, _):
        peer = Peer(port)
        try:
            # As nc/telnet send it: a valid request, then Enter in the same packet.
            peer.socket.sendall(frame("06", "PING") + b"\n")
            peer.expect("1;PONG")
            peer.socket.settimeout(2)
            try:
                assert peer.socket.recv(1) == b"", "connection stayed open after bad framing"
            except ConnectionResetError:
                pass
        finally:
            peer.close()


def room_events():
    with server() as (port, _):
        a, b, observer = Peer(port), Peer(port), Peer(port)
        try:
            for peer, name in ((a, "alpha"), (b, "beta"), (observer, "watcher")):
                peer.login(name)
            a.request("03", "Lobby1", "1;JOIN_OK")
            a.request("05", "READY", "1;READY_OK")
            b.request("03", "Lobby1", "1;JOIN_OK")
            b.expect("STATE;0;Lobby1;0;alpha;1;ONLINE;WAITING")
            a.expect("STATE;0;Lobby1;1;beta;0;ONLINE;WAITING")
            a.socket.sendall(frame("05", "READY") * 100)
            for _ in range(100):
                a.expect("1;READY_OK")
            b.request("06", "PING", "1;PONG")
            b.request("05", "READY", "1;READY_OK")
            a.expect("STATE;0;Lobby1;1;beta;1;ONLINE;WAITING")
            a.expect("START;X")
            b.expect("START;O")
            while "Lobby1;2/2;1;" not in observer.receive():
                pass  # no explicit refresh request: START must trigger a broadcast
        finally:
            for peer in (a, b, observer):
                peer.close()


def lobby_rate_limit():
    with server() as (port, _):
        peer, observer = Peer(port), Peer(port)
        try:
            peer.login("churn")
            peer.request("06", "PING", "1;PONG")
            peer.socket.sendall((frame("03", "Lobby1") + frame("04", "Lobby1")) * 30)
            limited = 0
            try:
                while True:
                    if peer.receive() == "0;RATE_LIMITED":
                        limited += 1
            except AssertionError as error:
                assert str(error) == "unexpected EOF", error
            assert limited == 3, limited
            observer.request("06", "PING", "1;PONG")
        finally:
            peer.close()
            observer.close()


def thirty_games_survive_room_churn():
    with server(settings=dict(lobbies_count=32, max_players=64)) as (port, _):
        peers, readers, errors = [], [], []
        stop = threading.Event()
        started = [threading.Event() for _ in range(60)]
        pong = [threading.Event() for _ in range(60)]

        def drain(index, peer):
            peer.socket.settimeout(.1)
            while not stop.is_set():
                try:
                    message = peer.receive()
                    if message.startswith("START;") and index < 60:
                        started[index].set()
                    if message == "1;PONG" and index < 60:
                        pong[index].set()
                except socket.timeout:
                    continue
                except (OSError, AssertionError) as error:
                    if index < 60 and not stop.is_set():
                        errors.append((index, str(error)))
                    return

        try:
            for i in range(64):
                peer = Peer(port)
                peers.append(peer)
                peer.login(f"user{i}", "N" * 64)
                if i < 60:
                    peer.request("03", f"Lobby{i // 2 + 1}", "1;JOIN_OK")
                reader = threading.Thread(target=drain, args=(i, peer))
                reader.start()
                readers.append(reader)
            for peer in peers[:60]:
                peer.send("05", "READY")
            assert all(event.wait(2) for event in started), "not all 30 games started"

            def churn(i):
                room = f"Lobby{31 + i % 2}"
                try:
                    peers[i].socket.sendall((frame("03", room) + frame("04", room)) * 300)
                except OSError:
                    pass  # flooding connections may be disconnected
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers:
                list(workers.map(churn, range(60, 64)))
            time.sleep(.5)
            for peer in peers[:60]:
                peer.send("06", "PING")
            assert all(event.wait(2) for event in pong), "healthy player lost PING response"
            assert not errors, errors
            # All 30 games must still accept a legal move, not only PING.
            stop.set()
            for reader in readers:
                reader.join(2)
            for i in range(0, 60, 2):
                peers[i].socket.settimeout(2)
                peers[i].request("05", "MOVE;9;9", "1;MOVE_OK")
        finally:
            stop.set()
            for peer in peers:
                peer.close()
            for reader in readers:
                reader.join(2)


if __name__ == "__main__":
    for test in (each_list_has_a_reply, replies_before_bad_framing_are_delivered, room_events,
                 lobby_rate_limit, thirty_games_survive_room_churn):
        test()
        print("PASS", test.__name__, flush=True)
