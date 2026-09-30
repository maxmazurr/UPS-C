"""Small server-authoritative 10x10 game state model."""

from __future__ import annotations

from .protocol import ServerEvent


BOARD_SIZE = 10


class GameState:
    def __init__(self) -> None:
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
        self.pending_move: tuple[int, int] | None = None

    def clear_board(self) -> None:
        self.board = [[None] * BOARD_SIZE for _ in range(BOARD_SIZE)]
        self.turn = None
        self.pending_move = None

    def enter_room(self, name: str) -> None:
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

    def is_my_turn(self) -> bool:
        return (
            self.phase == "ACTIVE"
            and self.opponent_status not in ("SHORT_LOSS", "LONG_LOSS", "DISCONNECTED")
            and self.symbol is not None
            and self.turn == self.symbol
        )

    def can_move(self, row: int, column: int) -> bool:
        return (
            0 <= row < BOARD_SIZE
            and 0 <= column < BOARD_SIZE
            and self.is_my_turn()
            and self.pending_move is None
            and self.board[row][column] is None
        )

    def set_pending_move(self, row: int, column: int) -> None:
        if not self.can_move(row, column):
            raise ValueError("move is not currently allowed")
        self.pending_move = (row, column)

    def apply(self, event: ServerEvent) -> None:
        """Apply one parsed event; raise ValueError on impossible state changes."""
        data = event.data
        kind = event.kind
        if kind == "state":
            room_id = int(data["room_id"])
            room_name = str(data["room_name"])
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
            return
        if kind == "start":
            self.clear_board()
            self.symbol = str(data["symbol"])
            self.phase = "ACTIVE"
            self.result = None
            return
        if kind == "restore":
            self.clear_board()
            self.symbol = str(data["symbol"])
            return
        if kind == "turn":
            self.turn = str(data["symbol"])
            return
        if kind == "update":
            row = int(data["row"])
            column = int(data["column"])
            symbol = str(data["symbol"])
            if not (0 <= row < BOARD_SIZE and 0 <= column < BOARD_SIZE):
                raise ValueError("update is outside the board")
            current = self.board[row][column]
            if current is not None and current != symbol:
                raise ValueError("server update conflicts with the current board")
            self.board[row][column] = symbol
            if self.pending_move == (row, column):
                self.pending_move = None
            return
        if kind == "end":
            if data["result"] == "DRAW":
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

