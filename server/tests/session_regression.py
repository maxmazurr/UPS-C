"""Game/session transitions exercised through the public TCP protocol."""
from network_smoke import Peer, server

GENERAL = "STATE;-1;GENERAL;0;;0;NONE;WAITING"


def join_and_start(a, b):
    for peer in (a, b):
        peer.request("03", "Lobby1", "1;JOIN_OK")
    for peer in (a, b):
        peer.request("05", "READY", "1;READY_OK")
    a.expect("START;X")
    b.expect("START;O")


def game_lifecycle():
    with server() as (port, _):
        a, b = Peer(port), Peer(port)
        a.login("alpha")
        a.expect(GENERAL)
        b.login("beta")
        join_and_start(a, b)
        a.request("05", "MOVE;0suffix;0", "0;INVALID_MESSAGE_FORMAT")
        a.request("05", "READY", "0;GAME_ALREADY_STARTED")
        a.request("05", "MOVE;0;0", "1;MOVE_OK")
        a.close()
        b.expect("1;OPP_SHORT_LOSS")
        b.request("05", "MOVE;1;0", "0;GAME_NOT_STARTED")
        a = Peer(port)
        a.request("01", "alpha;test-only", "1;LOGIN_OK")
        state = a.receive().split(";")
        assert state == ["STATE", "0", "Lobby1", "0", "beta", "0", "ONLINE", "ACTIVE"], state
        a.expect("RESTORE;X")
        a.expect("UPDATE;0;0;X")
        a.expect("TURN;O")
        for peer, move in ((b, "1;0"), (a, "0;1"), (b, "1;1"), (a, "0;2"),
                           (b, "1;2"), (a, "0;3"), (b, "1;3"), (a, "0;4")):
            peer.request("05", "MOVE;" + move, "1;MOVE_OK")
        b.expect("END;WIN;X")
        b.expect(GENERAL)
        # A's MOVE_OK follows END/STATE; request() consumed them already.
        join_and_start(a, b)
        crosses = [(r, c) for r in range(10) for c in range(10) if (r + 2 * c) % 4 < 2]
        noughts = [(r, c) for r in range(10) for c in range(10) if (r + 2 * c) % 4 >= 2]
        for x, o in zip(crosses, noughts):
            a.request("05", f"MOVE;{x[0]};{x[1]}", "1;MOVE_OK")
            b.request("05", f"MOVE;{o[0]};{o[1]}", "1;MOVE_OK")
        a.expect("END;DRAW")
        a.expect(GENERAL)
        join_and_start(a, b)
        a.request("04", "Lobby1", "1;LEAVE_OK")
        b.expect("END;WIN;O")
        b.expect(GENERAL)
        # Leaving a waiting room returns only the leaver; the other keeps waiting
        # with its readiness and moves to the first seat.
        for peer in (a, b):
            peer.request("03", "Lobby1", "1;JOIN_OK")
        b.request("05", "READY", "1;READY_OK")
        a.request("04", "Lobby1", "1;LEAVE_OK")
        b.expect("STATE;0;Lobby1;1;;0;NONE;WAITING")
        a.request("03", "Lobby1", "1;JOIN_OK")
        a.request("05", "READY", "1;READY_OK")
        b.expect("START;X")
        a.expect("START;O")
        for peer in (a, b):
            peer.close()


def identity_and_full_capacity_reconnect():
    with server(settings=dict(max_players=2)) as (port, _):
        a, b = Peer(port), Peer(port)
        a.login("alpha")
        b.login("beta")
        a.request("01", "beta;test-only", "0;USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT")
        a.request("03", "Lobby1", "1;JOIN_OK")
        b.request("03", "Lobby1", "1;JOIN_OK")
        a.request("05", "READY", "1;READY_OK")
        a.close()
        b.expect("1;OPP_SHORT_LOSS")
        a = Peer(port)
        a.request("01", "alpha;test-only", "1;LOGIN_OK")
        assert a.receive() == "STATE;0;Lobby1;1;beta;0;ONLINE;WAITING"
        b.request("05", "READY", "1;READY_OK")
        a.expect("START;X")
        b.expect("START;O")
        a.close()
        b.close()


def ready_before_opponent_joins():
    with server() as (port, _):
        a, b = Peer(port), Peer(port)
        a.login("first")
        b.login("second")
        a.request("03", "Lobby1", "1;JOIN_OK")
        a.request("05", "READY", "1;READY_OK")
        b.request("03", "Lobby1", "1;JOIN_OK")
        b.request("05", "READY", "1;READY_OK")
        a.expect("START;X")
        b.expect("START;O")
        a.request("05", "MOVE;9;9", "1;MOVE_OK")
        a.close()
        b.expect("1;OPP_SHORT_LOSS")
        a = Peer(port)
        a.request("01", "first;test-only", "1;LOGIN_OK")
        a.expect("RESTORE;X")
        a.expect("UPDATE;9;9;X")
        a.expect("TURN;O")
        b.request("05", "MOVE;10;0", "0;INVALID_MOVE")
        b.request("05", "MOVE;9;8", "1;MOVE_OK")
        a.close()
        b.close()


if __name__ == "__main__":
    for test in (game_lifecycle, identity_and_full_capacity_reconnect, ready_before_opponent_joins):
        test()
        print("PASS", test.__name__, flush=True)
