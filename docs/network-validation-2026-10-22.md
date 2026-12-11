# Network validation — 2026-10-22

Current working tree, Linux/Ubuntu WSL2, GCC 15.2.0. Server runtime sources and
wire protocol were not changed by this audit. This is measured test coverage,
not a claim of exhaustive correctness or a fresh physical two-PC LAN test.

## Fresh results

- All 14 CTest suites passed in 123.65 s with AddressSanitizer/UBSan,
  leak detection, abort on sanitizer error, and warnings treated as errors.
  Includes fragmented/coalesced frames, partial writes, slow readers, invalid
  requests, fd exhaustion/churn, capacity, session ownership, paused moves,
  restored board/turn, long loss and final expiry. Real-clock timeout regression
  passed at 35/65/120 seconds; guest state checks cover identity conflicts,
  admission rollback, full-capacity recovery and reclamation.
- All 30 Windows client unit tests passed. Real Python-client integration against
  the sanitized C server passed both legacy and guest entry, automatic recovery,
  replacement-worker recovery, full game, room cleanup and PING.
- All seven configured InTCPtor profiles passed using an independent Release
  binary of the same server source. Upstream was built without modification:
  `MartinUbl/InTCPtor` commit `3475d19cc4c7fb32788dc4c1adec6d897a3baf2c`.

| Profile | Assertions |
| --- | --- |
| one-byte | Guest entry, game, abrupt transport shutdown, automatic restore, cold worker replacement, win, PING |
| two-byte | Same; separate 16-client / 640-PING load run |
| split-half | Same game/recovery checks, 30 ms mean delay / 5 ms sigma |
| prefix-two | Same game/recovery checks, 30 ms mean delay / 5 ms sigma |
| mixed | Same game/recovery checks; separate 16-client / 640-PING run |
| default-delay | 20 ordered PING replies at 100 ms mean / 10 ms sigma; no full-game latency claim |
| drops | At least two automatic guest reauthentications and server liveness; no in-match board-restoration claim in this profile |

## Interceptor limitation and test adjustment

The initial current matrix passed mixed/default-delay/drops but failed four
fragmentation profiles during an immediate cold replacement of an already
restored worker. The strict client rejected corrupt magic or an unexpected frame
before authentication. These initial results remain recorded, rather than being
reported as successful runs.

An isolated disposable TCP server, containing no game code, reproduced the cause:
with a reused descriptor, plain TCP delivered exactly the new 4-byte response;
unmodified InTCPtor delivered 508 bytes to the new connection, including queued
bytes from its predecessor. Upstream's delayed output queue stores fd numbers,
does not purge them at close, and ignores send results. See
[upstream queue](https://github.com/MartinUbl/InTCPtor/blob/3475d19cc4c7fb32788dc4c1adec6d897a3baf2c/src/lib/output_timed_queue.cpp)
and [close override](https://github.com/MartinUbl/InTCPtor/blob/3475d19cc4c7fb32788dc4c1adec6d897a3baf2c/src/lib/overrides.cpp).

`client/tests/integration.py` now finishes the first restore exchange by waiting
for its post-reconnect MENU and a subsequent PONG before the separate deliberate
cold-worker replacement. The earlier abrupt shutdown, cold-start restore,
strict frame validation, full-game assertions and timeout bounds remain enabled.
No arbitrary sleep, decoder relaxation or server workaround was added.
`server/tests/intcptor_matrix.py` also uses guest entry for random-drop testing.

InTCPtor remains supplementary evidence: its queue changes real nonblocking
backpressure, and arbitrary close/reuse while it has pending bytes still exposes
the upstream defect. Deterministic uninstrumented TCP/fault tests cover these
server resource/error paths independently.

## Reproduce

From the checkout root in Linux/WSL:

```sh
cmake --build server/build -j 4
ASAN_OPTIONS=detect_leaks=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1 ctest --test-dir server/build --output-on-failure -j 2
python3 client/tests/integration.py server/build/TicTacToeServer
python3 server/tests/intcptor_matrix.py server/build/intcptor-audit/TicTacToeServer "$PWD/server/build/InTCPtor/build/libintcptor-overrides.so"
```

The interceptor and the non-sanitized `intcptor-audit` server are separate local
builds. Do not preload the interceptor ahead of ASan into the sanitized binary.
Application installation does not depend on InTCPtor. Logging of intercepted
payloads was disabled throughout this audit.

Local ignored evidence: `server/build/Testing/Temporary/LastTest.log` and
`server/build/reconnect-audit-20261022/` (initial results/logs, independent probe,
final `synchronized-matrix.log`). Pre-edit backup:
`../backups/UPS-C-before-intcptor-checks-20261022-172941-UTC.zip` (4 files, CRC/SHA verified).
Additional independent Gemini review was unavailable: HTTP 429 Too Many Requests.

Refreshed transferable bundles: `dist/network-verified-2026-10-22/` (Linux tar.gz,
Windows ZIP, SHA256SUMS.txt). Complete archive contents match current collected
source/resources, ZIP CRC and SHA-256 verified; previous releases retained.
