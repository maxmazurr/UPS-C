"""Logger sinks must not stall the server loop or leave a writer behind."""
import contextlib
import array
import fcntl
import os
import pathlib
import signal
import socket
import subprocess
import sys
import tempfile
import time
import termios
from network_smoke import Peer, frame

BINARY = str(pathlib.Path(sys.argv[1]).resolve())


def writer_pid(server_pid):
    children = pathlib.Path(f"/proc/{server_pid}/task/{server_pid}/children")
    for _ in range(100):
        if children.exists() and children.read_text().strip():
            return int(children.read_text().split()[0])
        time.sleep(.01)
    raise AssertionError("logger writer was not started")


def assert_gone(pid):
    for _ in range(100):
        if not pathlib.Path(f"/proc/{pid}").exists():
            return
        time.sleep(.01)
    raise AssertionError(f"logger writer {pid} was not reaped")


@contextlib.contextmanager
def running_server(directory, *, stdout, stderr=None, own_group=False):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    (directory / "config.txt").write_text(
        f"ip=127.0.0.1\nport={port}\nlobbies_count=1\nmax_players=2\n")
    process = subprocess.Popen([BINARY], cwd=directory, stdout=stdout,
                               stderr=stderr if stderr is not None else stdout,
                               start_new_session=own_group)
    peer = None
    try:
        for _ in range(200):
            assert process.poll() is None, "server exited during startup"
            try:
                peer = Peer(port)
                break
            except OSError:
                time.sleep(.01)
        assert peer is not None, "server did not listen"
        yield process, peer
    finally:
        if peer:
            peer.close()
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise AssertionError("server did not stop after SIGTERM")
        if process.stdout:
            process.stdout.close()


def undrained_console():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-console-") as temp:
        root = pathlib.Path(temp)
        with running_server(root, stdout=subprocess.PIPE) as (process, peer):
            child = writer_pid(process.pid)
            # Fill the helper's stdout pipe, then its bounded input queue.
            peer.login("logger")
            peer.request("03", "Lobby1", "1;JOIN_OK")
            peer.socket.sendall(frame("05", "READY") * 4000)
            time.sleep(.2)
            available = array.array("i", [0])
            fcntl.ioctl(process.stdout.fileno(), termios.FIONREAD, available, True)
            capacity = fcntl.fcntl(process.stdout.fileno(), fcntl.F_GETPIPE_SZ)
            assert available[0] > capacity - 1024, "test did not fill the console pipe"
            other = Peer(peer.socket.getpeername()[1])
            try:
                other.request("06", "PING", "1;PONG")
            finally:
                other.close()
            started = time.monotonic()
            process.terminate()
            process.wait(timeout=3)
            assert time.monotonic() - started < 3, "SIGTERM waited for blocked stdout"
            assert process.returncode == 0, process.returncode
            assert_gone(child)


def blocked_log_file():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-file-") as temp:
        root = pathlib.Path(temp)
        os.mkfifo(root / "server.log")
        with running_server(root, stdout=subprocess.DEVNULL) as (process, peer):
            child = writer_pid(process.pid)
            peer.request("06", "bad", "0;INVALID_PING_FORMAT")
            peer.request("06", "PING", "1;PONG")
            started = time.monotonic()
            process.terminate()
            process.wait(timeout=3)
            assert time.monotonic() - started < 3, "SIGTERM waited for blocked log open"
            assert process.returncode == 0, process.returncode
            assert_gone(child)


def parent_kill_removes_writer():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-parent-kill-") as temp:
        root = pathlib.Path(temp)
        os.mkfifo(root / "server.log")
        with running_server(root, stdout=subprocess.DEVNULL) as (process, _):
            child = writer_pid(process.pid)
            process.kill()
            process.wait(timeout=3)
            assert_gone(child)


def dead_writer_does_not_kill_server():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-dead-") as temp:
        with running_server(pathlib.Path(temp), stdout=subprocess.DEVNULL) as (process, peer):
            child = writer_pid(process.pid)
            os.kill(child, signal.SIGKILL)
            time.sleep(.1)
            peer.login("survivor")  # generates logs after the pipe reader died
            peer.request("06", "PING", "1;PONG")
            process.terminate()
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
            assert_gone(child)


def terminal_interrupt_keeps_final_records():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-interrupt-") as temp:
        root = pathlib.Path(temp)
        with running_server(root, stdout=subprocess.DEVNULL, own_group=True) as (process, peer):
            child = writer_pid(process.pid)
            peer.login("witness")
            peer.request("06", "PING", "1;PONG")
            # Ctrl-C in a terminal signals the whole foreground process group.
            os.killpg(process.pid, signal.SIGINT)
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
            assert_gone(child)
        log = (root / "server.log").read_text()
        assert "SHORT_LOSS user=witness" in log, "records written during shutdown were lost"
        assert log.rstrip().endswith("Server stopped"), "missing the final shutdown record"


def stop_by_name_keeps_final_records():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-pkill-") as temp:
        root = pathlib.Path(temp)
        with running_server(root, stdout=subprocess.DEVNULL) as (process, peer):
            child = writer_pid(process.pid)
            peer.login("witness")
            peer.request("06", "PING", "1;PONG")
            # `pkill TicTacToeServer` / `killall` also signal the log writer,
            # which carries the same name; it must still drain the last records.
            os.kill(child, signal.SIGTERM)
            os.kill(process.pid, signal.SIGTERM)
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
            assert_gone(child)
        log = (root / "server.log").read_text()
        assert "SHORT_LOSS user=witness" in log, "records written during shutdown were lost"
        assert log.rstrip().endswith("Server stopped"), "missing the final shutdown record"


def player_and_game_events():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-events-") as temp:
        root = pathlib.Path(temp)
        with running_server(root, stdout=subprocess.DEVNULL) as (process, player):
            opponent = Peer(player.socket.getpeername()[1])
            try:
                player.login("alpha")
                opponent.login("beta")
                for peer in (player, opponent):
                    peer.request("03", "Lobby1", "1;JOIN_OK")
                    peer.request("05", "READY", "1;READY_OK")
                player.expect("START;X")
                opponent.expect("START;O")
                opponent.close()
                player.expect("1;OPP_SHORT_LOSS")
                opponent = Peer(player.socket.getpeername()[1])
                opponent.request("01", "beta;test-only", "1;LOGIN_OK")
                opponent.expect("RESTORE;O")
                for column in range(4):
                    player.request("05", f"MOVE;0;{column}", "1;MOVE_OK")
                    opponent.request("05", f"MOVE;1;{column}", "1;MOVE_OK")
                player.request("05", "MOVE;0;4", "1;MOVE_OK")
                opponent.expect("END;WIN;X")
                player.request("05", "MOVE;-1;0", "0;INVALID_MOVE")
                process.terminate()
                process.wait(timeout=3)
                assert process.returncode == 0, process.returncode
            finally:
                opponent.close()
        log = (root / "server.log").read_text()
        for event in ("REGISTERED user=alpha", "LOGIN user=alpha", "JOIN user=alpha room=Lobby1",
                      "READY user=alpha room=Lobby1", "GAME_START user=alpha room=Lobby1",
                      "SHORT_LOSS user=beta room=Lobby1", "RECONNECTED user=beta room=Lobby1",
                      "GAME_WIN_X user=alpha room=Lobby1", "INVALID_MOVE"):
            assert event in log, f"Missing log event: {event}"
        assert "test-only" not in log, "password was logged"


def log_rotates_at_size_limit():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-rotate-") as temp:
        root = pathlib.Path(temp)
        log_path = root / "server.log"
        backup_path = root / "server.log.1"
        # Seed a regular file right below the 2 MiB limit so startup rotates it.
        log_path.write_bytes(b"X" * (2 * 1024 * 1024 - 8))
        with running_server(root, stdout=subprocess.DEVNULL) as (process, peer):
            peer.request("06", "PING", "1;PONG")
            process.terminate()
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
        assert backup_path.exists(), "server.log was not rotated to server.log.1"
        assert backup_path.stat().st_size == 2 * 1024 * 1024 - 8
        rotated = log_path.read_text()
        assert "Server started on 127.0.0.1:" in rotated, rotated
        assert rotated.rstrip().endswith("Server stopped"), rotated


def log_rotation_failure_preserves_existing_log():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-rotate-fail-") as temp:
        root = pathlib.Path(temp)
        log_path = root / "server.log"
        # Blocking directory forces rename("server.log", "server.log.1") to fail (EISDIR).
        (root / "server.log.1").mkdir()
        seed_size = 2 * 1024 * 1024 - 8
        log_path.write_bytes(b"X" * seed_size)
        with running_server(root, stdout=subprocess.DEVNULL) as (process, peer):
            peer.request("06", "PING", "1;PONG")
            process.terminate()
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
        data = log_path.read_bytes()
        assert len(data) > seed_size, f"existing log was truncated on rename failure ({len(data)} bytes)"
        assert data.startswith(b"X" * 64)
        tail = data[seed_size:].decode("utf-8")
        assert "Server started on 127.0.0.1:" in tail, tail
        assert tail.rstrip().endswith("Server stopped"), tail


def log_rotation_recovers_after_temporary_failure():
    with tempfile.TemporaryDirectory(prefix="ttt-logger-rotate-recover-") as temp:
        root = pathlib.Path(temp)
        log_path = root / "server.log"
        backup_path = root / "server.log.1"
        backup_path.mkdir()
        seed_size = 2 * 1024 * 1024 - 8
        log_path.write_bytes(b"X" * seed_size)
        with running_server(root, stdout=subprocess.DEVNULL) as (process, peer):
            peer.request("06", "PING", "1;PONG")
            # Remove the temporary blocker and wait past the 1 s retry cooldown.
            backup_path.rmdir()
            time.sleep(1.2)
            peer.login("rotator")
            process.terminate()
            process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
        assert backup_path.is_file(), "server.log did not rotate after blocker was removed"
        assert backup_path.stat().st_size > seed_size
        rotated = log_path.read_text()
        assert "LOGIN user=rotator" in rotated, rotated
        assert rotated.rstrip().endswith("Server stopped"), rotated


if __name__ == "__main__":
    for check in (undrained_console, blocked_log_file, parent_kill_removes_writer,
                  dead_writer_does_not_kill_server, terminal_interrupt_keeps_final_records,
                  stop_by_name_keeps_final_records, player_and_game_events,
                  log_rotates_at_size_limit, log_rotation_failure_preserves_existing_log,
                  log_rotation_recovers_after_temporary_failure):
        check()
        print("PASS", check.__name__, flush=True)
