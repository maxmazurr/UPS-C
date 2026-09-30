"""Optional InTCPtor scenarios. Usage: python3 intcptor_matrix.py SERVER LIBRARY."""
import concurrent.futures
import os
import pathlib
import sys
import time

from network_smoke import Peer, frame, server

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "client/tests"))
from integration import exercise_worker
from client.network import NetworkClient

library = pathlib.Path(sys.argv[2]).resolve(strict=True)
base = dict(Send__1B_Sends=0, Send__2B_Sends=0, Send__2_Separate_Sends=0,
            Send__2B_Sends_And_Second_Send=0, Recv__1B_Less=0,
            Recv__2B_Less=0, Recv__Half=0, Recv__2B=0,
            Send_Delay_Ms_Mean=1, Send_Delay_Ms_Sigma=.01,
            Drop_Connections=0, Log_Enabled=0)


def load_check(port):
    def worker(index):
        peer = Peer(port)
        peer.socket.settimeout(20)
        try:
            # Coalesced requests and tiny client reads test both stream directions.
            peer.read_chunk_size = 3
            peer.socket.sendall(frame("06", "PING") * 40)
            for _ in range(40):
                assert peer.receive() == "1;PONG"
        finally:
            peer.close()
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        list(pool.map(worker, range(16)))
    print("PASS: 16 concurrent connections, 640 coalesced PINGs, 3-byte reads", flush=True)


profiles = [
    ("one-byte", dict(Send__1B_Sends=1, Recv__Half=1)),
    ("two-byte", dict(Send__2B_Sends=1, Recv__1B_Less=1)),
    ("split-half", dict(Send__2_Separate_Sends=1, Recv__2B_Less=1,
                         Send_Delay_Ms_Mean=30, Send_Delay_Ms_Sigma=5)),
    ("prefix-two", dict(Send__2B_Sends_And_Second_Send=1, Recv__2B=1,
                         Send_Delay_Ms_Mean=30, Send_Delay_Ms_Sigma=5)),
    ("mixed", dict(Send__1B_Sends=.1, Send__2B_Sends=.1,
                    Send__2_Separate_Sends=.3, Send__2B_Sends_And_Second_Send=.2,
                    Recv__1B_Less=.1, Recv__2B_Less=.1, Recv__Half=.3, Recv__2B=.2,
                    Send_Delay_Ms_Mean=2, Send_Delay_Ms_Sigma=.5)),
    ("default-delay", dict(Send__1B_Sends=.1, Send__2B_Sends=.1,
                    Send__2_Separate_Sends=.3, Send__2B_Sends_And_Second_Send=.2,
                    Recv__1B_Less=.1, Recv__2B_Less=.1, Recv__Half=.3, Recv__2B=.2,
                    Send_Delay_Ms_Mean=100, Send_Delay_Ms_Sigma=10)),
]
for name, options in profiles:
    if os.environ.get("INTCPTOR_PROFILE") not in (None, name):
        continue
    config = "".join(f"{key} {value}\n" for key, value in (base | options).items())
    started = time.monotonic()
    with server(environment=dict(os.environ, LD_PRELOAD=str(library)),
                extra_files={"intcptor_config.cfg": config}) as (port, process):
        maps = pathlib.Path(f"/proc/{process.pid}/maps").read_text()
        assert str(library) in maps, "Interceptor not loaded"
        if name == "default-delay":
            # Default per-chunk delays can exceed game UI deadlines; verify exact
            # stream ordering directly, with a deadline sized for this profile.
            peer = Peer(port)
            peer.socket.settimeout(45)
            try:
                for _ in range(20):
                    peer.request("06", "PING", "1;PONG")
            finally:
                peer.close()
            print("PASS: default 100ms/10ms jitter, 20 ordered responses", flush=True)
        else:
            exercise_worker(port)
        assert process.poll() is None
    if name in ("two-byte", "mixed"):
        # Separate lifetime: upstream does not purge delayed sends for closed fds.
        with server(environment=dict(os.environ, LD_PRELOAD=str(library)),
                    extra_files={"intcptor_config.cfg": config}) as (port, process):
            load_check(port)
            assert process.poll() is None
    print(f"PASS profile {name}: {time.monotonic() - started:.1f}s", flush=True)

# Exercise upstream's real random-close mode separately from fragmentation/load.
if os.environ.get("INTCPTOR_PROFILE") not in (None, "drops"):
    sys.exit(0)
drop_options = base | dict(Drop_Connections=1, Drop_Connection_Delay_Ms_Min=1000,
                           Drop_Connection_Delay_Ms_Max=1500)
config = "".join(f"{key} {value}\n" for key, value in drop_options.items())
with server(environment=dict(os.environ, LD_PRELOAD=str(library)),
            extra_files={"intcptor_config.cfg": config}) as (port, process):
    client = NetworkClient("127.0.0.1", port)
    restores = 0
    try:
        client.start("drop_test", "test-only", "Drop Test", True)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and restores < 2:
            for event in client.drain_events():
                assert event.kind != "error", event
                if event.kind == "status":
                    assert event.data["state"] not in ("auth_error", "manual"), event
                    restores += bool(event.data.get("restored"))
            assert process.poll() is None
            time.sleep(.02)
        assert restores >= 2, f"Only {restores} random-drop recoveries observed"
        print(f"PASS random drops: {restores} automatic reauthentications; server alive", flush=True)
    finally:
        client.close()
