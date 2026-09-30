"""Two Linux network namespaces, different IPs, real server and client workers.

Run as root inside a NEW network namespace:
  unshare --net python3 client/tests/isolated_network.py /path/to/TicTacToeServer
No changes to the host's interfaces, routes or firewall are made.
"""
import os
import pathlib
import subprocess
import sys
import time

from integration import exercise, exercise_worker, local_server

SERVER_IP = "10.222.0.1"
CLIENT_IP = "10.222.0.2"


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.strip()


def client_checks(port):
    print("Client namespace:", os.readlink("/proc/self/ns/net"), flush=True)
    print(run("ip", "-brief", "address"), flush=True)
    exercise(port, SERVER_IP)

    def network_outage():
        # Exceeds the client's 15-second response timeout so both peers reauthenticate.
        print("Dropping client link for 18 seconds...", flush=True)
        run("ip", "link", "set", "game-client", "down")
        try:
            time.sleep(18)
        finally:
            run("ip", "link", "set", "game-client", "up")
        print("Client link restored.", flush=True)

    exercise_worker(port, SERVER_IP, disconnect=network_outage)


def main(binary):
    namespace = os.readlink("/proc/self/ns/net")
    if namespace == os.readlink("/proc/1/ns/net"):
        raise SystemExit("Refusing host network: run with unshare --net")
    child = subprocess.Popen(
        ["unshare", "--net", "python3", "-u", "-c",
         "import os,sys; print(os.getpid(), flush=True); sys.stdin.read()"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        child_pid = child.stdout.readline().strip()
        if not child_pid.isdecimal():
            raise RuntimeError("Could not create client network namespace")
        prefix = ["nsenter", "-t", child_pid, "-n"]
        run("ip", "link", "set", "lo", "up")
        run("ip", "link", "add", "game-server", "type", "veth", "peer", "name", "game-client")
        run("ip", "link", "set", "game-client", "netns", child_pid)
        run("ip", "addr", "add", SERVER_IP + "/30", "dev", "game-server")
        run("ip", "link", "set", "game-server", "up")
        run(*prefix, "ip", "link", "set", "lo", "up")
        run(*prefix, "ip", "addr", "add", CLIENT_IP + "/30", "dev", "game-client")
        run(*prefix, "ip", "link", "set", "game-client", "up")
        print("Server namespace:", namespace, flush=True)
        print(run("ip", "-brief", "address"), flush=True)
        with local_server(binary) as port:
            subprocess.run([*prefix, "python3", str(pathlib.Path(__file__).resolve()),
                            "--client", str(port)], check=True, timeout=100)
        print("PASS: separate network stacks, cross-IP game, real link outage and recovery", flush=True)
    finally:
        child.stdin.close()
        try:
            child.wait(5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        # Both namespaces and the virtual link disappear when their processes exit.


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--client":
        client_checks(int(sys.argv[2]))
    elif len(sys.argv) == 2:
        main(sys.argv[1])
    else:
        raise SystemExit(__doc__)
