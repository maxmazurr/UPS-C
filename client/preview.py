"""Online client entry point; --demo opens a clickable, socket-free UI preview.

File: client/preview.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_PREVIEW_DEMO = False
if __name__ == "__main__":
    _parser = argparse.ArgumentParser(
        prog="tictactoe-preview",
        description="Launch the online Tic-Tac-Toe client or the offline UI demo.",
    )
    _parser.add_argument("--demo", action="store_true",
                         help="Open the local socket-free UI demonstration")
    _PREVIEW_DEMO = _parser.parse_args().demo

import customtkinter as ctk

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from client.app import CORAL, INK, MUTED, TEAL, TicTacToeApp, main
from client.model import GameState
from client.paper_ui import BODY_SIZE, PaperButton, PaperPanel, hand_family
from client.protocol import Room


class PreviewConnection:
    """Only permits the shared room renderer; never opens a socket."""
    connected = True
    running = False

    def close(self):
        """Pretend to be offline."""
        self.connected = False


class PaperPreview(TicTacToeApp):
    """Local drawing demo: two players take turns in one window, without a server."""

    def __init__(self, start_page="menu"):
        """Build the normal client and replace its network actions with local ones."""
        super().__init__()
        self.title("Tic Tac Toe · drawing demo")
        if self._network_timer is not None:
            self.after_cancel(self._network_timer)
            self._network_timer = None
        self._is_preview = True
        self.form_notice.configure(text_color=MUTED)
        self.room_notice.configure(text_color=MUTED)
        self.client = PreviewConnection()
        self.connection_state = "preview"
        self.join_server_button.configure(command=self._preview_rooms)
        self.ready_button.configure(command=self.new_sheet)
        self.leave_button.configure(command=self._preview_rooms)
        self._build_preview_menu()
        self.preview_nav = {}
        for column, (text, command) in enumerate((("Menu", self._preview_menu),
                                                  ("Rooms", self._preview_rooms),
                                                  ("Play", self._preview_play)), 2):
            button = PaperButton(self.header, text=text, width=120, height=52, tab=True, command=command)
            button.grid(row=0, column=column, padx=(0, 8))
            self.preview_nav[text] = button
        self.new_sheet(True)
        if start_page == "menu":
            self._preview_menu()

    def _header_actions(self):
        """Show tabs for the three demo pages instead of the connection buttons."""
        if not getattr(self, "_is_preview", False):
            return super()._header_actions()
        self._compact_connection_header()
        for button in (self.menu_nav_button, self.rooms_nav_button, self.reconnect_button,
                       self.disconnect_button, self.change_button):
            button.grid_remove()
        active = {"menu": "Menu", "rooms": "Rooms", "game": "Play"}.get(self.page)
        for name, button in getattr(self, "preview_nav", {}).items():
            if button.emphasis != (name == active):
                button.configure(emphasis=name == active)

    def _build_preview_menu(self):
        """Connect the menu buttons to the local game."""
        self.menu_play_button.configure(command=self.new_sheet)
        self.menu_rooms_button.configure(text="Browse rooms", command=self._preview_rooms)

    def _preview_menu(self):
        """Open the menu."""
        self._clear_body()
        self.page = "menu"
        self.menu_card.place(relx=0.5, rely=0.44, anchor="center")
        self._header_actions()
        self.menu_play_button.focus_set()

    def _preview_play(self):
        """Open the local game."""
        self.notice = "Select New game to play again." if self.game.result else ""
        self._show_game()
        self.ready_button.focus_set()

    def _preview_rooms(self):
        """Open the room list with three sample rooms."""
        self.rooms = (Room(0, "Quiet corner", ("Jamie",), 1, 2, False),
                      Room(1, "Fresh page", (), 0, 2, False),
                      Room(2, "Lunch break", ("Alex", "Sam"), 2, 2, True))
        self.notice = "Sample rooms · local preview"
        self._show_rooms()

    def _request_rooms(self):
        """Show the sample rooms again."""
        if getattr(self, "_is_preview", False):
            self._preview_rooms()

    def _join(self, name):
        """Start a local game named after the chosen room."""
        self.new_sheet()
        self.game.room_name = self.current_room = name
        self._update_game()

    def new_sheet(self, examples=False):
        """Start a local game, optionally with a few marks already placed."""
        self._cancel_result_view()
        self.canvas.pause()
        self.game = GameState()
        self.game.room_name = "Local game"
        self.current_room = self.game.room_name
        self.game.phase = "ACTIVE"
        self.game.turn = self.game.symbol = "X"
        self.game.opponent_status = "ONLINE"
        if examples:
            for row, column, symbol in ((3, 3, "X"), (3, 4, "O"), (4, 4, "X"),
                                         (4, 5, "O"), (5, 3, "X"), (5, 4, "O"),
                                         (6, 5, "X"), (6, 3, "O")):
                self.game.board[row][column] = symbol
        self.notice = ""
        self._skip_board_animation = True
        self._set_connection_text("Local play · two players", MUTED)
        self._show_game()

    def _update_game(self):
        """Replace the online texts and buttons with local ones."""
        super()._update_game()
        if self.page != "game" or self._result_board is not None:
            return
        self.game_status.configure(text=self.game.result or
                                    ("X's turn" if self.game.turn == "X" else "O's turn"),
                                    text_color=TEAL if self.game.result else INK)
        turn_mark = self.game.turn or "—"
        turn_color = (CORAL if turn_mark == "X" else INK if turn_mark == "O"
                      else TEAL if self.game.result else INK)
        self.turn_mark.configure(text=turn_mark, text_color=turn_color)
        self.opponent_status.configure(text="")
        self.opponent_status.grid_remove()
        self.ready_button.configure(text="New game", state="normal")
        self.ready_button.grid()
        self.leave_button.configure(text="Back to rooms", state="normal")
        self.game_notice.configure(text_color=MUTED)

    def _board_hover(self, event):
        """Preview the mark of the player on turn."""
        key = self.canvas.cell_at(event.x, event.y)
        self.canvas.preview(key, self.game.symbol) if key and self.game.can_move(*key) else self.canvas.preview(None)

    def _board_click(self, event):
        """Place a mark, look for a win or a draw and switch the player."""
        key = self.canvas.cell_at(event.x, event.y)
        if key is None or not self.game.can_move(*key):
            return
        row, column = key
        symbol = self.game.turn
        self.game.board[row][column] = symbol
        won = False
        for dr, dc in ((0, 1), (1, 0), (1, 1), (1, -1)):
            count = 1
            for direction in (-1, 1):
                r, c = row + dr * direction, column + dc * direction
                while 0 <= r < 10 and 0 <= c < 10 and self.game.board[r][c] == symbol:
                    count += 1
                    r, c = r + dr * direction, c + dc * direction
            won |= count >= 5
        if won:
            self.game.result = "X wins!" if symbol == "X" else "O wins!"
            self.game.phase = "FINISHED"
        elif all(value is not None for row_values in self.game.board for value in row_values):
            self.game.result, self.game.phase = "Draw · the sheet is full", "FINISHED"
        else:
            self.game.turn = self.game.symbol = "O" if symbol == "X" else "X"
        self.notice = "" if not self.game.result else "Select New game to play again."
        self._update_game()
        if self.game.result:
            self._draw_board()
            self._begin_result_view(symbol if won else None, local=True)


class InterfaceDemo(PaperPreview):
    """Exercise the real screens with in-memory sample data, never a server."""

    def __init__(self):
        """Add a bar with buttons for results and connection states."""
        super().__init__()
        self.title("Tic Tac Toe · UI demo")
        self.settings.update(name="Alex", host="127.0.0.1", port="5000")
        self.menu_play_button.configure(command=self._demo_login)
        self.menu_rooms_button.configure(text="Server settings",
                                         command=lambda: self._demo_login(expanded=True))
        self.join_server_button.configure(command=self._demo_connect)
        self.ready_button.configure(command=self._demo_start)
        self.leave_button.configure(command=self._demo_rooms)
        self.disconnect_button.configure(command=self._demo_login)
        self.reconnect_button.configure(command=lambda: self._demo_status("connected"))
        self.recovery_button.configure(command=lambda: self._demo_status("connected"))
        self.preview_nav["Rooms"].configure(command=self._demo_rooms)
        self.preview_nav["Play"].configure(text="Game", command=self._demo_start)
        for button in self.preview_nav.values():
            button.configure(width=100)

        bar = self.demo_bar = PaperPanel(self, ruled=True)
        bar.grid(row=2, column=0, sticky="ew")
        for column in range(6):
            bar.grid_columnconfigure(column, weight=1, uniform="demo")
        ctk.CTkLabel(bar, text="UI demo · no server", text_color=MUTED,
                     font=ctk.CTkFont(size=BODY_SIZE)).grid(
                         row=0, column=0, columnspan=6, pady=(4, 0))
        self.demo_buttons = {}
        for column, (text, command) in enumerate((
            ("You win", lambda: self._demo_result("X")),
            ("Opponent wins", lambda: self._demo_result("O")),
            ("Draw", lambda: self._demo_result(None)),
            ("Online", lambda: self._demo_status("connected")),
            ("Reconnecting", lambda: self._demo_status("reconnecting")),
            ("Offline", lambda: self._demo_status("manual")),
        )):
            button = self.demo_buttons[text] = PaperButton(bar, text=text, width=130, height=44,
                                                           command=command,
                                                           font=ctk.CTkFont(family=hand_family(),
                                                                           size=BODY_SIZE))
            button.grid(row=1, column=column, sticky="ew", padx=4, pady=(0, 8))
        self._demo_status("connected")

    def _header_actions(self):
        """Add Reconnect or Disconnect according to the simulated state."""
        super()._header_actions()
        if not hasattr(self, "demo_buttons"):
            return
        if self.connection_state in ("manual", "reconnecting") and not self._compact_connection_header():
            self.reconnect_button.configure(state="normal")
            self.reconnect_button.grid(row=0, column=5, padx=(0, 12))
        elif self.client is not None and self.client.connected:
            self.disconnect_button.grid(row=0, column=5, padx=(0, 12))

    def _demo_status(self, state):
        """Simulate a connection state."""
        self.client.connected = state == "connected"
        self.connection_state = state
        self.notice = "Reconnection timed out. Press Reconnect to try again." if state == "manual" else ""
        detail = {"connected": "Demo · " + self.settings["name"],
                  "reconnecting": "Trying to reach the server…",
                  "manual": "Use Reconnect to try again"}.get(state, "Not connected")
        self._set_connection_text(detail)
        if self.game.phase in ("ACTIVE", "PAUSED"):
            self.game.phase = "ACTIVE" if self.client.connected else "PAUSED"
            self.game.opponent_status = "ONLINE" if self.client.connected else "SHORT_LOSS"
        self._refresh()
        self.menu_rooms_button.configure(state="normal")

    def _demo_login(self, *, expanded=False):
        """Show the login form as if offline."""
        self._demo_status("disconnected")
        self.notice = ""
        self._show_login()
        if expanded != self.connection_expanded:
            self._toggle_connection()

    def _demo_connect(self):
        """Check the form like the real client, then show the sample rooms."""
        if not self._read_form():
            return
        try:
            self.session._validate(self.settings["host"], int(self.settings["port"]),
                                   self.settings["name"])
        except ValueError as exc:
            self.notice = str(exc)
            self.form_notice.configure(text_color=CORAL)
            self._refresh()
            return
        self._demo_rooms()

    def _demo_rooms(self):
        """Show the room list as if online."""
        self._demo_status("connected")
        self._preview_rooms()

    def _join(self, name):
        """Enter a sample room where the opponent is already ready."""
        self._cancel_result_view()
        self.game = GameState()
        self.game.enter_room(name)
        self.current_room = name
        self.game.symbol = "X"
        self.game.opponent_login = "Jamie"
        self.game.opponent_ready = True
        self.game.opponent_status = "ONLINE"
        self.notice = ""
        self._show_game()
        self.ready_button.focus_set()

    def _demo_start(self):
        """Start a game against a sample opponent."""
        room = self.current_room or "Practice"
        self.new_sheet()
        self.game.room_name = self.current_room = room
        self.game.opponent_login = "Jamie"
        self._demo_status("connected")

    def _update_game(self):
        """Use the online texts in a waiting or paused game, otherwise the local ones."""
        if self.game.phase in ("WAITING", "PAUSED"):
            TicTacToeApp._update_game(self)
        else:
            super()._update_game()

    def _demo_result(self, winner):
        """Fill the board with a finished game and show the result."""
        self._demo_start()
        if winner is None:
            self.game.board = [["X" if (row + column // 2) % 2 == 0 else "O"
                                for column in range(10)] for row in range(10)]
        else:
            for column in range(2, 7):
                self.game.board[4][column] = winner
            for row, column in ((3, 3), (3, 5), (5, 4), (6, 5)):
                self.game.board[row][column] = "O" if winner == "X" else "X"
        self.game.symbol = "X"
        self.game.phase = "FINISHED"
        self.game.result = f"{winner} wins!" if winner else "Draw"
        self._draw_board()
        self._begin_result_view(winner)


if __name__ == "__main__":
    if _PREVIEW_DEMO:
        InterfaceDemo().mainloop()
    else:
        main()
