# TCP protocol

The server uses BSD sockets and constructs/parses frames itself. There are no
network or serialization dependencies. Integers and commands are ASCII.

Game rules: a 10×10 board, X starts, alternate turns. Five **or more** consecutive
pieces wins horizontally, vertically or along either diagonal. A full board without
a winning line is a draw. Coordinates are zero-based (0–9). Both peers must use
this 10×10 version; the wire framing stays the same as the former 3×3 version.

## Frames

`HHTTT` + two decimal opcode digits + four decimal payload-length digits + payload.
Length counts **bytes**, excludes the 11-byte header, and cannot exceed 9999.
Client requests have no trailing newline. Server responses append one LF **outside**
the declared payload length. This existing asymmetry is deliberate compatibility
behavior: the receiving client must consume that LF separately.

TCP read/write boundaries are unrelated to frame boundaries. Accumulate incomplete
frames and consume multiple complete frames from the same buffer.

## Requests

| Opcode | Payload | Meaning |
|---|---|---|
| `00` | `login;password;name` | Register an in-memory account before login |
| `01` | `login;password` | Login or reconnect to a retained session |
| `02` | empty | Obtain the room list (requires login) |
| `03` | `Lobby1` | Join the named room |
| `04` | `Lobby1` | Leave the named room |
| `05` | `READY` | Become ready in the current waiting room |
| `05` | `MOVE;row;column` | Play at coordinates 0 through 9 |
| `06` | `PING` | Keepalive; response payload is `1;PONG` |
| `07` | `name;key` | Enter as a guest or restore the matching retained session |

### Guest entry (default Python client)

No registration or user password is required. Name is 1–32 printable ASCII bytes,
subject to the field restrictions below. The client generates a random 256-bit key
with the OS random source, encodes it as 64 lowercase hex digits and saves it
**before the first request**. It keeps up to eight recent keys indexed by server
address, port and name. Retries reuse the same name/key even if the first reply was lost.

A free name creates a guest and session atomically. After `1;GUEST_OK` the server
sends any retained result before STATE. For an ongoing match, STATE is followed
by RESTORE, one UPDATE per occupied cell, TURN and TIMER. LOGIN follows the same order.
An occupied name with a different key returns `NAME_IN_USE`. The matching key
on a different online connection returns `SESSION_IN_USE`.
Repeating the request on the same authenticated connection only acknowledges it.
Identity switching is forbidden. Recovery works at full session capacity.
Keys are neither echoed nor logged. Guest identity storage is bounded by session
capacity and is freed at final session expiry; a name can then start a fresh game.
After server restart all games/sessions are gone and entry creates a fresh session.

Commands 00/01 remain available for compatibility with older clients and tests;
the current GUI exposes only guest entry. Legacy LOGIN cannot access guest records.

Fields are exact, nonempty printable ASCII, without leading/trailing whitespace or
`;`, `[`, `]`, `,`. Login/password/display-name limits are 32/128/64 bytes;
room names are at most 16 bytes. Extra fields, trailing delimiters, control bytes,
numeric suffixes and unknown commands are rejected. Login cannot switch identity
on an already authenticated connection.

Normal responses use the request opcode and payload `1;RESULT` or `0;ERROR`.
Each rejected command counts toward three errors per connection, including failed
business requests. The third error is queued, further requests are discarded,
and the connection closes after output drains (subject to the output deadline).
Malformed magic/opcode/length framing stops reading at once and the connection
is closed in the same way: replies already queued for earlier valid requests
are still sent first. A trailing LF after a request (as typed with nc/telnet) is
invalid framing, but the reply to that request is delivered before the close.

Room lists use opcode `02` and `1;MENU[LOBBY[id;name;count/2;hasGame;names];...]`.
Room lists and game events may arrive unsolicited; do not assume the next received
frame is the reply to the last request.
Every accepted LIST gets one separate MENU response, including pipelined requests.
Only unsolicited room-list snapshots are replaced by newer snapshots; explicit
LIST responses and frames already partly sent are preserved intact. State-change
broadcasts are combined and sent at most four times per second. LIST/JOIN/LEAVE
share a per-connection limit of 12 requests per second, allowing a burst of 12.
Excess requests return `RATE_LIMITED`, subject to the same three-error close rule.
PING and game moves do not consume this limit.

## Rejection codes

Every rejection uses the request opcode and `0;CODE`, and counts toward the
three-error limit. Checks are ordered; the first failed check determines the code.

| Code | Meaning |
| --- | --- |
| `INVALID_MESSAGE_FORMAT` | Wrong field count, invalid text/length, nonempty LIST payload, or invalid/overflowing integer |
| `INVALID_PING_FORMAT` | PING payload is not exactly `PING` |
| `UNKNOWN_OPCODE` | Numeric opcode is outside the implemented commands 00–07 |
| `NAME_IN_USE` | Guest name is reserved by another key or a legacy account |
| `SESSION_IN_USE` | Guest session is online elsewhere, or identity switching was attempted |
| `UNKNOWN_GAME_SUBTYPE` | Opcode 05 subtype is neither READY nor MOVE |
| `UNAUTHORIZED` | LIST/JOIN/LEAVE/game command requires an online authenticated session |
| `USER_ALREADY_LOGGED_IN` | REGISTER was sent on an authenticated connection |
| `USER_ALREADY_EXISTS` | REGISTER login is already registered |
| `REGISTRATION_LIMIT_REACHED` | This connection has already registered an account |
| `REGISTRATION_FULL` | All account slots are occupied |
| `USER_NOT_FOUND` | LOGIN account is absent or its unclaimed registration expired |
| `INVALID_CREDENTIALS` | LOGIN password does not match |
| `USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT` | Target account is already online, or the connection tries to switch identity |
| `SERVER_FULL` | No session slot is free; reconnecting to a retained offline session is still allowed |
| `LOBBY_NOT_FOUND` | Named room does not exist, or READY/MOVE has no current room |
| `YOU_ARE_ALREADY_IN_ANOTHER_LOBBY` | JOIN was sent while already in any room, including the same room |
| `LOBBY_IS_FULL` | Both player slots are occupied, including retained offline players |
| `USER_NOT_IN_LOBBY` | LEAVE room is not the player's current room |
| `GAME_ALREADY_STARTED` | READY was sent during an active game |
| `GAME_NOT_STARTED` | MOVE was sent before start, during pause, or after an opponent's detected disconnection (including one detected in the same `poll()` batch as the MOVE: failed connections are applied before any command of that batch) |
| `NOT_YOUR_TURN` | MOVE belongs to the other player's turn |
| `INVALID_MOVE` | Coordinates are outside 0–9 or the cell is occupied |
| `RATE_LIMITED` | LIST/JOIN/LEAVE token budget is exhausted |

## Game and reconnect events (opcode `05`)

- `START;X` / `START;O`: clear the board and assign your symbol.
- `TURN;X` / `TURN;O`: current turn.
- `UPDATE;row;column;symbol`: accepted move.
- `END;WIN;symbol` / `END;DRAW`: game finished.
- `TIMER;TURN;symbol;milliseconds` / `TIMER;RECONNECT;symbol;milliseconds`:
  server-authoritative remaining time (integer 0–60000). Sent on start, accepted
  move, loss, resume and restoration; clients count down locally between events.
  A reconnect timer identifies the earliest disconnected player's deadline.
- `RESULT;CANCEL;INACTIVE;symbol`: no move within 60 seconds; match annulled.
- `RESULT;WIN;symbol;DISCONNECTED`: opponent did not reconnect within 60 seconds.
- `RESULT;CANCEL;DISCONNECTED`: no online player remains when recovery expires.
  These additive events leave legacy END/STATE framing unchanged. Older clients
  ignore TIMER/RESULT and still return to rooms on GENERAL; updated clients show
  the countdown and reason. Use matching current server/client for the full UI.
- `1;OPP_SHORT_LOSS`, `1;OPP_LONG_LOSS`, `1;OPP_BACK`, `1;OPP_DISCONNECTED`:
  opponent availability notifications. Short loss pauses an active game;
  moves remain forbidden until both players reconnect. The server sends an updated
  TIMER after `1;OPP_BACK` only during a match. A waiting room has no game timer.
- `STATE;roomId;roomName;selfReady;opponentLogin;opponentReady;opponentStatus;phase`:
  room snapshot after LOGIN_OK/JOIN_OK and when readiness changes. Ready fields are `0`/`1`, opponent status is
  `NONE`, `ONLINE`, `SHORT_LOSS` or `LONG_LOSS`; phase is
  `WAITING`, `ACTIVE` or `PAUSED`.
- A general-lobby snapshot is `STATE;-1;GENERAL;0;;0;NONE;WAITING`. It is also
  sent to both players when a match ends (win, draw, leave, timeout), and to a
  player who leaves a waiting room.
- In a waiting room (no match started) LEAVE or final session expiry removes
  only that player. The other player stays, keeps its readiness and moves to the
  first seat (X in the next game); it receives an updated room STATE with an
  empty opponent (`STATE;0;Lobby1;1;;0;NONE;WAITING`), preceded by
  `1;OPP_DISCONNECTED` when the opponent's session expired.
- For an existing game the login snapshot is followed by `RESTORE;symbol`,
  an `UPDATE` for each occupied square, `TURN;symbol` and TIMER. Clear the old board
  at RESTORE before applying updates. This sequence is queued in one event-loop
  dispatch, without another game command interleaving. The snapshot reflects the
  resumed phase if both players are online; otherwise it remains PAUSED.

Keepalive silence of 30 seconds closes the old transport and starts short loss.
A physical FIN/RST starts short loss immediately after detection. At 60 seconds
**since disconnection**, loss becomes long; at 120 seconds the retained session
expires. The same guest name/key (or legacy credentials) restore it throughout the retention interval,
even when the session capacity is full. After expiry, login creates a fresh session.
Active matches have a separate **60-second reconnect limit**, starting when the
server detects loss. At expiry the online opponent wins; if neither player is
online, the match is annulled. Both memberships are cleared. A missed RESULT is
retained in the disconnected session and delivered after LOGIN_OK/GUEST_OK and
before GENERAL on reattach, until the 120-second session expiry. If the online
player LEAVEs the paused match instead of waiting, the disconnected opponent wins
by forfeit: its `END;WIN;symbol` is retained and delivered the same way.
Reconnecting after 60 seconds restores the identity, not the finished match.

Each turn allows **60 seconds** from start/the last accepted move. PING and
rejected moves do not extend it. Expiry annuls the match without a winner. Loss
pauses the remaining turn time; successful reconnection resumes that remainder,
not a fresh minute. Deadlines are checked before commands and in the event loop;
a move/reconnect at or after the deadline cannot revive the match. Normal wins,
draws and explicit LEAVE keep their existing behavior.

The game and retained-session lifetimes are separate:

```mermaid
stateDiagram-v2
    [*] --> GENERAL: LOGIN
    GENERAL --> WAITING: JOIN
    WAITING --> ACTIVE: both READY and online
    ACTIVE --> PAUSED: player connection lost
    PAUSED --> ACTIVE: both players online again
    ACTIVE --> GENERAL: win, draw, LEAVE or 60s without move
    PAUSED --> GENERAL: LEAVE or 60s reconnect expiry
    WAITING --> GENERAL: own LEAVE or own final session expiry
    WAITING --> WAITING: opponent LEAVE or expiry (stay, now first seat)
```

```mermaid
stateDiagram-v2
    [*] --> ONLINE: LOGIN
    ONLINE --> SHORT_LOSS: detected FIN/RST or 30s inactivity
    SHORT_LOSS --> LONG_LOSS: 60s since loss
    SHORT_LOSS --> ONLINE: LOGIN before expiry
    LONG_LOSS --> ONLINE: LOGIN before expiry
    LONG_LOSS --> EXPIRED: 120s since loss
    EXPIRED --> ONLINE: fresh LOGIN
```

When time jumps across both thresholds, expiry may occur directly from SHORT_LOSS.
The client's retry/manual-reconnect policy is separate from server retention.

## Limits and lifetime

- Config: `ip`, port 1–65535, `lobbies_count` 1–32, `max_players` 1–1024. The
  file is `config.txt` in the working directory unless a path is passed as the
  server's only argument. Startup errors name the file, the limits or the
  address that could not be used.
- Input/output buffering: 64/256 KiB per connection. Connection cap:
  `2 * max_players + 16`; retained sessions count against `max_players`.
- Authenticate within 30 seconds, finish an incomplete frame within 10 seconds,
  and make output progress within 30 seconds. PING before login does not extend
  the authentication deadline.
- Send a valid command/keepalive more frequently than every 30 seconds after login.
- Guest identities, legacy accounts and sessions are in memory only; restarting
  the server clears them. Guest records expire with the session; legacy accounts
  retain their previous lifetime below.
- Each TCP connection can successfully register one account; another registration
  returns `REGISTRATION_LIMIT_REACHED`. A newly registered account must complete
  its first successful LOGIN within 30 seconds or it is deleted, freeing its slot.
  LOGIN may use a new connection if the original one was lost. PING and failed
  LOGIN attempts do not extend the reservation. After the first successful LOGIN,
  the account remains until restart (including after session expiry).
- Registered account cap: `max(64, 4 * max_players)`. Reaching it returns
  `REGISTRATION_FULL`; existing accounts can still log in. `SERVER_FULL` refers
  specifically to retained session capacity. Repeated new connections can fill
  pending slots temporarily, but unclaimed slots expire without a restart.
  Guests have separate storage, one slot per session, so registered accounts
  never prevent guest entry.
- A failed `accept()` (no free descriptors or memory, or a network error of the
  incoming connection) is logged and pauses accepting for one second. Players
  who are already connected are not affected.
- No encryption is used, as required by the assignment. Do not use real passwords.

## Logging

Network/game state stays in the single poll loop. Before opening the listener,
the server starts one isolated log writer. The event loop writes sanitized,
length-limited records to a bounded nonblocking pipe. The writer handles
stdout, stderr and `server.log`. Before a new line would push a regular log file
over 2 MiB, the writer renames it to `server.log.1` and opens a new file. If the
rename fails, it continues appending to the original file and retries on a later
write after a one-second cooldown. A full pipe drops new records. A blocked sink
therefore cannot stall clients or cause unbounded memory growth, but logs are
best effort during overload or output failures. Shutdown gives the writer a
short drain interval, then terminates it if necessary. The writer leaves the
terminal's process group so it can drain queued records after Ctrl-C.
Logger setup failure disables logging instead of
falling back to blocking output. The log begins with `Server started on
ip:port, rooms=N, max_players=N` and ends with `Server stopped`.
Normal logs identify the player login and room for registration/login, readiness,
joining/leaving, game start/result, short/long loss, reconnect and expiry.
Rejected commands and invalid headers are recorded without raw payloads or passwords.

## Validation

The Python client also validates game-state transitions. START requires a room
and a new game. An ordinary UPDATE requires an active, unpaused game, the announced
symbol's turn and an empty cell. Each live move consumes the announced TURN, so a
second UPDATE cannot be accepted without the next valid TURN. TURN must match
the X/O counts (X starts) and cannot continue a won or full board.

During recovery an active or paused STATE permits RESTORE. The server may send
several consecutive UPDATE messages in row order before TURN and TIMER. The client
stages these cells and accepts the board only after validating the position. A malformed
snapshot, wrong turn, occupied cell or move outside the game closes the client's
transport on the first violation. Later events already queued from that transport
are not applied. The protocol allows a retained result before GENERAL on reauthentication.
If a second disconnection interrupts a restore before TURN, the current client can
reject that result because it is still waiting for the previous snapshot.

Online clients log connection/recovery, player/room/game state and validation
failures to `~/.tictactoe/client.log` (1 MiB rotation, two backups). File I/O errors
fall back to console output. Raw frames, passwords and session keys are excluded.

Run `(cd server/build && ctest --output-on-failure)` from the repository root.
CMake 3.20+ also supports `ctest --test-dir server/build --output-on-failure`.
The real-clock timeout test takes about 123 seconds. Use `-LE slow` to skip both
long tests. The full suite checks frames, limits, slow readers, descriptor
exhaustion, identity ownership, win/draw/leave, reconnect and final expiry.
Optional external InTCPtor check, after separately building that tool:

```sh
python3 server/tests/intcptor_smoke.py server/build/TicTacToeServer /absolute/path/libintcptor-overrides.so
python3 server/tests/intcptor_matrix.py server/build/TicTacToeServer /absolute/path/libintcptor-overrides.so
```

This forces fragmented reads and one-byte delayed sends through a complete game.
InTCPtor's asynchronous queue ignores partial `send()` results and does not purge
queued data on `close()`. It therefore cannot validate slow-reader/backpressure
or descriptor-reuse correctness; those are tested directly without interception.

The matrix uses the real Python network workers for five full-game/recovery
profiles, two 16-connection/640-PING load runs, a default-delay stream check
(100ms mean, 10ms sigma), and two random-drop recoveries. Each scenario owns a
fresh server. `INTCPTOR_PROFILE=one-byte|two-byte|split-half|prefix-two|mixed|default-delay|drops`
selects one profile. Probabilistic profiles do not have a fixed random seed.
Actual upstream receive behavior differs from the option names: `Recv__2B_Less`
halves the requested read; `Recv__Half` limits it to two bytes; `Recv__2B`
subtracts two bytes. The matrix covers all branches using those actual meanings.
InTCPtor is a test-only LD_PRELOAD dependency, never linked into the server.
