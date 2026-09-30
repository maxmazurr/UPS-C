# Python client and 10×10 game

Approved scope: replace the Java client with Python, preserve user flows rather
than the old Java architecture, minimalist desktop UI, Windows and Linux. The user
also approved minimal server rule changes: 10×10 cells, five or more contiguous
pieces wins horizontally, vertically or diagonally. Server transport stays intact.

Use Python 3.10+ with CustomTkinter UI (user-requested refinement), tkinter Canvas,
and standard-library socket-based manual TCP
framing, one network worker and bounded queues to the Tk thread. UI never waits
for DNS, connecting, reads, sends or reconnect. Server state is authoritative.
Separate protocol validation, connection lifetime, game state and UI into a few
modules. No event-bus framework, networking or serialization dependencies.

Screens: connection/account form; rooms; waiting/game board. Neutral warm-white
background, clear typography, teal/coral X/O pieces, obvious turn and connection
status. Optional local PNG pieces fall back to drawn pieces. Registration and login
remain separate actions; passwords stay in memory only. Retain visible game result
when the server immediately returns players to the general lobby.

Recovery: periodic PING, response timeout, automatic bounded reconnect for short
loss, explicit retry for long loss. Replace stale connection state before processing
new messages. Validate frames and events, pause on connection/opponent loss, do not
replay uncertain moves, rebuild from STATE + RESTORE/UPDATE/TURN.

Preservation: verified pre-change ZIP outside the checkout; keep Java until Python
passes tests, then remove obsolete Java sources, Maven configuration and generated
Java artifacts from the active client directory. Preserve unrelated server work.

Validation: C++ game-rule tests; existing TCP regression suite updated for five in
a row and a 100-cell draw; Python stdlib unit tests; actual client/server integration;
Windows Tk screen inspection. Two physical PCs remain user acceptance testing.
