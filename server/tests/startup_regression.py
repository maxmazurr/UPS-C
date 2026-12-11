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


if __name__ == "__main__":
    for test in (config_path_argument_and_lifecycle_records, missing_config_names_the_file,
                 invalid_config_states_the_limits, occupied_port_is_explained,
                 extra_arguments_print_usage):
        test()
        print("PASS", test.__name__, flush=True)
