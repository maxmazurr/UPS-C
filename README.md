# UPS-C

Two-player five-in-a-row on a 10×10 board: Python desktop client and a C11 TCP server.
X starts. Five or more consecutive pieces wins horizontally, vertically or diagonally.
A full board without a winning line is a draw.

## Layout

- `client/` — Python 3.10+ desktop client using CustomTkinter; networking is standard-library only.
- `server/` — C11 server using POSIX sockets, built with CMake.

The C11 migration is complete: this checkout is the C-server/Python-client baseline.
Java and C++ server sources have been removed; the Python client and wire protocol
remain compatible. The prior C++/Python baseline is tagged `cpp-python-baseline-2026-09-30`.
Module responsibilities and validation are in [docs/c-migration.md](docs/c-migration.md).
The deeper C-server audit and reproducible checks are in [docs/c-server-audit.md](docs/c-server-audit.md).
The assignment requirements and remaining submission checks are in [docs/server-requirements.md](docs/server-requirements.md).
The C++/Python backup is kept in [maxmazurr/UPS](https://github.com/maxmazurr/UPS).
The user requested completing the migration before guided learning. The optional
[first exercise](docs/learning.md) is retained for later study.

## Build the server

```sh
cmake -S server -B server/build
cmake --build server/build
ctest --test-dir server/build --output-on-failure
```

The server runs on Linux (or WSL), using C11 and BSD sockets without network
or serialization dependencies. Python 3 is optional for the TCP regression test;
no Python packages are needed. Run from `server/` so `config.txt` is found:

```sh
cd server
./build/TicTacToeServer
```

The transport uses one nonblocking `poll()` loop for connections, game commands,
and session checks. All outgoing messages enter a bounded per-connection queue
(256 KiB); partial writes are resumed in order. Connection limits are
`2 * max_players + 16`. Authentication, incomplete-frame, and stalled-output
deadlines are 30, 10, and 30 seconds respectively. SIGINT/SIGTERM stop the loop.

Wire framing is unchanged: `HHTTT`, a two-byte opcode, four ASCII length digits,
then that many payload bytes. Server responses additionally end with LF outside
the declared length. See [server/PROTOCOL.md](server/PROTOCOL.md) for commands,
field limits, error policy, STATE snapshots, reconnect timing and InTCPtor testing.

Sessions survive disconnection for 120 seconds. Lost players pause the game;
reconnect restores the room, board and turn. Wins, draws, leaving and final expiry
return both players to the general lobby. Three rejected commands close a connection.
All game/session state belongs to the single event loop; no mutexes or worker threads
are required. An isolated logger process prevents blocked stdout or log files from
stalling the event loop. Users, sessions and rooms occupy bounded tables with stable
addresses; connections explicitly own their socket and bounded byte buffers.
Configuration lines are capped at 4095 bytes, with strict numeric bounds.
The full test suite includes a real-clock test taking about 123 seconds;
use `ctest --test-dir server/build -LE slow --output-on-failure` for the quick suite.

For ASan/UBSan, configure a separate build:

```sh
cmake -S server -B server/build/sanitize -DCMAKE_BUILD_TYPE=Debug \
  -DCMAKE_C_FLAGS="-Werror -fsanitize=address,undefined -fno-omit-frame-pointer -fno-pie" \
  -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined -no-pie"
cmake --build server/build/sanitize
UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir server/build/sanitize --output-on-failure
```

## Run the Python client

CustomTkinter is the only direct GUI dependency. Java and Maven are not needed.
Install into a virtual environment and run from the repository root:

Windows (Python with Tcl/Tk installed):

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r client/requirements.txt
.venv\Scripts\python client/app.py
```

Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r client/requirements.txt
.venv/bin/python client/app.py
```

If `python3 -m tkinter` fails on Debian/Ubuntu, install the distribution's
`python3-tk` package. On Windows, include Tcl/Tk when installing Python.
The UI supports login/registration, room selection, readiness, play and recovery.
Network I/O runs outside the Tk thread, using native sockets and manual framing.
Passwords are kept in memory only. Accounts exist on the running server only.
Optional local piece images: place `x.png` and `o.png` in `client/assets/`.
They are fitted inside each cell; absent or invalid images use drawn X/O pieces.
On Windows, `client/run.bat` uses the repository virtual environment when present.

Client checks (use `py -3` instead of `python3` on Windows):

```sh
python3 -m compileall -q client
python3 -m unittest discover -s client/tests -v
```

The real-server client integration check covers registration, rooms, early readiness,
edge moves, a complete game, automatic recovery and keepalive:

```sh
python3 client/tests/integration.py "$PWD/server/build/TicTacToeServer"
```

On Windows it launches the server in the Ubuntu WSL distribution; pass the Linux
binary path, for example `py -3 client/tests/integration.py /mnt/c/ttt-server-build/TicTacToeServer`.

The GUI smoke test opens a real window and exercises registration, rooms, readiness,
board clicks, reconnect, the game result and leaving/rejoining:

```powershell
.venv\Scripts\python client/tests/gui_smoke.py /mnt/c/ttt-server-build/TicTacToeServer
```

On Linux, use `.venv/bin/python` and the Linux binary path in a desktop session.

For two isolated Linux network stacks on one machine (root, `iproute2`, `util-linux`):

```sh
sudo unshare --net python3 client/tests/isolated_network.py "$PWD/server/build/TicTacToeServer"
```

This creates a temporary virtual link between server `10.222.0.1` and clients
`10.222.0.2`, plays a game, drops the client interface for 18 seconds, and checks
automatic recovery and completion. The namespaces disappear after the test;
host interfaces/routes are not modified. This is a headless network check, not
a substitute for GUI or physical LAN testing.

## Test on two computers

1. Build/run the server on Linux or WSL. Set `ip=0.0.0.0`, `port=5000` and the desired
   room/player limits in `server/config.txt` before starting it.
2. Allow inbound TCP on that port in the server computer's firewall. With WSL,
   ensure the port is reachable from the LAN; localhost access alone does not prove this.
3. On each client enter the **server computer's LAN IP/hostname**, not `0.0.0.0`
   and not `localhost` unless the server is on that same computer.
4. Register two different ASCII account names, log in, join the same room and press Ready.
   Play beyond the former 3×3 area; build a horizontal, vertical or diagonal five.
5. Interrupt one client's network briefly, restore it and verify automatic recovery
   of the board and turn. For prolonged loss use the manual reconnect action.
6. Finish several games and test leaving/rejoining rooms. The server remains running.

Python was approved by the instructor as the alternative client language
(confirmed by the user on 2026-09-30).
The protocol remains plaintext as required; use test-only passwords.
