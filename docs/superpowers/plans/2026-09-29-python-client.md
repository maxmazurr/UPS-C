# Python Client Implementation Plan

> For agentic workers: use subagent-driven-development for the assigned write scope;
> parent reviews and integrates each result. User explicitly selected Luna workers.

**Goal:** Replace Java with a working minimalist Python client for a 10×10 game.

**Architecture:** One network worker owns socket I/O; Tk owns widgets and game state.
Manual framing follows server/PROTOCOL.md. The server retains its poll architecture.

**Tech Stack:** Python 3.10+, tkinter, socket, queue/threading, unittest; C++17 server.

**Spec:** ../specs/2026-09-29-python-client-design.md

## Global constraints

- Windows and Linux; no external networking or serialization libraries.
- Board 10×10; five or more contiguous symbols wins; no forbidden moves besides
  bounds, occupied cells, wrong turn and unavailable/paused game.
- Preserve existing uncommitted server fixes. No commit/push requested.
- Java removal only after verifying backup and replacement.

## Tasks and review gates

1. Luna client worker: create client/protocol.py, network.py, model.py, app.py,
   tests and optional asset instructions. Check fragmented/coalesced frames,
   invalid replies, state restore, nonblocking UI and bounded reconnect.
   Run `python -m unittest discover -s client/tests -v`.
2. Luna rules worker: update TicTacToeGame.hpp/.cpp and GameManager.cpp using one
   BOARD_SIZE constant; add server/tests/game_rules.cpp. Test all win directions,
   edges, nonwinning gaps, overlines, pause and draw. Parent integrates CMake.
3. Parent: adapt server TCP game sequences to five in a row and 100-cell draw;
   build and run CTest, review both patches and resolve integration issues.
4. Parent: exercise real Python networking against C++ server, render actual Tk
   login/rooms/board states, verify recovery, shutdown and error handling.
5. Parent: remove obsolete Java/Maven files after replacement checks; update README,
   protocol and Obsidian context; provide Windows/Linux launch and two-PC instructions.

Backup verified before edits:
`../backups/before-python-client-20260929-194917.zip` (relative to checkout).
