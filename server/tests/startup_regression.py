"""Startup: configuration path argument, readable diagnostics, lifecycle records."""
import pathlib
import socket
import subprocess
import tempfile
import time

from network_smoke import BINARY, Peer


def run_to_exit(arguments, directory):
    result = subprocess.run([BINARY, *arguments], cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=5)
    return result.returncode, result.stdout.decode(errors="replace")


def config_path_argument_and_lifecycle_records():
    with tempfile.TemporaryDirectory(prefix="ttt-startup-") as temp:
        root = pathlib.Path(temp)
        (root / "settings").mkdir()
        (root / "run").mkdir()  # the working directory has no config.txt
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        config = root / "settings" / "lab.conf"
        config.write_text(f"ip=127.0.0.1\nport={port}\nlobbies_count=3\nmax_players=7\n")
        with (root / "console.log").open("w") as console:
            process = subprocess.Popen([BINARY, str(config)], cwd=root / "run",
                                       stdout=console, stderr=console)
            try:
                for _ in range(200):
                    assert process.poll() is None, "server ignored the config path: " + (
                        root / "console.log").read_text(errors="replace")
                    try:
                        peer = Peer(port)
                        break
                    except OSError:
                        time.sleep(.01)
                else:
                    raise AssertionError("server did not listen on the configured port")
                peer.request("06", "PING", "1;PONG")
                peer.close()
            finally:
                process.terminate()
                process.wait(timeout=3)
        assert process.returncode == 0, process.returncode
        log = (root / "run" / "server.log").read_text()
        assert f"Server started on 127.0.0.1:{port}, rooms=3, max_players=7" in log, log
        assert log.rstrip().endswith("Server stopped"), log


def missing_config_names_the_file():
    with tempfile.TemporaryDirectory(prefix="ttt-startup-") as temp:
        code, output = run_to_exit(["absent.conf"], temp)
        assert code == 1, code
        assert "Cannot read config file: absent.conf" in output, output


def invalid_config_states_the_limits():
    with tempfile.TemporaryDirectory(prefix="ttt-startup-") as temp:
        (pathlib.Path(temp) / "config.txt").write_text(
            "ip=127.0.0.1\nport=5000\nlobbies_count=33\nmax_players=20\n")
        code, output = run_to_exit([], temp)
        assert code == 1, code
        for fact in ("config.txt", "port=1-65535", "lobbies_count=1-32", "max_players=1-1024"):
            assert fact in output, output


def occupied_port_is_explained():
    with tempfile.TemporaryDirectory(prefix="ttt-startup-") as temp, socket.socket() as holder:
        holder.bind(("127.0.0.1", 0))
        holder.listen()
        port = holder.getsockname()[1]
        (pathlib.Path(temp) / "config.txt").write_text(
            f"ip=127.0.0.1\nport={port}\nlobbies_count=1\nmax_players=2\n")
        code, output = run_to_exit([], temp)
        assert code == 1, code
        assert f"127.0.0.1:{port}" in output and "Address already in use" in output, output


def extra_arguments_print_usage():
    with tempfile.TemporaryDirectory(prefix="ttt-startup-") as temp:
        code, output = run_to_exit(["one.conf", "two.conf"], temp)
        assert code == 1, code
        assert "Usage:" in output and "[config-file]" in output, output
        assert not (pathlib.Path(temp) / "server.log").exists(), "usage error must not create server.log"


def help_flag_prints_usage_and_exits_zero():
    for flag in ("-h", "--help"):
        with tempfile.TemporaryDirectory(prefix="ttt-help-") as temp:
            code, output = run_to_exit([flag], temp)
            assert code == 0, (flag, code, output)
            for token in ("Usage:", "[config-file]", "--ip", "--port", "--rooms", "--max-players", "--config"):
                assert token in output, (flag, token, output)
            assert not (pathlib.Path(temp) / "server.log").exists(), "help must not create server.log"


def cli_flags_override_config_and_work_without_file():
    for with_file in (True, False):
        with tempfile.TemporaryDirectory(prefix="ttt-cli-") as temp:
            root = pathlib.Path(temp)
            with socket.socket() as probe:
                probe.bind(("127.0.0.1", 0))
                port = probe.getsockname()[1]
            if with_file:
                (root / "config.txt").write_text("ip=0.0.0.0\nport=5000\nlobbies_count=5\nmax_players=20\n")
                args = ["--ip", "127.0.0.1", f"--port={port}", "--rooms", "2", "--max-players=6"]
            else:
                args = ["-i", "127.0.0.1", "-p", str(port), "-r", "4", "-m", "10"]
            with (root / "console.log").open("w") as console:
                process = subprocess.Popen([BINARY, *args], cwd=root, stdout=console, stderr=console)
                try:
                    for _ in range(200):
                        assert process.poll() is None, (root / "console.log").read_text(errors="replace")
                        try:
                            peer = Peer(port)
                            break
                        except OSError:
                            time.sleep(.01)
                    else:
                        raise AssertionError("server did not listen on CLI-configured port")
                    peer.request("06", "PING", "1;PONG")
                    peer.close()
                finally:
                    process.terminate()
                    process.wait(timeout=3)
            assert process.returncode == 0, process.returncode
            log = (root / "server.log").read_text()
            expected = f"Server started on 127.0.0.1:{port}, rooms={2 if with_file else 4}, max_players={6 if with_file else 10}"
            assert expected in log, log


def invalid_cli_flags_rejected_without_log():
    bad_invocations = (
        ["--bogus"],
        ["--ip", "not-an-ip"],
        ["--port", "0"],
        ["--port", "70000"],
        ["--port"],
        ["--rooms", "33"],
        ["--max-players", "1025"],
        ["--config", "a.conf", "b.conf"],
    )
    for args in bad_invocations:
        with tempfile.TemporaryDirectory(prefix="ttt-badcli-") as temp:
            code, output = run_to_exit(args, temp)
            assert code == 1, (args, code, output)
            assert "Usage:" in output, (args, output)
            assert not (pathlib.Path(temp) / "server.log").exists(), (args, "must not create server.log")


if __name__ == "__main__":
    for test in (config_path_argument_and_lifecycle_records, missing_config_names_the_file,
                 invalid_config_states_the_limits, occupied_port_is_explained,
                 extra_arguments_print_usage, help_flag_prints_usage_and_exits_zero,
                 cli_flags_override_config_and_work_without_file, invalid_cli_flags_rejected_without_log):
        test()
        print("PASS", test.__name__, flush=True)
