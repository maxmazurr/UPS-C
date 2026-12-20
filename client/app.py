"""CustomTkinter client for the 10x10, five-in-a-row game.

File: client/app.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


def _parse_args(argv: list[str]) -> None:
    """Parse CLI options (-h/--help) before loading GUI libraries or opening logs."""
    parser = argparse.ArgumentParser(
        prog="tictactoe-client",
        description="Graphical client for KIV/UPS Tic-Tac-Toe (10x10, five in a row).",
    )
    parser.parse_args(argv)


if __name__ == "__main__":
    _parse_args(sys.argv[1:])

import tkinter as tk
import customtkinter as ctk

if __package__:
    from .model import GameState
    from .network import NetworkClient
    from .session import GuestSession
    from .event_log import configure_logging, close_logging, logger
    from .paper_board import MOTION_MODES, PaperBoard, winning_segment
    from .paper_ui import (ACTION_SIZE, AMBER_INK, BODY_SIZE, GREEN_INK, HEADING_SIZE, INK, MUTED, PAPER,
                           RED_INK, PaperButton, PaperChoices, PaperEntry, PaperPanel, hand_family)
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from client.model import GameState
    from client.network import NetworkClient
    from client.session import GuestSession
    from client.event_log import configure_logging, close_logging, logger
    from client.paper_board import MOTION_MODES, PaperBoard, winning_segment
    from client.paper_ui import (ACTION_SIZE, AMBER_INK, BODY_SIZE, GREEN_INK, HEADING_SIZE, INK, MUTED, PAPER,
                                 RED_INK, PaperButton, PaperChoices, PaperEntry, PaperPanel, hand_family)


# The palette lives in paper_ui.py; these names stay for preview.py and the tests.
BG = PAPER
TEAL = "#315F83"
CORAL = RED_INK
SERVER_MESSAGES = {
    "timed out": "The server stopped responding. Use Reconnect to try again.",
    "Connection timed out": "The server stopped responding. Use Reconnect to try again.",
    "NAME_IN_USE": "Name already in use. Choose another name, then press Play.",
    "SESSION_IN_USE": "Your previous connection is still active. Try again shortly.",
    "SERVER_FULL": "The server is full. Please try again later.",
    "LOBBY_IS_FULL": "This room is full. Choose another room.",
    "LOBBY_NOT_FOUND": "This room is no longer available. Refresh the list.",
    "USER_NOT_IN_LOBBY": "You have already left this room.",
    "GAME_ALREADY_STARTED": "The game has already started.",
    "GAME_NOT_STARTED": "Wait for both players to be ready and connected.",
    "NOT_YOUR_TURN": "Please wait for your turn.",
    "INVALID_MOVE": "That square is unavailable. Choose an empty square.",
    "RATE_LIMITED": "Please wait a moment, then try again.",
    "UNAUTHORIZED": "Please reconnect to the server.",
    "INVALID_MESSAGE_FORMAT": "The server could not read the request.",
    "UNKNOWN_OPCODE": "This server needs an update. Restart the rebuilt server.",
}

CONNECTION_MESSAGES = {
    "server_unavailable": "Server unavailable. Check Server settings, then press Retry.",
    "no_response": "Server did not respond. Check Server settings, then press Retry.",
    "session_busy": "Previous connection is still closing. Wait a moment, then press Retry.",
    "recovery_expired": "Reconnection timed out. Press Reconnect to try again.",
    "protocol_error": "Server response not recognized. Check the server version, then try again.",
}
SESSION_LOST_NOTICE = ("Previous game unavailable. The server may have restarted or your session expired. "
                       "Choose a room to play again.")


class TicTacToeApp(ctk.CTk):
    """The game window: all screens, user input and reactions to the server.

    Runs only in the Tk thread. Sockets belong to the NetworkClient thread, whose
    events are taken over by _poll_network.
    """

    def __init__(self, session_path: Path | None = None) -> None:
        """Load the saved settings and build every screen once."""
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_widget_scaling(1.0)
        self.title("Tic Tac Toe")
        self.geometry("1120x790")
        self.minsize(900, 690)
        self.configure(fg_color=BG)

        self.client: NetworkClient | None = None
        self._closing_client: NetworkClient | None = None
        self._pending_connect: bool | None = None
        self._processing_events = False
        self._refresh_pending = False
        self._next_room_request = 0.0
        self.game = GameState()
        self.rooms: tuple[object, ...] = ()
        self.current_room: str | None = None
        self.pending_join: str | None = None
        self.pending_action: str | None = None
        self.page = ""
        self.connection_state = "disconnected"
        self._resume_room = None
        self.notice = ""
        self.session = GuestSession(session_path)
        self.settings = self.session.settings
        self.form_vars: dict[str, tk.StringVar] = {}
        self._images: dict[str, tk.PhotoImage] = {}
        self._piece_images: dict[str, tk.PhotoImage] = {}
        self._piece_size = 0
        self._board_snapshot: tuple | None = None
        self._room_snapshot: tuple | None = None
        self._room_rows: dict[str, tuple] = {}
        self._canvas_redraw: str | None = None
        self._skip_board_animation = False
        self._layout_timer = None
        self._native_scale = 1.0
        self._closing = False
        self._paper_motion = True
        self._fullscreen = False
        self._windowed_geometry = "1120x790"
        self._result_timer = None
        self._result_board = None
        self._result_remaining = 0
        self._recovery_deadline = None
        self._clock_snapshot = None
        for symbol, filename in (("X", "x.png"), ("O", "o.png")):
            path = Path(__file__).resolve().parent / "assets" / filename
            if path.is_file():
                try:
                    self._images[symbol] = tk.PhotoImage(master=self, file=str(path))
                except tk.TclError:
                    pass

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)
        self._build_header()
        self.body = PaperPanel(self, ruled=True)
        self.body.grid(row=1, column=0, sticky="nsew")
        # Keep one instance of each screen, including its Tk bindings.
        self._build_login()
        self._build_rooms()
        self._build_game()
        self._build_menu()
        self._show_menu()
        self._network_timer: str | None = None
        self._network_delay = 60
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.bind("<F11>", lambda event: self._toggle_fullscreen())
        self.bind("<Escape>", self._exit_fullscreen)
        self.bind("<Configure>", self._schedule_layout, add="+")
        self.bind("<Map>", self._on_window_map, add="+")

    def _build_header(self) -> None:
        """Connection status on the left, navigation and connection buttons next to it."""
        header = PaperPanel(self, ruled=True)
        self.header = header
        header.grid(row=0, column=0, sticky="ew")
        header.grid_columnconfigure(6, weight=1, minsize=24)
        header.grid_rowconfigure(0, minsize=78)
        status = self.connection_indicator = PaperPanel(header, torn=True)
        status.grid(row=0, column=0, columnspan=2, sticky="w", padx=(24, 12), pady=12)
        status.grid_columnconfigure(2, weight=1)
        self.connection_dot = tk.Canvas(status, width=16, height=22, bg=BG, highlightthickness=0)
        self.connection_dot.grid(row=0, column=0, padx=(18, 3), pady=(10, 16))
        self.connection_dot.create_oval(3, 7, 11, 15, tags="status-dot")
        self.connection_badge = ctk.CTkLabel(status, text="Offline", height=22,
                                              font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        self.connection_badge.grid(row=0, column=1, padx=(0, 6), pady=(7, 13))
        self.connection_label = ctk.CTkLabel(status, text="Not connected", width=1, height=22,
                                              anchor="w", justify="left", wraplength=180,
                                              text_color=MUTED,
                                              font=ctk.CTkFont(family=hand_family(), size=BODY_SIZE))
        self.connection_label.grid(row=0, column=2, sticky="w", padx=(4, 20), pady=(8, 14))
        self.reconnect_button = PaperButton(header, text="Reconnect", width=126, command=self._reconnect,
                                            state="disabled")
        self.disconnect_button = PaperButton(header, text="Disconnect", width=112, command=self._disconnect)
        self.change_button = PaperButton(header, text="Change name", width=140, command=self._change_name)
        self.menu_nav_button = PaperButton(header, text="Menu", width=110, tab=True,
                                           command=self._show_menu)
        self.rooms_nav_button = PaperButton(header, text="Rooms", width=110, tab=True,
                                            command=self._play)
        self._set_connection_text("Not connected")

    def _toggle_fullscreen(self):
        """F11: switch fullscreen on or off and restore the previous window size."""
        if not self._fullscreen:
            self._windowed_geometry = self.geometry()
            # CTk temporarily pins maximum size while changing its scale.
            self.maxsize(round(self.winfo_screenwidth() / self._get_window_scaling()),
                         round(self.winfo_screenheight() / self._get_window_scaling()))
        self._fullscreen = not self._fullscreen
        self.attributes("-fullscreen", self._fullscreen)
        if not self._fullscreen:
            self.geometry(self._windowed_geometry)
        return "break"

    def _exit_fullscreen(self, event=None):
        """Escape: leave fullscreen; in a normal window it does nothing."""
        if self._fullscreen:
            return self._toggle_fullscreen()

    def _schedule_layout(self, event):
        """Lay out once, 100 ms after the last change of the window size."""
        if not self._closing and event.widget in (self, self.body):
            if self._layout_timer is not None:
                self.after_cancel(self._layout_timer)
            self._layout_timer = self.after(100, self._apply_layout)

    def _apply_layout(self):
        """Fit the board and the room list to the window and follow a changed display scale."""
        self._layout_timer = None
        # Window size changes the available board space, never the font/UI scale.
        physical = self._get_widget_scaling()
        size = round(max(320 * physical, min(560 * physical,
                     self.body.winfo_width() - 440 * physical,
                     self.body.winfo_height() - 180 * physical)))
        if int(self.canvas.cget("width")) != size:
            self.canvas.configure(width=size, height=size)
        self._fit_rooms_panel()
        if physical == self._native_scale:
            return
        ratio = physical / self._native_scale
        self._native_scale = physical
        self.header.grid_columnconfigure(6, minsize=round(24 * physical))
        self.header.grid_rowconfigure(0, minsize=round(78 * physical))
        self.login_card.grid_columnconfigure(0, minsize=round(440 * physical))
        self.menu_card.grid_columnconfigure(0, minsize=round(520 * physical))
        self.game_sidebar.grid_columnconfigure(0, minsize=round(300 * physical))
        # Native widgets do not follow CTk scaling: keep the board clear of the binding.
        self.canvas.grid_configure(padx=(round(46 * physical), round(24 * physical)),
                                   pady=(round(10 * physical), round(28 * physical)))
        self.connection_dot.scale("all", 0, 0, ratio, ratio)
        self.connection_dot.configure(width=round(16 * physical), height=round(22 * physical))

    def _header_actions(self) -> None:
        """Show the header buttons that fit the current page and connection."""
        recovering = self._compact_connection_header()
        for button in (self.menu_nav_button, self.rooms_nav_button, self.reconnect_button,
                       self.disconnect_button, self.change_button):
            button.grid_remove()
        online = self.client is not None and self.client.connected
        manual_reconnect = self.connection_state == "manual" and not recovering and self.page != "login"
        self.menu_nav_button.configure(emphasis=self.page == "menu")
        self.menu_nav_button.grid(row=0, column=2, padx=(0, 8))
        if manual_reconnect:
            self.reconnect_button.configure(state="normal")
            self.reconnect_button.grid(row=0, column=3, padx=(0, 8))
        else:
            self.rooms_nav_button.configure(text="Game" if self.current_room else "Rooms",
                                            state="normal" if online else "disabled",
                                            emphasis=self.page in ("rooms", "game"))
            self.rooms_nav_button.grid(row=0, column=3, padx=(0, 8))
        if self.client is None and self._pending_connect is None:
            return
        self.disconnect_button.grid(row=0, column=4, padx=(0, 8))
        self.change_button.grid(row=0, column=5)

    def _compact_connection_header(self):
        """Hide the header text where the page itself explains the problem.

        Returns True while a game waits for its connection.
        """
        recovering = (self.page == "game" and self._result_board is None and
                      self.connection_state in ("connecting", "reconnecting", "manual", "closed"))
        explained = bool(self.notice) and self.page in ("login", "rooms") and self.connection_state in (
            "connecting", "reconnecting", "manual", "auth_error")
        self.connection_label.grid_remove() if recovering or explained else self.connection_label.grid()
        return recovering

    def _build_menu(self) -> None:
        """Main menu: Play and Server settings."""
        card = self.menu_card = PaperPanel(self.body, width=520, torn=True)
        card.grid_columnconfigure(0, weight=1, minsize=520)
        self.menu_title = ctk.CTkLabel(card, text="Tic Tac Toe", text_color=INK,
                         font=ctk.CTkFont(family=hand_family(), size=HEADING_SIZE, weight="bold"))
        self.menu_title.grid(row=0, column=0, padx=48, pady=(36, 24))
        self.menu_play_button = PaperButton(card, text="Play", emphasis=True, height=64,
                                              command=self._play,
                                              font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE, weight="bold"))
        self.menu_play_button.grid(row=1, column=0, sticky="ew", padx=48, pady=(0, 8))
        self.menu_rooms_button = PaperButton(card, text="Server settings", width=340, height=52,
                                               command=self._server_settings)
        self.menu_rooms_button.grid(row=2, column=0, sticky="ew", padx=48, pady=(0, 48))

    def _show_menu(self) -> None:
        """Open the menu and keep the values typed into the login form."""
        if self.page == "login":
            for key, variable in self.form_vars.items():
                self.settings[key] = variable.get()
        if self.page != "menu":
            self._clear_body()
            self.page = "menu"
            self.menu_card.place(relx=0.5, rely=0.44, anchor="center")
        self._refresh()
        self.menu_play_button.focus_set()

    def _play(self) -> None:
        """Continue to the current game, the room list or the login form."""
        if self.client is not None and self.client.connected:
            if self.current_room:
                self._show_game()
            else:
                self._show_rooms()
                self._request_rooms()
        else:
            self._show_login()

    def _server_settings(self) -> None:
        """Open the login form with the server address unfolded."""
        self._show_login()
        if not self.connection_expanded:
            self._toggle_connection()

    def _set_connection_text(self, text: str, color: str = MUTED) -> None:
        """Show the connection state in the header: text, badge and colored dot."""
        self.connection_label.configure(text=text, text_color=color)
        badge, dot_color = {
            "connected": ("Online", GREEN_INK),
            "connecting": ("Connecting", AMBER_INK),
            "reconnecting": ("Reconnecting", AMBER_INK),
            "auth_error": ("Offline", CORAL),
            "manual": ("Offline", CORAL),
        }.get(self.connection_state, ("Offline", MUTED))
        self.connection_badge.configure(text=badge, text_color=dot_color)
        self.connection_dot.itemconfigure("status-dot", fill=dot_color, outline=dot_color)

    def _clear_body(self) -> None:
        """Hide the current screen; screens are kept and reused."""
        self._cancel_result_view()
        if self.page == "game":
            self.canvas.pause()
            self.canvas.preview(None)
        for child in self.body.winfo_children():
            child.pack_forget()
            child.place_forget()

    def _build_login(self) -> None:
        """Login form: the player name, and the server address and port folded away."""
        card = self.login_card = PaperPanel(self.body, width=440, binding=True, torn=True)
        card.grid_columnconfigure(0, weight=1, minsize=440)
        self.form_title = ctk.CTkLabel(card, text="Play", text_color=INK,
                                     font=ctk.CTkFont(family=hand_family(), size=HEADING_SIZE))
        self.form_title.grid(row=0, column=0, sticky="w", padx=36, pady=(20, 18))
        self.connection_expanded = False
        form = PaperPanel(card)
        form.grid(row=1, column=0, sticky="ew", padx=36)
        form.grid_columnconfigure(0, weight=1)
        self.connection_fields = PaperPanel(card)
        self.connection_fields.grid(row=4, column=0, sticky="ew", padx=36)
        self.connection_fields.grid_columnconfigure(0, weight=1)
        self.connection_fields.grid_columnconfigure(1, minsize=112)
        self.form_vars = {}
        self.form_entries = {}
        for key, label in (("name", "Your name"), ("host", "Server address"), ("port", "Port")):
            connection = key in ("host", "port")
            parent = self.connection_fields if connection else form
            group = PaperPanel(parent)
            group.grid(row=0, column=(key == "port") if connection else 0,
                       sticky="ew", padx=(0, 8) if key == "host" else 0, pady=(0, 8))
            ctk.CTkLabel(group, text=label, height=18, text_color=INK,
                         font=ctk.CTkFont(size=BODY_SIZE)).pack(anchor="w", pady=(0, 6))
            value = self.form_vars[key] = tk.StringVar(value=self.settings[key])
            entry = self.form_entries[key] = PaperEntry(
                group, textvariable=value, width=112 if key == "port" else 280)
            entry.pack(fill="x")
            entry.bind("<Return>", lambda event: self.join_server_button.invoke())
        self.join_server_button = PaperButton(
            card, text="Play", command=self._connect, height=56, emphasis=True,
            font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        self.join_server_button.grid(row=2, column=0, sticky="ew", padx=32, pady=(12, 10))
        self.connection_toggle = PaperButton(
            card, text="Server settings  +", command=self._toggle_connection,
            height=38, font=ctk.CTkFont(family=hand_family(), size=BODY_SIZE))
        self.connection_toggle.grid(row=3, column=0, sticky="ew", padx=36, pady=(0, 8))
        self.form_notice = ctk.CTkLabel(card, text=self.notice, height=18, text_color=CORAL,
                                      wraplength=368, justify="left", anchor="w",
                                      font=ctk.CTkFont(family=hand_family(), size=BODY_SIZE))
        self.form_notice.grid(row=5, column=0, sticky="ew", padx=36, pady=(0, 16))
        self.connection_fields.grid_remove()

    def _toggle_connection(self) -> None:
        """Show or hide the server address and port."""
        self.connection_expanded = not self.connection_expanded
        if self.connection_expanded:
            self.connection_fields.grid()
        else:
            self.connection_fields.grid_remove()
        self.connection_toggle.configure(text="Server settings  −" if self.connection_expanded
                                          else "Server settings  +")

    def _show_login(self) -> None:
        """Open the login form with the last used values."""
        if self.page != "login":
            self._clear_body()
            self.page = "login"
            self.login_card.place(relx=0.5, rely=0.5, anchor="center")
            self.form_entries["name"].focus_set()
        for key, variable in self.form_vars.items():
            variable.set(self.settings[key])
        self._refresh()

    def _refresh(self) -> None:
        """Redraw the header and the current page from the stored state.

        While a batch of server messages is processed, the request is only noted, so the
        whole batch causes a single redraw.
        """
        if self._processing_events:
            self._refresh_pending = True
            return
        self._refresh_pending = False
        self._header_actions()
        if self.page == "menu":
            online = self.client is not None and self.client.connected
            self.menu_rooms_button.configure(state="disabled" if online else "normal")
        elif self.page == "login":
            self.form_notice.configure(text=self._notice_text())
            busy = self._pending_connect is not None or (self.client is not None and
                    self.connection_state in ("connecting", "connected", "reconnecting"))
            state = "disabled" if busy else "normal"
            cancellable = busy and self.connection_state in ("connecting", "reconnecting")
            self.join_server_button.configure(
                text="Cancel" if cancellable else "Retry" if self.connection_state == "manual" else "Play",
                state="normal" if cancellable else state)
            if not getattr(self, "_is_preview", False):
                self.join_server_button.configure(command=self._disconnect if cancellable else self._connect)
            self.connection_toggle.configure(state=state)
            for entry in self.form_entries.values():
                entry.configure(state=state)
        elif self.page == "rooms":
            self._render_rooms()
            self._update_room_notice()
        elif self.page == "game":
            self._update_game()

    def _needs_network_poll(self) -> bool:
        """True while there is a connection to watch or a countdown to show."""
        return bool(
            self.client is not None
            or self._closing_client is not None
            or self._pending_connect is not None
            or self._recovery_deadline is not None
            or (self.page == "game" and self._result_board is None and self.game.timer_deadline is not None)
        )

    def _ensure_network_poll(self) -> None:
        """Plan the next _poll_network: in 60 ms, or 250 ms if the window is hidden."""
        if not self._closing and self._network_timer is None and self._needs_network_poll():
            self._network_delay = 60 if self.winfo_viewable() else 250
            self._network_timer = self.after(self._network_delay, self._poll_network)

    def _on_window_map(self, event) -> None:
        """The window is visible again, so return to the fast polling."""
        if event.widget is self and not self._closing and self._network_timer is not None and self._network_delay > 60:
            self.after_cancel(self._network_timer)
            self._network_timer = None
            self._ensure_network_poll()

    def _close_client(self) -> None:
        """Tell the network thread to stop; _poll_network notices when it has ended."""
        if self.client is not None:
            self.client.close()
            self._closing_client = self.client
            self._ensure_network_poll()

    def _read_form(self) -> bool:
        """Take over the form values; return False and show a message for a bad port."""
        for key, variable in self.form_vars.items():
            self.settings[key] = variable.get().strip()
        try:
            port = int(self.settings["port"])
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            if not self.connection_expanded:
                self._toggle_connection()
            self.notice = "Enter a port from 1 to 65535."
            self._show_login()
            return False
        return True

    def _connect(self) -> None:
        """Read the form and start a new connection.

        If the previous network thread is still ending, _poll_network calls this again
        afterwards, so the window never blocks.
        """
        self._close_client()
        self.client = None
        self._pending_connect = None
        self.connection_state = "disconnected"
        self._set_connection_text("Not connected")
        if not self._read_form():
            return
        if self._closing_client is not None and self._closing_client.running:
            self._pending_connect = True
            self.connection_state = "connecting"
            self.notice = "Closing the previous connection…"
            self._set_connection_text(self.notice, MUTED)
            self._ensure_network_poll()
            self._refresh()
            return
        self.notice = ""
        try:
            client = NetworkClient(self.settings["host"], int(self.settings["port"]))
            key = self.session.prepare(client.host, client.port, self.settings["name"])
            client.start_guest(self.settings["name"], key)
        except (ValueError, OSError) as exc:
            self.notice = str(exc)
            self._set_connection_text("Could not connect", CORAL)
            self._show_login()
            return
        self.client = client
        self.connection_state = "connecting"
        self.pending_action = None
        self._set_connection_text("Connecting to server…", MUTED)
        self._ensure_network_poll()
        self._refresh()

    def _build_rooms(self) -> None:
        """Room list with its Refresh button and a sheet for messages."""
        panel = self.rooms_panel = PaperPanel(self.body, torn=True, width=920, height=640)
        panel.pack_propagate(False)
        top = PaperPanel(panel)
        top.pack(fill="x", padx=36, pady=(25, 12))
        ctk.CTkLabel(top, text="Rooms", text_color=INK,
                     font=ctk.CTkFont(family=hand_family(), size=HEADING_SIZE, weight="bold")).pack(side="left")
        self.rooms_refresh_button = PaperButton(top, text="Refresh", width=128, command=self._request_rooms)
        self.rooms_refresh_button.pack(side="right")
        self.room_scroll = ctk.CTkScrollableFrame(
            panel, fg_color="transparent", corner_radius=0,
            scrollbar_button_color="#B3B7AD", scrollbar_button_hover_color="#858E83")
        self.room_scroll.pack(fill="both", expand=True, padx=24, pady=(0, 24))
        self.room_scroll.grid_columnconfigure(0, weight=1)
        self.room_list = PaperPanel(self.room_scroll)
        self.room_list.grid(row=0, column=0, sticky="nsew")
        self.room_scroll._parent_canvas.bind("<Configure>", self._fit_room_paper, add="+")
        self.room_list.grid_columnconfigure(0, weight=1)
        self.empty_rooms_label = ctk.CTkLabel(self.room_list, text="No rooms yet. Try Refresh.",
                                             text_color=MUTED,
                                             font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        self.room_notice_sheet = PaperPanel(panel, torn=True)
        self.room_notice = ctk.CTkLabel(self.room_notice_sheet, text="", text_color=CORAL,
                                         font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE),
                                         wraplength=540, justify="left", anchor="w")
        self.room_notice.pack(fill="x", padx=20, pady=(12, 18))

    def _fit_room_paper(self, event) -> None:
        """Cover the whole visible list with paper even if there are only a few rooms."""
        if not self._closing:
            self.room_scroll.grid_rowconfigure(0, minsize=event.height)

    def _fit_rooms_panel(self) -> None:
        """Adapt the room panel to the window within fixed limits."""
        scale = self._get_widget_scaling()
        size = (round(min(920, max(640, self.body.winfo_width() / scale - 48))),
                round(min(640, max(320, self.body.winfo_height() / scale - 48))))
        if size != (self.rooms_panel.cget("width"), self.rooms_panel.cget("height")):
            self.rooms_panel.configure(width=size[0], height=size[1])

    def _update_room_notice(self) -> None:
        """Show the current message below the list, or hide its sheet."""
        text = self._notice_text()
        self.room_notice.configure(text=text)
        if text:
            self.room_notice_sheet.pack(fill="x", padx=28, pady=(0, 26))
        else:
            self.room_notice_sheet.pack_forget()

    def _show_rooms(self) -> None:
        """Open the room list."""
        if self.page != "rooms":
            self._clear_body()
            self.page = "rooms"
            self._fit_rooms_panel()
            self.rooms_panel.place(relx=0.5, rely=0.5, anchor="center")
            self.rooms_refresh_button.focus_set()
        self._refresh()

    def _render_rooms(self) -> None:
        """Update the list from self.rooms; rows without a change are not touched."""
        if self.page != "rooms":
            return
        online = self.client is not None and self.client.connected
        snapshot = (self.rooms, self.pending_action, online)
        if snapshot == self._room_snapshot:
            return
        self._room_snapshot = snapshot
        self.rooms_refresh_button.configure(state="normal" if online else "disabled")
        names = {room.name for room in self.rooms}
        if names != set(self._room_rows):
            self.room_scroll._parent_canvas.yview_moveto(0)
        for name in tuple(self._room_rows):
            if name not in names:
                self._room_rows.pop(name)[0].destroy()
        if not self.rooms:
            self.empty_rooms_label.configure(text="No rooms yet. Try Refresh." if online else
                                             "Connect to the server to see rooms.")
            self.empty_rooms_label.grid(row=0, column=0, pady=32)
            return
        self.empty_rooms_label.grid_remove()
        for index, room in enumerate(self.rooms):
            if room.name not in self._room_rows:
                row = PaperPanel(self.room_list, torn=True)
                row.grid_columnconfigure(0, weight=1)
                title = room.name if len(room.name) <= 24 else room.name[:23] + "…"
                ctk.CTkLabel(row, text=title, text_color=INK, width=1, anchor="w",
                             font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE)).grid(
                                 row=0, column=0, sticky="ew", padx=(24, 12), pady=(14, 0))
                players_label = ctk.CTkLabel(row, text="", width=1, text_color=MUTED,
                                             anchor="w", font=ctk.CTkFont(size=BODY_SIZE))
                players_label.grid(row=1, column=0, sticky="ew", padx=(24, 12), pady=(0, 18))
                row.room_state = ctk.CTkLabel(row, text="", width=108, anchor="w",
                                             font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
                row.room_state.grid(row=0, column=1, rowspan=2, padx=(6, 12))
                button = PaperButton(row, width=120, command=lambda name=room.name: self._join(name),
                                       emphasis=True)
                button.grid(row=0, column=2, rowspan=2, padx=(0, 18), pady=(12, 18))
                self._room_rows[room.name] = row, players_label, button, None
            row, players_label, button, previous = self._room_rows[room.name]
            disabled = bool(self.pending_action or room.has_game or room.count >= room.capacity or not online)
            view = (index, room, disabled)
            if view == previous:
                continue
            row.grid(row=index, column=0, sticky="ew", padx=6, pady=(0, 8))
            players = ", ".join(room.players)
            if len(players) > 24:
                players = players[:23] + "…"
            players_label.configure(text=f"{room.count} / {room.capacity}" +
                                    (f" · {players}" if players else " players"))
            state = "Playing" if room.has_game else "Full" if room.count >= room.capacity else (
                    "1 spot left" if room.count else "Open")
            row.room_state.configure(text=state, text_color=CORAL if room.has_game else
                                     MUTED if room.count >= room.capacity else GREEN_INK)
            label = "Joining…" if self.pending_join == room.name else "Join"
            button.configure(text=label, state="disabled" if disabled else "normal")
            self._room_rows[room.name] = row, players_label, button, view

    def _build_game(self) -> None:
        """Game screen: the board on the left; players, buttons and the result on the right."""
        # Same ruled desk and torn, bound sheets as the menu and sign-in screens.
        layout = self.game_panel = PaperPanel(self.body, ruled=True)
        layout.grid_columnconfigure(0, weight=1)
        layout.grid_columnconfigure(3, weight=1)
        layout.grid_rowconfigure(0, weight=1)
        layout.grid_rowconfigure(2, weight=1)
        board_panel = self.board_panel = PaperPanel(layout, torn=True, binding=True)
        board_panel.grid(row=1, column=1, padx=(0, 24))
        heading = PaperPanel(board_panel)
        heading.grid(row=0, column=0, sticky="ew", padx=(48, 24), pady=(18, 2))
        self.board_rule = ctk.CTkLabel(heading, text="Five in a row", text_color=INK,
                                        font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        self.board_rule.pack(side="left")
        ctk.CTkLabel(heading, text="10 × 10", text_color=MUTED,
                     font=ctk.CTkFont(size=BODY_SIZE)).pack(side="right")
        self.canvas = PaperBoard(board_panel, width=400, height=400, cursor="hand2")
        # The left margin clears the sheet's binding holes and red margin line.
        self.canvas.grid(row=1, column=0, padx=(46, 24), pady=(10, 28))
        self.canvas.bind("<Button-1>", self._board_click)
        self.canvas.bind("<Configure>", self._schedule_board_redraw)
        self.canvas.bind("<Motion>", self._board_hover)
        self.canvas.bind("<Leave>", lambda event: self.canvas.preview(None))
        side = self.game_sidebar = PaperPanel(layout, torn=True, width=300)
        side.grid(row=1, column=2, sticky="n")
        side.grid_columnconfigure(0, weight=1, minsize=300)
        self.room_title = ctk.CTkLabel(side, text=self.current_room or "Room", text_color=INK,
                                       height=30, wraplength=240, justify="left",
                                       font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE, weight="bold"))
        self.room_title.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 6))
        status_card = self.turn_status_card = PaperPanel(side, torn=True)
        status_card.grid(row=1, column=0, sticky="ew", padx=24)
        status_card.grid_columnconfigure(1, weight=1)
        self.turn_mark = ctk.CTkLabel(status_card, text="—", width=38, text_color=INK,
                                       font=ctk.CTkFont(family=hand_family(), size=HEADING_SIZE, weight="bold"))
        self.turn_mark.grid(row=0, column=0, padx=(16, 4), pady=(10, 14))
        self.game_status = ctk.CTkLabel(status_card, text="", height=30, text_color=INK, wraplength=164, justify="left",
                                        font=ctk.CTkFont(family=hand_family(), size=ACTION_SIZE))
        self.game_status.grid(row=0, column=1, sticky="w", padx=(0, 18), pady=(10, 14))
        self.opponent_status = ctk.CTkLabel(status_card, text="", height=32, text_color=MUTED, wraplength=220, justify="left",
                                            font=ctk.CTkFont(size=BODY_SIZE))
        self.opponent_status.grid(row=1, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 12))
        self.recovery_button = PaperButton(status_card, text="Reconnect", height=40,
                                            command=self._reconnect)
        self.recovery_button.grid(row=2, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))
        self.recovery_button.grid_remove()
        players = PaperPanel(side)
        players.grid(row=2, column=0, sticky="ew", padx=16, pady=(4, 0))
        players.grid_columnconfigure(0, weight=1)
        self.player_cards, self.player_names, self.player_states, self.player_marks = [], [], [], []
        for index in range(2):
            card = PaperPanel(players, torn=True)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 2))
            card.grid_columnconfigure(1, weight=1)
            mark = ctk.CTkLabel(card, text="—", width=30, text_color=INK,
                               font=ctk.CTkFont(family=hand_family(), size=24, weight="bold"))
            mark.grid(row=0, column=0, rowspan=2, padx=(16, 8), pady=(8, 12))
            name = ctk.CTkLabel(card, text="", anchor="w", height=20, text_color=INK,
                               font=ctk.CTkFont(family=hand_family(), size=BODY_SIZE))
            name.grid(row=0, column=1, sticky="ew", padx=(0, 16), pady=(8, 0))
            state = ctk.CTkLabel(card, text="", anchor="w", height=18, text_color=MUTED,
                                font=ctk.CTkFont(size=BODY_SIZE))
            state.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=(0, 12))
            self.player_cards.append(card)
            self.player_names.append(name)
            self.player_states.append(state)
            self.player_marks.append(mark)
        self.ready_button = PaperButton(side, text="Ready to play", command=self._ready,
                                          emphasis=True, height=52)
        self.ready_button.grid(row=3, column=0, sticky="ew", padx=24, pady=(10, 4))
        self.leave_button = PaperButton(side, text="Leave room", command=self._leave, height=52)
        self.leave_button.grid(row=4, column=0, sticky="ew", padx=24)
        self.game_notice = ctk.CTkLabel(side, text=self.notice, height=18, text_color=CORAL, wraplength=240,
                                        justify="left", font=ctk.CTkFont(family=hand_family(), size=BODY_SIZE))
        self.game_notice.grid(row=5, column=0, sticky="ew", padx=24, pady=(8, 0))
        ctk.CTkLabel(side, text="Animation", height=18, text_color=MUTED,
                     font=ctk.CTkFont(size=BODY_SIZE)).grid(
                         row=6, column=0, sticky="w", padx=24, pady=(14, 4))
        self.motion_control = PaperChoices(side, values=MOTION_MODES,
                                            command=self._set_motion, height=38)
        self.motion_control.grid(row=7, column=0, sticky="ew", padx=24, pady=(0, 22))
        self.motion_control.set(MOTION_MODES[0])
        self._game_controls = tuple(side.winfo_children())
        self.result_card = PaperPanel(side)
        self.result_card.grid_columnconfigure(0, weight=1)
        self.result_mark = ctk.CTkLabel(
            self.result_card, text="", height=64, text_color=INK,
            font=ctk.CTkFont(family=hand_family(), size=48, weight="bold"))
        self.result_mark.grid(row=0, column=0, padx=24, pady=(28, 0))
        self.result_title = ctk.CTkLabel(
            self.result_card, text="", text_color=INK, wraplength=252,
            font=ctk.CTkFont(family=hand_family(), size=HEADING_SIZE))
        self.result_title.grid(row=1, column=0, padx=24, pady=(2, 8))
        self.result_detail = ctk.CTkLabel(
            self.result_card, text="", text_color=MUTED, wraplength=240,
            font=ctk.CTkFont(size=BODY_SIZE))
        self.result_detail.grid(row=2, column=0, padx=24, pady=(0, 24))
        self.result_back_button = PaperButton(
            self.result_card, text="Back to rooms", height=52,
            command=self._finish_result_view)
        self.result_back_button.grid(row=3, column=0, sticky="ew", padx=24)
        self.result_countdown = ctk.CTkLabel(
            self.result_card, text="", text_color=MUTED,
            font=ctk.CTkFont(size=BODY_SIZE))
        self.result_countdown.grid(row=4, column=0, padx=24, pady=(8, 24))

    def _set_motion(self, mode):
        """Use the chosen animation mode for the board and the buttons."""
        self._paper_motion = mode != "Off"
        self.canvas.set_motion(mode)

    def _show_game(self) -> None:
        """Open the game screen."""
        if self.page != "game":
            self._clear_body()
            self.page = "game"
            self.game_panel.pack(fill="both", expand=True)
        self._refresh()

    def _update_game(self) -> None:
        """Show the phase, turn, players, buttons and messages of the current game."""
        if self.page != "game":
            return
        if self._result_board is not None:
            return
        self.room_title.configure(text=self.current_room or self.game.room_name)
        recovery = self._game_recovery_text()
        if self.game.result:
            status = self._result_text()
            color = TEAL if "win" in status.lower() else INK
        elif self.game.phase == "ACTIVE":
            status = ("Restoring the game…" if self.game.turn is None else
                      "Your turn" if self.game.is_my_turn() else "Their turn")
            color = TEAL if self.game.is_my_turn() else INK
        elif self.game.opponent_status == "LONG_LOSS":
            status, color = "Game paused", CORAL
        elif self.game.phase == "PAUSED" or self.game.opponent_status in ("SHORT_LOSS", "DISCONNECTED"):
            status, color = "Game paused", CORAL
        else:
            status, color = "Waiting for players", INK
        self.game_status.configure(text=status, text_color=color)
        turn_mark = self.game.turn or self.game.symbol or "—"
        turn_color = (CORAL if turn_mark == "X" else INK if turn_mark == "O"
                      else color)
        self.turn_mark.configure(text=turn_mark, text_color=turn_color)
        self._update_player_cards(bool(recovery))
        self.opponent_status.configure(text=recovery)
        if recovery:
            self.game_status.configure(text="Game paused", text_color=CORAL)
            self.turn_mark.configure(text="…", text_color=CORAL)
        if recovery or (self.game.phase == "ACTIVE" and self.game.turn is None):
            self.turn_status_card.grid()
        else:
            self.turn_status_card.grid_remove()
        if recovery and self.connection_state in ("manual", "closed"):
            self.recovery_button.grid()
        else:
            self.recovery_button.grid_remove()
        online = self.client is not None and self.client.connected
        self.ready_button.configure(
            text="Ready · waiting" if self.game.self_ready else "Ready to play",
            state="normal" if self.game.phase == "WAITING" and not self.game.self_ready
            and self.pending_action is None and online else "disabled"
        )
        # During a match the player cards show the turn; a dead button would only look broken.
        if recovery or self.game.phase != "WAITING":
            self.ready_button.grid_remove()
        else:
            self.ready_button.grid()
        self.leave_button.configure(state="normal" if self.pending_action is None and online else "disabled")
        my_move = online and self.game.is_my_turn() and self.game.pending_move is None
        self.canvas.configure(cursor="hand2" if my_move else "")
        own_loss = self.connection_state in ("connecting", "reconnecting", "manual", "closed")
        self.game_notice.configure(text="" if recovery and own_loss else self._notice_text())
        for label in (self.opponent_status, self.game_notice):
            if label.cget("text"):
                label.grid()
            else:
                label.grid_remove()
        self.canvas.preview(None)
        self._schedule_board_redraw()

    def _game_recovery_text(self):
        """Explain why the game is paused, or return an empty text."""
        if self.game.result or self.game.phase == "FINISHED":
            return ""
        if self.connection_state in ("manual", "closed"):
            return self._notice_text() or "Connection lost. Reconnect to continue."
        if self.connection_state in ("connecting", "reconnecting"):
            seconds = (max(0, int(self._recovery_deadline - time.monotonic() + .999))
                       if self._recovery_deadline is not None else None)
            base = self._notice_text() or "Restoring the connection automatically…"
            return base + (
                f"\nRetry time: {seconds // 60}:{seconds % 60:02d}" if seconds is not None else "")
        if self.game.opponent_status == "LONG_LOSS":
            return "Opponent is offline. Waiting for reconnection."
        if self.game.phase == "PAUSED" or self.game.opponent_status in ("SHORT_LOSS", "DISCONNECTED"):
            seconds = self.game.timer_seconds() if self.game.timer_kind == "RECONNECT" else None
            return "Opponent disconnected. Waiting for reconnection." + (
                f"\nTime left: {seconds // 60}:{seconds % 60:02d}" if seconds is not None else "")
        return ""

    def _turn_clock_text(self, text):
        """Add the time left for the move, if the turn timer is running."""
        seconds = self.game.timer_seconds() if self.game.timer_kind == "TURN" else None
        return text if seconds is None else f"{text} · {seconds // 60}:{seconds % 60:02d}"

    def _update_match_clock(self):
        """Update the countdowns; widgets change only when the shown value does."""
        if self.page != "game" or self._result_board is not None:
            return
        if (self.game.timer_deadline is None and self._recovery_deadline is None
                and self.connection_state == "connected" and self.game.phase != "PAUSED"
                and self.game.opponent_status in ("NONE", "ONLINE")):
            return
        recovery = self._game_recovery_text()
        snapshot = (self.game.timer_kind, self.game.timer_seconds(), recovery, self.game.turn)
        if snapshot == self._clock_snapshot:
            return
        self._clock_snapshot = snapshot
        self._update_player_cards(bool(recovery))
        self.opponent_status.configure(text=recovery)

    def _update_player_cards(self, recovering=False):
        """Fill both player cards: name, mark, and whether they are ready or on turn."""
        preview = getattr(self, "_is_preview", False)
        symbol = "X" if preview else self.game.symbol
        other = {"X": "O", "O": "X"}.get(symbol)
        name, opponent = self.settings["name"], self.game.opponent_login
        names = ("You · " + (name[:9] + "…" if len(name) > 10 else name or "Player X"),
                 (opponent[:13] + "…" if len(opponent) > 14 else opponent) or
                 ("Player O" if preview else "Waiting for player"))
        for index, mark in enumerate((symbol, other)):
            ready = self.game.self_ready if index == 0 else self.game.opponent_ready
            active = not recovering and self.game.phase == "ACTIVE" and self.game.turn == mark and mark is not None
            state = ("Ready" if ready else "Not ready") if self.game.phase == "WAITING" else (
                    "Paused" if recovering else
                    (f"{mark}'s turn" if preview else "Your turn" if index == 0 else "Their turn")
                    if active else "Waiting")
            if active:
                state = self._turn_clock_text(state)
            self.player_cards[index].configure(lifted=active)
            self.player_names[index].configure(text=names[index])
            self.player_states[index].configure(text=state, text_color=GREEN_INK if ready and
                                                 self.game.phase == "WAITING" else INK if active else MUTED)
            self.player_marks[index].configure(text=mark or "—", text_color=CORAL if mark == "X" else INK)

    def _result_text(self) -> str:
        """English text for the result stored in the model."""
        result = self.game.result or ""
        if result.startswith("Победил "):
            winner = result.removeprefix("Победил ")
            return "Winner: " + (winner[:15] + "…" if len(winner) > 16 else winner)
        return {"Ничья": "Draw", "Победа": "You win!"}.get(result, result.replace("Победил ", "Winner: "))

    def _notice_text(self) -> str:
        """Readable text for a server error code; other texts stay as they are."""
        return SERVER_MESSAGES.get(self.notice, self.notice)

    def _draw_board(self) -> None:
        """Pass the position to the canvas if the marks or the size have changed."""
        if self.page != "game" or not self.canvas.winfo_exists():
            return
        canvas = self.canvas
        width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        side = min(width, height) - 4
        if side <= 0:
            return
        board = self._result_board if self._result_board is not None else self.game.board
        result = self.game.result or ""
        won = bool(result) and result not in ("Ничья", "Game annulled") and not result.startswith("Draw")
        snapshot = (width, height, tuple(tuple(row) for row in board), tuple(self._images.items()), won)
        if snapshot == self._board_snapshot and self._piece_size:
            self._skip_board_animation = False
            return
        self._board_snapshot = snapshot
        cell = side / 10
        piece_size = max(1, int(cell * .8))
        if piece_size != self._piece_size:
            self._piece_size = piece_size
            self._piece_images = {
                symbol: image.subsample(max(1, (max(image.width(), image.height()) + piece_size - 1) // piece_size))
                for symbol, image in self._images.items()
            }
        canvas.render(board, self._piece_images, animate=not self._skip_board_animation, finished=won)
        self._skip_board_animation = False

    def _board_hover(self, event: tk.Event) -> None:
        """Preview the player's mark under the mouse if the cell can be played."""
        key = self.canvas.cell_at(event.x, event.y)
        if key is not None and self.game.can_move(*key) and self.client is not None and self.client.connected:
            self.canvas.preview(key, self.game.symbol)
        else:
            self.canvas.preview(None)

    def _schedule_board_redraw(self, _event: tk.Event | None = None) -> None:
        """Join several redraw requests into one."""
        if self._canvas_redraw is None:
            self._canvas_redraw = self.after_idle(self._redraw_board)

    def _redraw_board(self) -> None:
        """Run the planned redraw."""
        self._canvas_redraw = None
        self._draw_board()

    def _board_click(self, event: tk.Event) -> None:
        """Send the clicked cell as a move; the mark appears after the server confirms it."""
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        side = min(width, height) - 4
        left, top = (width - side) / 2, (height - side) / 2
        if side <= 0 or not (left <= event.x < left + side and top <= event.y < top + side):
            return
        column, row = int((event.x - left) * 10 / side), int((event.y - top) * 10 / side)
        if self.client is None or not self.client.connected or not self.game.can_move(row, column):
            return
        if self.client.move(row, column):
            self.game.set_pending_move(row, column)
            self._update_game()

    def _request_rooms(self) -> None:
        """Ask the server for the room list, at most twice a second."""
        if self.client and self.client.connected:
            now = time.monotonic()
            if now < self._next_room_request:
                return
            # At most two LIST requests per second, including repeated clicks.
            self._next_room_request = now + 0.5
            self.notice = ""
            if not self.client.request_rooms():
                self.notice = "Could not send the request. Please try again."
            if self.page == "rooms":
                self._update_room_notice()

    def _join(self, name: str) -> None:
        """Ask to enter a room; the game screen opens after JOIN_OK."""
        if self.pending_action or self.client is None or not self.client.connected:
            return
        self.pending_action = f"join:{name}"
        self.pending_join = name
        if not self.client.join_room(name):
            self.pending_action = self.pending_join = None
            self.notice = "Could not send the join request."
        self._refresh()

    def _ready(self) -> None:
        """Tell the server that the player is ready."""
        if self.pending_action or self.client is None or not self.client.connected:
            return
        self.pending_action = "ready"
        if not self.client.ready():
            self.pending_action = None
            self.notice = "Could not send the ready request."
        self._update_game()

    def _leave(self) -> None:
        """Ask to leave the room; leaving a running game means losing it."""
        if self.pending_action or not self.current_room or self.client is None or not self.client.connected:
            return
        self.pending_action = "leave"
        if not self.client.leave_room(self.current_room):
            self.pending_action = None
            self.notice = "Could not send the leave request."
        self._update_game()

    def _poll_network(self) -> None:
        """Apply the waiting events of the network thread, then plan the next call.

        It also starts a connection that waited for the previous thread to end.
        """
        self._network_timer = None
        if self._closing_client is not None and not self._closing_client.running:
            self._closing_client = None
            if self._pending_connect is not None:
                self._pending_connect = None
                self._connect()
        client = self.client
        if client is not None:
            if client.fatal_error:
                if self.connection_state != "manual":
                    self.notice = client.fatal_error
                    self._close_client()
                    self._handle_status({"state": "manual"})
            else:
                items = client.drain_events()
                if items:
                    self._processing_events = True
                    try:
                        for item in items:
                            if client is not self.client:
                                break
                            if item.kind == "status":
                                self._handle_status(item.data)
                            elif item.kind == "error":
                                self.notice = str(item.data.get("message", "Connection error"))
                                self._refresh()
                            elif item.kind == "frame":
                                self._handle_frame(item.data["event"])
                    finally:
                        self._processing_events = False
                        if self._refresh_pending:
                            self._refresh()
        if self.winfo_exists():
            self._update_match_clock()
            self._ensure_network_poll()

    def _handle_status(self, data: dict[str, object]) -> None:
        """React to a connection change: messages, countdown, and the login form on refusal."""
        state = str(data.get("state", ""))
        if state == "closed" and self.connection_state == "manual":
            return
        self.connection_state = state
        if state in ("connecting", "reconnecting", "manual", "closed") and self.current_room and not self.game.result:
            if self._recovery_deadline is None:
                self._recovery_deadline = time.monotonic() + 60
            self.game.clear_timer()
        elif state == "connected":
            self._recovery_deadline = None
        message = str(data.get("message", ""))
        reason = str(data.get("reason", ""))
        if state in ("connecting", "reconnecting", "manual") and self.current_room and not self.game.result:
            self._resume_room = self.current_room
        if state == "connected":
            self._next_room_request = 0.0
            self.notice = ""
            # GUEST_OK can precede the reconnect STATE/RESTORE/TURN batch.
            self.game.reset_pending_restore()
            self._set_connection_text("Connected as " + self.settings["name"]
                                      if self.settings["name"] else "Connected to server", MUTED)
            self._request_rooms()
        elif state == "connecting":
            self.notice = ("Previous connection is closing. Retrying automatically…"
                           if reason == "session_busy" else
                           "Server did not respond. Retrying automatically… Cancel to check Server settings."
                           if reason == "no_response" else
                           "Server unavailable. Retrying automatically… Cancel to check Server settings."
                           if reason == "server_unavailable" else "Connecting… Please wait, or press Cancel.")
            self._set_connection_text("Connecting to server…", MUTED)
        elif state == "reconnecting":
            self.pending_action = self.pending_join = None
            self.game.reset_pending_restore()
            if reason == "request_timeout":
                self.notice = "Server did not respond to your request. Reconnecting automatically…"
                self._set_connection_text("No response · Reconnecting…", AMBER_INK)
            elif reason == "server_timeout":
                self.notice = "Server stopped responding. Reconnecting automatically…"
                self._set_connection_text("No response · Reconnecting…", AMBER_INK)
            else:
                self.notice = ""
                self._set_connection_text("Reconnecting automatically… Please wait.", MUTED)
        elif state == "manual":
            self.pending_action = self.pending_join = None
            self.game.reset_pending_restore()
            if reason in ("server_unavailable", "no_response", "session_busy",
                          "request_timeout", "server_timeout") and self._resume_room:
                reason = "recovery_expired"
            self.notice = CONNECTION_MESSAGES.get(reason, message or self.notice)
            self._set_connection_text({
                "server_unavailable": "Server unavailable · Reconnect",
                "no_response": "Server did not respond · Reconnect",
                "recovery_expired": "Recovery timed out · Reconnect",
                "session_busy": "Previous connection busy · Reconnect",
                "protocol_error": "Check server version · Reconnect",
            }.get(reason, "Use Reconnect to try again"), CORAL)
        elif state == "auth_error":
            if reason == "NAME_IN_USE" and self.client is not None:
                self.session.forget(self.client.host, self.client.port, self.settings["name"])
            if reason:
                self.notice = reason
            self.notice = self.notice or "Could not join. Check your name and server settings."
            self._set_connection_text("Could not join server", CORAL)
            self._close_client()
            self.client = None
            self.game = GameState()
            self.current_room = self._resume_room = None
            self.pending_action = self.pending_join = None
            self._show_login()
            if self.notice == "NAME_IN_USE":
                self.form_entries["name"].configure(state="normal")
                self.form_entries["name"].focus_set()
                self.form_entries["name"].select_range(0, "end")
        elif state == "closed":
            self._set_connection_text("Disconnected", MUTED)
        self._refresh()

    def _handle_frame(self, event: object) -> None:
        """Apply one server message to the model and update the screens.

        A message that does not fit the current state closes the connection.
        """
        kind = event.kind
        data = event.data
        try:
            if kind == "room_list":
                self.rooms = tuple(data["rooms"])
                self._refresh()
                return
            if kind == "ack":
                message = str(data.get("message", ""))
                if data.get("success") and message == "PONG":
                    return
                self.game.apply(event)
                if not data.get("success"):
                    stale_leave = (message == "USER_NOT_IN_LOBBY"
                                   and self.pending_action == "leave"
                                   and self.game.room_id == -1)
                    if not stale_leave:
                        self.notice = message
                    self.pending_action = None
                    if self.pending_join is not None:
                        self.pending_join = None
                    if stale_leave and self.page == "rooms":
                        self._request_rooms()
                elif message == "JOIN_OK" and self.pending_join:
                    joined = self.pending_join
                    self.game.enter_room(joined)
                    self.current_room = joined
                    self.pending_join = None
                    self.pending_action = None
                    self.notice = ""
                    self._show_game()
                elif message == "LEAVE_OK":
                    self.current_room = None
                    self.pending_action = None
                    self.notice = ""
                    self._show_rooms()
                    self._request_rooms()
                elif message == "READY_OK":
                    self.pending_action = None
                    self.notice = ""
                self._refresh()
                return
            if kind in ("state", "start", "restore", "turn", "update", "end", "timer"):
                self.game.apply(event)
                if kind in ("start", "restore"):
                    self._skip_board_animation = True
                if kind == "state":
                    room_id = int(data["room_id"])
                    if room_id != -1:
                        self._resume_room = None
                        self.current_room = str(data["room_name"])
                        if self.pending_join is None:
                            self._show_game()
                    else:
                        leaving = self.pending_action == "leave"
                        lost_session = self._resume_room is not None and not self.game.result
                        self.current_room = None
                        self._resume_room = None
                        self.pending_join = None
                        if not leaving:
                            self.pending_action = None
                            self.notice = (SESSION_LOST_NOTICE if lost_session else self._result_text() or self.notice)
                        if self._result_board is None:
                            if self.page != "menu":
                                self._show_rooms()
                        elif self._result_remaining == 0:
                            self._finish_result_view()
                elif kind in ("start", "restore"):
                    self._cancel_result_view()
                    self._show_game()
                elif kind == "end" and self.page == "game":
                    self._update_game()
                    self._draw_board()
                    winner = str(data["symbol"]) if data["result"] == "WIN" else None
                    self._begin_result_view(winner, cancelled=data["result"] == "CANCEL",
                                            inactive=str(data.get("symbol", "")))
                if kind == "timer":
                    self._ensure_network_poll()
                self._refresh()
        except (ValueError, KeyError, AttributeError) as exc:
            self.notice = f"Invalid server game state: {exc}. Connection closed."
            logger.warning("protocol_disconnect kind=%s reason=%s", kind, exc)
            self._close_client()
            # Stop this already-drained batch as well as the socket worker.
            self.client = None
            self._handle_status({"state": "manual"})

    def _reconnect(self) -> None:
        """Reconnect button: connect again with the last used settings."""
        self._recovery_deadline = None
        self.pending_action = self.pending_join = None
        if self.page == "game":
            for key, variable in self.form_vars.items():
                variable.set(self.settings[key])
        else:
            self._show_login()
        self._connect()

    def _begin_result_view(self, winner, *, local=False, cancelled=False, inactive=""):
        """Show the result next to the final board; it closes after five seconds."""
        if self._result_board is not None:
            return
        self._result_board = tuple(tuple(row) for row in self.game.board)
        self.canvas.configure(cursor="")
        self._result_remaining = 5
        title = ("Game annulled" if cancelled else "Draw" if winner is None else "You win!"
                 if not local and winner == self.game.symbol else f"{winner} wins!")
        self.result_mark.configure(text="—" if cancelled else winner or "=", text_color=CORAL if winner == "X" else INK)
        self.result_title.configure(text=title)
        detail = ("No winner this round." if winner is None else
                  "Five in a row." if winning_segment(self._result_board) else "Round complete.")
        if cancelled:
            detail = (f"Player {inactive} was inactive for 60 seconds. No winner this round."
                      if self.game.result_reason == "INACTIVE" else
                      "Both players disconnected. The reconnection time expired.")
        elif self.game.result_reason == "DISCONNECTED":
            detail = "The opponent did not reconnect within 60 seconds." if winner == self.game.symbol else (
                "You did not reconnect within 60 seconds.")
        self.result_detail.configure(text=detail)
        self.result_back_button.configure(state="normal")
        for control in self._game_controls:
            control.grid_remove()
        self.result_card.grid(row=0, column=0, sticky="ew", padx=12, pady=12)
        self.result_countdown.configure(text="Returning to rooms in 5…")
        self.result_back_button.focus_set()
        self._result_timer = self.after(1000, self._tick_result_view)

    def _tick_result_view(self):
        """Count down the seconds on the result card."""
        self._result_timer = None
        if self._closing or self._result_board is None or self.page != "game":
            return
        self._result_remaining -= 1
        if self._result_remaining <= 0:
            self._finish_result_view()
        else:
            self.result_countdown.configure(text=f"Returning to rooms in {self._result_remaining}…")
            self._result_timer = self.after(1000, self._tick_result_view)

    def _cancel_result_view(self):
        """Remove the result card and bring back the game controls."""
        if self._result_timer is not None:
            self.after_cancel(self._result_timer)
            self._result_timer = None
        self._result_board = None
        self._result_remaining = 0
        self._clock_snapshot = None
        self.result_card.grid_remove()
        for control in self._game_controls:
            control.grid()

    def _finish_result_view(self):
        """Go to the room list, or wait until the server moves the player there."""
        if self._result_board is None:
            return
        if self._result_timer is not None:
            self.after_cancel(self._result_timer)
            self._result_timer = None
        self._result_remaining = 0
        if self.game.room_id != -1:
            self.result_countdown.configure(text="Waiting for server…")
            self.result_back_button.configure(state="disabled")
            return
        self.notice = ""
        self._show_rooms()
        self._request_rooms()

    def _disconnect(self) -> None:
        """Close the connection, forget the game and show the login form."""
        self._close_client()
        self.client = None
        self._pending_connect = None
        self.game = GameState()
        self.rooms = ()
        self.current_room = None
        self._resume_room = None
        self._recovery_deadline = None
        self.pending_action = self.pending_join = None
        self.connection_state = "disconnected"
        self.notice = ""
        self._set_connection_text("Disconnected", MUTED)
        self._show_login()

    def _change_name(self) -> None:
        """Disconnect and empty the name field."""
        self.settings["name"] = ""
        self._disconnect()

    def _close(self) -> None:
        """Stop the timers and the network thread, then close the window."""
        self._closing = True
        self._cancel_result_view()
        self._pending_connect = None
        self._close_client()
        if self._closing_client:
            self._closing_client.close()
        self.canvas.pause()
        for callback in (self._network_timer, self._canvas_redraw, self._layout_timer):
            if callback is not None:
                self.after_cancel(callback)
        self.destroy()
        ctk.set_widget_scaling(1.0)


def main(argv: list[str] | None = None) -> None:
    """Open the journal and run the window until it is closed."""
    if argv is not None:
        _parse_args(argv)
    configure_logging()
    logger.info("application_started")
    try:
        app = TicTacToeApp()
        app.mainloop()
    finally:
        logger.info("application_stopped")
        close_logging()


if __name__ == "__main__":
    main()
