"""Optional: python3 intcptor_smoke.py SERVER /absolute/path/libintcptor-overrides.so."""
import os
import pathlib
import sys
from network_smoke import Peer, server

library = pathlib.Path(sys.argv[2]).resolve(strict=True)
config = """Send__1B_Sends 1
Send__2B_Sends 0
Send__2_Separate_Sends 0
Send__2B_Sends_And_Second_Send 0
Recv__1B_Less 0
Recv__2B_Less 0
Recv__Half 1
Recv__2B 0
Send_Delay_Ms_Mean 1
Send_Delay_Ms_Sigma 0.01
Drop_Connections 0
Log_Enabled 0
"""
# Upstream currently maps Recv__Half's branch to two-byte reads.
with server(environment=dict(os.environ, LD_PRELOAD=str(library)),
            extra_files={"intcptor_config.cfg": config}) as (port, process):
    a, b = Peer(port), Peer(port)
    for peer in (a, b):
        peer.socket.settimeout(15)
    a.login("alpha")
    b.login("beta")
    for peer in (a, b):
        peer.request("03", "Lobby1", "1;JOIN_OK")
    for peer in (a, b):
        peer.request("05", "READY", "1;READY_OK")
    a.expect("START;X")
    b.expect("START;O")
    for peer, move in ((a, "0;0"), (b, "1;0"), (a, "0;1"), (b, "1;1"), (a, "0;2"),
                       (b, "1;2"), (a, "0;3"), (b, "1;3"), (a, "0;4")):
        peer.request("05", "MOVE;" + move, "1;MOVE_OK")
    b.expect("END;WIN;X")
    # Drain the interceptor's asynchronous send queue before closing descriptors.
    for peer in (a, b):
        peer.request("06", "PING", "1;PONG")
    assert process.poll() is None
    a.close()
    b.close()
print("PASS InTCPtor: two-byte reads, one-byte sends with delay, complete game", flush=True)
