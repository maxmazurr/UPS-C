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

Fields are exact, nonempty printable ASCII, without leading/trailing whitespace or
`;`, `[`, `]`, `,`. Login/password/display-name limits are 32/128/64 bytes;
room names are at most 16 bytes. Extra fields, trailing delimiters, control bytes,
numeric suffixes and unknown commands are rejected. Login cannot switch identity
on an already authenticated connection.

Normal responses use the request opcode and payload `1;RESULT` or `0;ERROR`.
Each rejected command counts toward three errors per connection, including failed
business requests. The third error is queued, further requests are discarded,
and the connection closes after output drains (subject to the output deadline).
Malformed magic/opcode/length framing closes immediately.

Room lists use opcode `02` and `1;MENU[LOBBY[id;name;count/2;hasGame;names];...]`.
Room lists and game events may arrive unsolicited; do not assume the next received
frame is the reply to the last request.
Unsent room lists are replaced by newer snapshots (including responses to repeated
LIST requests); frames already partly sent are completed intact. State-change
broadcasts are combined and sent at most four times per second. LIST/JOIN/LEAVE
share a per-connection limit of 12 requests per second, allowing a burst of 12.
Excess requests return `RATE_LIMITED`, subject to the same three-error close rule.
PING and game moves do not consume this limit.

## Game and reconnect events (opcode `05`)

- `START;X` / `START;O`: clear the board and assign your symbol.
- `TURN;X` / `TURN;O`: current turn.
- `UPDATE;row;column;symbol`: accepted move.
- `END;WIN;symbol` / `END;DRAW`: game finished.
- `1;OPP_SHORT_LOSS`, `1;OPP_LONG_LOSS`, `1;OPP_BACK`, `1;OPP_DISCONNECTED`:
  opponent availability notifications. Short loss pauses an active game;
  moves remain forbidden until both players reconnect.
- `STATE;roomId;roomName;selfReady;opponentLogin;opponentReady;opponentStatus;phase`:
  room snapshot after LOGIN_OK/JOIN_OK and when readiness changes. Ready fields are `0`/`1`, opponent status is
  `NONE`, `ONLINE`, `SHORT_LOSS`, `LONG_LOSS` or `DISCONNECTED`; phase is
  `WAITING`, `ACTIVE` or `PAUSED`.
- A general-lobby snapshot is `STATE;-1;GENERAL;0;;0;NONE;WAITING`. It is also
  sent when a room is cleared after a win, draw, leave or final disconnection.
- For an existing game the login snapshot is followed by `RESTORE;symbol`,
  an `UPDATE` for each occupied square and `TURN;symbol`. Clear the old board
  at RESTORE before applying updates. This sequence is queued in one event-loop
  dispatch, without another game command interleaving. The snapshot reflects the
  resumed phase if both players are online; otherwise it remains PAUSED.

Keepalive silence of 30 seconds closes the old transport and starts short loss.
A physical FIN/RST starts short loss immediately after detection. At 60 seconds
**since disconnection**, loss becomes long; at 120 seconds the retained session
expires. The same credentials restore it throughout the retention interval,
even when the session capacity is full. After expiry, login creates a fresh session.
The opponent wins an abandoned active game; both room memberships are cleared.

## Limits and lifetime

- Config: `ip`, port 1–65535, `lobbies_count` 1–32, `max_players` 1–1024.
- Input/output buffering: 64/256 KiB per connection. Connection cap:
  `2 * max_players + 16`; retained sessions count against `max_players`.
- Authenticate within 30 seconds, finish an incomplete frame within 10 seconds,
  and make output progress within 30 seconds. PING before login does not extend
  the authentication deadline.
- Send a valid command/keepalive more frequently than every 30 seconds after login.
- Accounts and sessions are in memory only; restarting the server clears them.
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
- No encryption is used, as required by the assignment. Do not use real passwords.

## Logging

Network/game state stays in the single poll loop. Before opening the listener,
the server starts one isolated log writer. The event loop writes sanitized,
length-limited records to a bounded nonblocking pipe; the writer handles
`server.log`, stdout and stderr. A full pipe drops new records. A blocked sink
therefore cannot stall clients or cause unbounded memory growth, but logs are
best effort during overload or output failures. Shutdown gives the writer a
short drain interval, then terminates it if necessary. Logger setup failure
disables logging rather than falling back to blocking output.

## Validation

`ctest --test-dir server/build --output-on-failure` runs stdlib Python TCP checks.
The real-clock timeout test takes about 123 seconds; `-LE slow` excludes it for
a quick local run. The full suite checks frames, limits, slow readers, descriptor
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
