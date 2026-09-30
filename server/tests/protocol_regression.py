"""Strict field boundaries, bounded state and rejection without executing a pipeline."""
import pathlib
import subprocess
import tempfile
from network_smoke import BINARY, Peer, frame, server


def rejected_pipeline():
    with server() as (port, _):
        peer = Peer(port)
        peer.socket.sendall(frame("06", "PING;") * 3 + frame("06", "PING"))
        for _ in range(3):
            assert peer.receive() == "0;INVALID_PING_FORMAT"
        assert not peer.buffer and peer.socket.recv(1) == b"", "pipeline executed after final rejection"
        peer.close()


def fields_and_lengths():
    with server() as (port, _):
        for payload in ("user;pass;name;", "user;pass;", "user;pass;name,other",
                        "user;pass;name[other]", "user;pass;" + "x" * 65,
                        "x" * 33 + ";pass;name", "user;" + "x" * 129 + ";name",
                        " user;pass;name", "user;pass;name\n"):
            peer = Peer(port)
            peer.request("00", payload, "0;INVALID_MESSAGE_FORMAT")
            peer.close()
        peer = Peer(port)
        peer.login("x" * 32, "n" * 64)
        peer.request("02", "extra", "0;INVALID_MESSAGE_FORMAT")
        peer.send("02", "")
        assert peer.receive().startswith("1;MENU[")
        peer.close()


def configuration_bounds():
    with tempfile.TemporaryDirectory(prefix="ttt-config-") as directory:
        root = pathlib.Path(directory)
        for key, value in (("port", "1234junk"), ("lobbies_count", "33"),
                           ("max_players", "1025"), ("max_players", "999999999999999")):
            config = dict(ip="127.0.0.1", port="12345", lobbies_count="5", max_players="20")
            config[key] = value
            (root / "config.txt").write_text("".join(f"{k}={v}\n" for k, v in config.items()))
            result = subprocess.run([BINARY], cwd=root, capture_output=True, timeout=3)
            assert result.returncode == 1, (key, value, result.returncode)


def maximum_lobby_list():
    with server(settings=dict(lobbies_count=32, max_players=64)) as (port, _):
        peers = []
        try:
            for i in range(64):
                peer = Peer(port)
                peers.append(peer)
                peer.login(f"user{i}", "N" * 64)
                peer.request("03", f"Lobby{i // 2 + 1}", "1;JOIN_OK")
            last = peers[-1]
            last.request("06", "PING", "1;PONG")  # consume preceding broadcasts
            last.send("02", "")
            response = last.receive()
            assert len(response.encode()) <= 9999 and response.count("N" * 64) == 64
        finally:
            for peer in peers:
                peer.close()


def accounts_are_bounded():
    with server() as (port, _):
        for i in range(80):  # max(64, 4 * max_players)
            peer = Peer(port)
            peer.request("00", f"account{i};password;name", "1;REGISTER_OK")
            if i == 0:
                peer.request("00", "extra;password;name", "0;REGISTRATION_LIMIT_REACHED")
            peer.close()
        peer = Peer(port)
        peer.request("00", "overflow;password;name", "0;REGISTRATION_FULL")
        peer.request("01", "account0;password", "1;LOGIN_OK")
        peer.close()


if __name__ == "__main__":
    for test in (rejected_pipeline, fields_and_lengths, configuration_bounds,
                 maximum_lobby_list, accounts_are_bounded):
        test()
        print("PASS", test.__name__, flush=True)
