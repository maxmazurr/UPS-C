"""A failed accept() must not stop the server or disturb connected players.

Run against the accept_fault_server target (tests/accept_fault.c)."""
import os

from network_smoke import Peer, server


def transient_accept_error_keeps_serving():
    # Successful accepts: 1 = the startup probe, 2 = the player, 3 = fails once.
    with server(environment=dict(os.environ, FAIL_ACCEPT_CALL="3")) as (port, process):
        player = Peer(port)
        player.login("resident")
        player.request("03", "Lobby1", "1;JOIN_OK")
        unlucky = Peer(port)  # this connection is the one accept() reports as failed
        try:
            player.request("06", "PING", "1;PONG")
            assert process.poll() is None, "server exited after one accept() error"
            # New players are served again after the short accept pause.
            newcomer = Peer(port)
            try:
                newcomer.request("06", "PING", "1;PONG")
            finally:
                newcomer.close()
            player.request("04", "Lobby1", "1;LEAVE_OK")
        finally:
            unlucky.close()
            player.close()


if __name__ == "__main__":
    transient_accept_error_keeps_serving()
    print("PASS", transient_accept_error_keeps_serving.__name__, flush=True)
