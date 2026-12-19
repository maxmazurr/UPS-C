# UPS-C

Two-player five-in-a-row on a 10×10 board: Python desktop client and a C11 TCP server.
X starts. Five or more consecutive pieces wins horizontally, vertically or diagonally.
A full board without a winning line is a draw.

## Quick install and two-computer play

- **Ubuntu / Linux Mint / Debian:** extract the Linux bundle, then run
  `bash install-linux.sh` as your desktop user. This installs the client and builds
  the server, with application-menu shortcuts. Use `client` or `server` as the
  argument to install only that component.
- **Windows:** extract the Windows ZIP and open `Play-Windows.bat`. Python 3.10+
  with Tcl/Tk is required; the launcher creates a local venv and installs missing
  GUI dependencies on first use.
- Run **one** server on Linux/WSL. Both clients use its LAN address and port5000,
  different guest names, and the same room. Windows–Windows, Linux–Linux and mixed
  client pairs use the same protocol.

Full installation, firewall/WSL instructions and a two-player checklist:
[docs/lan-testing.md](docs/lan-testing.md). Build transferable archives with
`python packaging/build_release.py --version 2026-10-21`; check them with
`python packaging/test_release.py -v`. Output is in ignored `dist/`.

## Layout

- `client/` — Python 3.10+ desktop client using CustomTkinter; networking is standard-library only.
- `server/` — C11 server using POSIX sockets, built with CMake.

The C11 migration is complete: this checkout is the C-server/Python-client baseline.
Java and C++ server sources have been removed; the Python client and wire protocol
remain compatible. The prior C++/Python baseline is tagged `cpp-python-baseline-2026-09-30`.
Module responsibilities and validation are in [docs/c-migration.md](docs/c-migration.md).
The deeper C-server audit and reproducible checks are in [docs/c-server-audit.md](docs/c-server-audit.md).
Coverage, soak results and the known lost-registration-confirmation issue are in
[docs/extended-audit-2026-10-02.md](docs/extended-audit-2026-10-02.md).
The assignment requirements and remaining submission checks are in [docs/server-requirements.md](docs/server-requirements.md).
The C++/Python backup is kept in [maxmazurr/UPS](https://github.com/maxmazurr/UPS).
The user requested completing the migration before guided learning. The optional
[first exercise](docs/learning.md) is retained for later study.

## Build the server

```sh
cmake -S server -B server/build
cmake --build server/build
(cd server/build && ctest --output-on-failure)
```

The developer commands below use `ctest --test-dir`, which needs CMake 3.20+;
with an older CMake run `ctest` from inside the build directory instead.

The server runs on Linux (or WSL), using C11 and BSD sockets without network
or serialization dependencies. CMake 3.16 or newer is enough. Python 3 is
optional for the TCP regression tests; no Python packages are needed. Without
an argument the server reads `config.txt` from the current directory; a path
to another settings file can be passed instead:

```sh
cd server
./build/TicTacToeServer                  # reads ./config.txt
./build/TicTacToeServer /path/to/lab.conf
```

Startup errors say which file could not be read, the allowed limits, or why the
address cannot be used (for example, the port is already taken).

The transport uses one nonblocking `poll()` loop for connections, game commands,
and session checks. All outgoing messages enter a bounded per-connection queue
(256 KiB); partial writes are resumed in order. Connection limits are
`2 * max_players + 16`. Authentication, incomplete-frame, and stalled-output
deadlines are 30, 10, and 30 seconds respectively. SIGINT/SIGTERM stop the loop.

Wire framing is unchanged: `HHTTT`, a two-byte opcode, four ASCII length digits,
then that many payload bytes. Server responses additionally end with LF outside
the declared length. See [server/PROTOCOL.md](server/PROTOCOL.md) for commands,
field limits, error policy, STATE snapshots, reconnect timing and InTCPtor testing.

Each turn allows 60 seconds; inactivity annuls the match. Lost players pause the
remaining turn time and have 60 seconds from detected loss to reconnect. At expiry,
the online opponent wins, or the match is annulled if both are offline. The client
shows the countdown and a clear result before returning to rooms. Identities remain
recoverable for 120 seconds, but an expired match cannot resume. Wins, draws and
leaving also return both players to rooms. Three rejected commands close a connection.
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

The GUI uses CustomTkinter and Pillow. Java and Maven are not needed.

Build with GNU make (Linux, or Windows where `make` is installed):

```sh
make -C client          # own .venv, pinned libraries, compile and import check
make -C client test     # client unit tests
make -C client run      # start the game
```

Or install into a virtual environment by hand and run from the repository root:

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
The UI supports guest entry, room selection, readiness, play and recovery.
Choose **Play**, enter your name and press **Play** to open the rooms. No account or
password is required. Server address/port are under **Server settings**.
Once connected, Play returns to the room list or the current server game.
`client/run-preview.bat` and `python client/preview.py` open this online client too;
`python client/preview.py --demo` is the explicit local drawing sandbox.
Network I/O runs outside the Tk thread, using native sockets and manual framing.
The client keeps up to eight guest keys, one per server address, port and player name, in
`~/.tictactoe/session.json` (`%USERPROFILE%\.tictactoe\session.json` on Windows).
After restarting the client, reuse the same address, port and name to resume a retained game.
`NAME_IN_USE` removes only the matching entry. Keep this file private. Names use 1–32 printable ASCII
characters without `;[],` or edge spaces. A name is reserved until its session
expires (120 seconds after detected disconnection). Server restart clears games;
the same guest entry then opens a fresh session. Build/restart the updated C server
for the new guest command; old login/register commands remain compatible.
Optional local piece images: place `x.png` and `o.png` in `client/assets/`.
They are fitted inside each cell; absent or invalid images use drawn X/O pieces.
On Windows, `client/run.bat` uses the repository virtual environment when present.

Client checks (use `py -3` instead of `python3` on Windows):

```sh
python3 -m compileall -q client
python3 -m unittest discover -s client/tests -v
```

The real-server client integration check covers legacy compatibility, guest entry,
rooms, early readiness, edge moves, a complete game, automatic/cold recovery and keepalive:

```sh
python3 client/tests/integration.py "$PWD/server/build/TicTacToeServer"
```

On Windows it launches the server in the Ubuntu WSL distribution; pass the Linux
binary path, for example `py -3 client/tests/integration.py /mnt/c/ttt-server-build/TicTacToeServer`.

The GUI smoke test opens a real window and exercises guest entry, rooms, readiness,
board clicks, reconnect, the game result and leaving/rejoining:

```powershell
.venv\Scripts\python client/tests/gui_smoke.py /mnt/c/ttt-server-build/TicTacToeServer
```

On Linux, use `.venv/bin/python` and the Linux binary path in a desktop session.

GUI lifetime, layout, status and connection-cancellation checks also require a
desktop session:

```sh
python client/tests/gui_regression.py -v
```

Screens and room rows are reused; unchanged snapshots and PONG do not redraw them.
Room-list requests are limited to one every 500 ms; repeated Refresh clicks are ignored.
Cancelling a connection stops its worker asynchronously. If DNS/connect is still
running, a requested replacement waits for that worker to finish while the GUI
remains responsive.

For two isolated Linux network stacks on one machine (root, `iproute2`, `util-linux`):

```sh
sudo unshare --net python3 client/tests/isolated_network.py "$PWD/server/build/TicTacToeServer"
```

This creates a temporary virtual link between server `10.222.0.1` and clients
`10.222.0.2`, plays a game, drops the client interface for 18 seconds, and checks
automatic recovery and completion. The namespaces disappear after the test;
host interfaces/routes are not modified. This is a headless network check, not
a substitute for GUI or physical LAN testing.

## Client validation and journal

The online client rejects a move outside a running game, during a pause, out of
turn, onto any occupied cell, or before the next TURN. Rejection closes the TCP
connection immediately, discards the rest of the queued batch and shows the
reason; reconnect remains a manual action. A RESTORE snapshot is staged separately
and committed only after its TURN agrees with the move counts and the board is
neither won nor full. Normal/cold recovery and the wire format remain compatible.

Online entry points configure a persistent journal at `~/.tictactoe/client.log`
(`%USERPROFILE%\.tictactoe\client.log` on Windows). It records connection/recovery,
room/player state, accepted game events, results and rejected messages. Rotation
keeps the current file and two backups of up to 1 MiB each. Passwords, session keys,
raw packets and routine PING/PONG traffic are not logged. If the file cannot be
created or written, logging falls back to the console without terminating the game.

Focused checks (the second needs a graphical desktop):

```sh
python -m unittest client.tests.test_game_validation client.tests.test_event_log -v
python client/tests/server_validation_checks.py -v
```

## Test on two computers

1. Build/run the server on Linux or WSL. Set `ip=0.0.0.0`, `port=5000` and the desired
   room/player limits in `server/config.txt` before starting it.
2. Allow inbound TCP on that port in the server computer's firewall. With WSL,
   ensure the port is reachable from the LAN; localhost access alone does not prove this.
3. On each client enter the **server computer's LAN IP/hostname**, not `0.0.0.0`
   and not `localhost` unless the server is on that same computer.
4. Enter two different ASCII guest names, press Play, join the same room and press Ready.
   Play beyond the former 3×3 area; build a horizontal, vertical or diagonal five.
5. Interrupt one client's network briefly, restore it and verify automatic recovery
   of the board and turn. For prolonged loss use the manual reconnect action.
6. Finish several games and test leaving/rejoining rooms. The server remains running.

Python was approved by the instructor as the alternative client language
(confirmed by the user on 2026-09-30).
The protocol remains plaintext as required; keep guest-session files private.
