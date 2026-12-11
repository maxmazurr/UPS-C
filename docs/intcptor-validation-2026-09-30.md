# InTCPtor validation — 2026-09-30

Historical result. Current C server / guest client verification and the cold-start
test synchronization adjustment are in [the 2026-10-22 audit](network-validation-2026-10-22.md).

Environment: Ubuntu WSL2, actual C++ server and Python NetworkClient workers.
External tool: https://github.com/MartinUbl/InTCPtor, locally built without source
changes. The runner verifies the shared library appears in the server's process
maps. No network/serialization dependency was added to the application.

## Scenarios

| Profile | Checks |
| --- | --- |
| One-byte sends, two-byte reads | Registration, room, full five-in-a-row game, forced reconnect, restore, PING |
| Two-byte sends, read one byte less | Same game checks; separate 16-client / 640-PING run |
| Half-split sends, half reads | Same game checks; 30ms mean / 5ms sigma delay |
| Two-byte prefix, remaining body | Same game checks; 30ms mean / 5ms sigma delay |
| Mixed probabilities | Same game checks; 2ms mean / 0.5ms sigma; separate 16-client / 640-PING run |
| Default delay | 20 ordered PING responses; 100ms mean / 10ms sigma; no full-game latency claim |
| Random connection drops | At least two automatic reauthentications; server remains alive |

## Important limitation found during testing

Initially running the load test immediately after a game in the same intercepted
server produced a corrupted output frame. Upstream's delayed queue stores raw fd
numbers, does not purge them at close, and ignores send results. Once the OS reuses
an fd, queued bytes can reach the new connection. With independent server lifetimes,
the same game and load profiles passed. This is a tool limitation, not proof that
an arbitrary corrupted stream should be accepted by our client. Its strict decoder
correctly rejects malformed framing.

Do not weaken the application to accommodate this interceptor behavior. Likewise,
its output queue bypasses real nonblocking backpressure and ignores send flags.
Random-drop mode also closes application-owned descriptors in another thread;
its passing run is supplementary evidence, not a proof of resource safety.

## Independent controls

All five CTest suites passed with AddressSanitizer and UBSan, including malformed
requests, partial/coalesced frames, slow readers, partial writes, descriptor churn,
RLIMIT_NOFILE=64 exhaustion, half-close CPU behavior, game/session transitions,
100-cell draw, and the 123-second timeout regression. No sanitizer diagnostic was
reported. These controls run without InTCPtor because its queue alters the behavior
being measured.

The prior two-network-namespace test additionally passed an actual 18-second
interface outage and game recovery. Physical two-PC LAN and Linux GUI acceptance
are still separate checks. No claim of exhaustive correctness or maximum capacity.

## Reproduce

```sh
python3 server/tests/intcptor_matrix.py server/build/TicTacToeServer /absolute/path/libintcptor-overrides.so
ctest --test-dir server/build --output-on-failure
```

The matrix uses local temporary configuration, fresh server processes and test-only
accounts. Default logging inside the interceptor is disabled because upstream logs
outgoing payload contents. Probabilistic profiles can vary between runs.
