"""Small server-authoritative 10x10 game state model.

File: client/model.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""

from __future__ import annotations

import math
import time

from .protocol import ServerEvent
from .event_log import logger, log_game_event


BOARD_SIZE = 10


class GameState:
    """The client's copy of the room and the game, changed by server messages."""

    def __init__(self) -> None:
        """No room, an empty board and no symbol yet."""
        self.board: list[list[str | None]] = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.symbol: str | None = None
        self.turn: str | None = None
        self.phase = "WAITING"
        self.room_id = -1
        self.room_name = "GENERAL"
        self.self_ready = False
        self.opponent_login = ""
        self.opponent_ready = False
        self.opponent_status = "NONE"
        self.result: str | None = None
        self.result_reason = ""
        self.timer_kind = ""
        self.timer_symbol = ""
        self.timer_deadline: float | None = None
        self.pending_move: tuple[int, int] | None = None
        self._restore_expected = False
        self._restore_board: list[list[str | None]] | None = None

    def clear_board(self) -> None:
        """Remove all marks together with the turn, the sent move and the timer."""
        self.board = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.turn = None
        self.pending_move = None
        self._restore_expected = False
        self._restore_board = None
        self.clear_timer()

    def clear_timer(self) -> None:
        """Forget the countdown."""
        self.timer_kind = self.timer_symbol = ""
        self.timer_deadline = None

    def reset_pending_restore(self) -> None:
        """Clear transient turn, in-flight move, and any interrupted RESTORE snapshot."""
        self.turn = None
        self.pending_move = None
        self._restore_board = None
        self._restore_expected = False

    def timer_seconds(self) -> int | None:
        """Seconds left on the current countdown, rounded up, or None."""
        if self.timer_deadline is None:
            return None
        return max(0, math.ceil(self.timer_deadline - time.monotonic()))

    def enter_room(self, name: str) -> None:
        """Start from a clean state in a newly joined room."""
        self.clear_board()
        self.room_id = -1
        self.room_name = name
        self.phase = "WAITING"
        self.self_ready = False
        self.opponent_login = ""
        self.opponent_ready = False
        self.opponent_status = "NONE"
        self.symbol = None
        self.result = None
        self.result_reason = ""

    def is_my_turn(self) -> bool:
        """True if the player may move: running game, own turn, opponent present, time left."""
        return (
            self.phase == "ACTIVE"
            and self.room_name != "GENERAL"
            and not self._restore_expected
            and self._restore_board is None
            and self.opponent_status not in ("SHORT_LOSS", "LONG_LOSS", "DISCONNECTED")
            and self.symbol is not None
            and self.turn == self.symbol
            and (self.timer_kind != "TURN" or self.timer_seconds() != 0)
        )

    def can_move(self, row: int, column: int) -> bool:
        """Check a move before it is sent: own turn, an empty cell, no move waiting."""
        return (
            0 <= row < BOARD_SIZE
            and 0 <= column < BOARD_SIZE
            and self.is_my_turn()
            and self.pending_move is None
            and self.board[row][column] is None
        )

    def set_pending_move(self, row: int, column: int) -> None:
        """Remember the sent move until the server answers."""
        if not self.can_move(row, column):
            raise ValueError("move is not currently allowed")
        self.pending_move = (row, column)

    @staticmethod
    def _has_five(board: list[list[str | None]]) -> bool:
        """True if either player already has five marks in a row."""
        for row in range(BOARD_SIZE):
            for column in range(BOARD_SIZE):
                symbol = board[row][column]
                if symbol is None:
                    continue
                for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
                    if (0 <= row + 4 * dr < BOARD_SIZE and
                            0 <= column + 4 * dc < BOARD_SIZE and
                            all(board[row + i * dr][column + i * dc] == symbol
                                for i in range(1, 5))):
                        return True
        return False

    @classmethod
    def _next_turn(cls, board: list[list[str | None]]) -> str:
        """Check a complete position, including a row-ordered RESTORE snapshot."""
        crosses = sum(row.count("X") for row in board)
        noughts = sum(row.count("O") for row in board)
        if crosses not in (noughts, noughts + 1):
            raise ValueError("board has an impossible number of moves")
        if crosses + noughts == BOARD_SIZE * BOARD_SIZE:
            raise ValueError("turn announced on a full board")
        if cls._has_five(board):
            raise ValueError("turn announced after a winning move")
        return "X" if crosses == noughts else "O"

    def apply(self, event: ServerEvent) -> None:
        """Apply one parsed event; raise ValueError on impossible state changes."""
        try:
            self._apply(event)
        except (ValueError, KeyError, AttributeError) as exc:
            logger.warning("game_event_rejected kind=%s room=%r phase=%s reason=%s",
                           event.kind, self.room_name, self.phase, exc)
            raise
        log_game_event(event, self)

    def _apply(self, event: ServerEvent) -> None:
        """Update the state according to the kind of event.

        After a reconnect the server sends RESTORE, all marks and TURN. The marks are
        collected in _restore_board and shown only if TURN agrees with the position.
        """
        data = event.data
        kind = event.kind
        if kind == "state":
            room_id = int(data["room_id"])
            room_name = str(data["room_name"])
            if (room_id == -1) != (room_name == "GENERAL"):
                raise ValueError("room identity is inconsistent")
            if room_name != self.room_name:
                self.clear_board()
                self.symbol = None
            self.room_id = room_id
            self.room_name = room_name
            self.self_ready = bool(data["self_ready"])
            self.opponent_login = str(data["opponent_login"])
            self.opponent_ready = bool(data["opponent_ready"])
            self.opponent_status = str(data["opponent_status"])
            self.phase = str(data["phase"])
            if room_id == -1 or room_name == "GENERAL":
                self.clear_board()
                self.symbol = None
                self.self_ready = False
                self.opponent_login = ""
                self.opponent_ready = False
                self.opponent_status = "NONE"
                self.phase = "WAITING"
            else:
                self.result = None
                # Active STATE is followed by RESTORE (or the initial START).
                # Until that snapshot completes, the old board is not playable.
                self._restore_board = None
                self._restore_expected = self.phase in ("ACTIVE", "PAUSED")
                if self._restore_expected:
                    self.turn = None
                    self.pending_move = None
            return
        if kind == "start":
            if (self.room_name == "GENERAL" or self.phase not in ("WAITING", "ACTIVE")
                    or self.symbol is not None):
                raise ValueError("START outside a new game")
            self.clear_board()
            self.symbol = str(data["symbol"])
            self.phase = "ACTIVE"
            self.result = None
            self.result_reason = ""
            return
        if kind == "restore":
            if (self.room_name == "GENERAL" or self.phase not in ("ACTIVE", "PAUSED")
                    or not self._restore_expected):
                raise ValueError("RESTORE without an active room snapshot")
            self.clear_board()
            self.symbol = str(data["symbol"])
            # Do not expose a partial/invalid snapshot as the current position.
            self._restore_board = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]
            return
        if kind == "turn":
            if (self.room_name == "GENERAL" or self.phase not in ("ACTIVE", "PAUSED")
                    or self.symbol is None or self._restore_expected):
                raise ValueError("TURN outside a started or restored game")
            board = self.board if self._restore_board is None else self._restore_board
            symbol = str(data["symbol"])
            if symbol != self._next_turn(board):
                raise ValueError("TURN contradicts the board")
            if self._restore_board is not None:
                self.board = self._restore_board
                self._restore_board = None
            self.turn = symbol
            return
        if kind == "timer":
            if (self.room_name == "GENERAL" or self.phase not in ("ACTIVE", "PAUSED")
                    or self.symbol is None or self._restore_expected or self._restore_board is not None):
                raise ValueError("TIMER outside a started or restored game")
            timer_kind = str(data["timer"])
            timer_symbol = str(data["symbol"])
            if timer_kind == "TURN" and (self.phase != "ACTIVE" or self.turn != timer_symbol):
                raise ValueError("TURN timer does not match the current turn")
            if timer_kind == "RECONNECT" and (self.phase != "PAUSED" or timer_symbol == self.symbol):
                raise ValueError("RECONNECT timer does not match the paused player")
            self.timer_kind = timer_kind
            self.timer_symbol = timer_symbol
            self.timer_deadline = time.monotonic() + int(data["milliseconds"]) / 1000
            return
        if kind == "update":
            row = int(data["row"])
            column = int(data["column"])
            symbol = str(data["symbol"])
            if not (0 <= row < BOARD_SIZE and 0 <= column < BOARD_SIZE):
                raise ValueError("update is outside the board")
            if (symbol not in ("X", "O") or self.room_name == "GENERAL"
                    or self.symbol is None or self._restore_expected):
                raise ValueError("UPDATE outside a started or restored game")
            restoring = self._restore_board is not None
            if restoring:
                board = self._restore_board
                if self.phase not in ("ACTIVE", "PAUSED"):
                    raise ValueError("UPDATE outside a restore snapshot")
            else:
                board = self.board
                if (self.phase != "ACTIVE" or self.turn != symbol
                        or self.opponent_status in ("SHORT_LOSS", "LONG_LOSS", "DISCONNECTED")):
                    raise ValueError("UPDATE while the game is paused or the player is not on turn")
            if board[row][column] is not None:
                raise ValueError("UPDATE targets an occupied cell")
            board[row][column] = symbol
            if not restoring:
                # One UPDATE per TURN, including when both arrive in one TCP read.
                self.turn = None
                if self.pending_move == (row, column):
                    self.pending_move = None
            return
        if kind == "end":
            result_kind = str(data["result"])
            if result_kind == "DRAW":
                if (self.room_name == "GENERAL" or self.phase != "ACTIVE"
                        or self.symbol is None or self._restore_expected or self._restore_board is not None):
                    raise ValueError("DRAW outside an active game")
                if (any(cell is None for row in self.board for cell in row)
                        or self._has_five(self.board)):
                    raise ValueError("DRAW on an incomplete or won board")
            elif (self._restore_board is not None
                  or (self.room_name != "GENERAL" and self.phase == "WAITING")):
                raise ValueError("game result outside a started game")
            self.clear_timer()
            self._restore_expected = False
            self.result_reason = str(data.get("reason", ""))
            if result_kind == "CANCEL":
                self.result = "Game annulled"
            elif result_kind == "DRAW":
                self.result = "Ничья"
            else:
                winner = str(data["symbol"])
                self.result = "Победа" if winner == self.symbol else f"Победил {winner}"
            self.phase = "FINISHED"
            self.pending_move = None
            return
        if kind == "ack":
            message = str(data["message"])
            if data["success"] and message == "READY_OK":
                self.self_ready = True
            elif not data["success"]:
                self.pending_move = None
            if message == "OPP_SHORT_LOSS":
                self.opponent_status = "SHORT_LOSS"
                if self.phase == "ACTIVE":
                    self.phase = "PAUSED"
            elif message == "OPP_LONG_LOSS":
                self.opponent_status = "LONG_LOSS"
                if self.phase == "ACTIVE":
                    self.phase = "PAUSED"
            elif message == "OPP_BACK":
                self.opponent_status = "ONLINE"
                if self.phase == "PAUSED" and self.turn is not None:
                    self.phase = "ACTIVE"
            elif message == "OPP_DISCONNECTED":
                self.opponent_status = "DISCONNECTED"
                if self.phase == "ACTIVE":
                    self.phase = "PAUSED"

