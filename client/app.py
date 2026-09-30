"""CustomTkinter client for the 10x10, five-in-a-row game."""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path

import customtkinter as ctk

if __package__:
    from .model import GameState
    from .network import NetworkClient
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from client.model import GameState
    from client.network import NetworkClient


BG = "#F7F5EF"
PANEL = "#FFFFFF"
INK = "#203331"
MUTED = "#71817D"
TEAL = "#168C83"
CORAL = "#E77868"
LINE = "#DCE5E1"


class TicTacToeApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("light")
        self.title("Пять в ряд")
        self.geometry("1120x790")
        self.minsize(900, 690)
        self.configure(fg_color=BG)

        self.client: NetworkClient | None = None
        self.game = GameState()
        self.rooms: tuple[object, ...] = ()
        self.current_room: str | None = None
        self.pending_join: str | None = None
        self.pending_action: str | None = None
        self.page = "login"
        self.connection_state = "disconnected"
        self.notice = ""
        self.credentials = {"host": "127.0.0.1", "port": "5000", "login": "", "password": "", "display_name": ""}
        self.form_vars: dict[str, tk.StringVar] = {}
        self._images: dict[str, tk.PhotoImage] = {}
        self._piece_images: dict[str, tk.PhotoImage] = {}
        self._piece_size = 0
        self._canvas_redraw: str | None = None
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
        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.grid(row=1, column=0, sticky="nsew", padx=38, pady=(10, 32))
        self._show_login()
        self.after(60, self._poll_network)
        self.protocol("WM_DELETE_WINDOW", self._close)

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=40, pady=(24, 6))
        header.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(header, text="ПЯТЬ В РЯД", text_color=INK,
                     font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, sticky="w")
        self.connection_label = ctk.CTkLabel(header, text="10 × 10 · первый до пяти",
                                              text_color=MUTED, font=ctk.CTkFont(size=13))
        self.connection_label.grid(row=0, column=1, sticky="w", padx=18)
        self.reconnect_button = ctk.CTkButton(
            header, text="Подключиться снова", width=154, command=self._reconnect,
            fg_color=TEAL, hover_color="#11756E", state="disabled",
        )
        self.disconnect_button = ctk.CTkButton(
            header, text="Отключиться", width=112, command=self._disconnect,
            fg_color="#E9EFEC", hover_color="#DCE7E2", text_color=INK,
        )
        self.change_button = ctk.CTkButton(
            header, text="Сменить аккаунт", width=132, command=self._change_account,
            fg_color="transparent", hover_color="#E9EFEC", text_color=INK,
        )

    def _header_actions(self) -> None:
        for button in (self.reconnect_button, self.disconnect_button, self.change_button):
            button.grid_remove()
        if self.client is None:
            return
        if self.connection_state == "manual":
            self.reconnect_button.configure(state="normal")
            self.reconnect_button.grid(row=0, column=2, padx=(0, 8))
        self.disconnect_button.grid(row=0, column=3, padx=(0, 8))
        self.change_button.grid(row=0, column=4)

    def _set_connection_text(self, text: str, color: str = MUTED) -> None:
        self.connection_label.configure(text=text, text_color=color)

    def _clear_body(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()

    def _show_login(self) -> None:
        self.page = "login"
        self._clear_body()
        card = ctk.CTkFrame(self.body, width=430, fg_color=PANEL, corner_radius=22, border_width=1, border_color=LINE)
        card.place(relx=0.5, rely=0.48, anchor="center")
        ctk.CTkLabel(card, text="Добро пожаловать", text_color=INK,
                     font=ctk.CTkFont(size=25, weight="bold")).pack(anchor="w", padx=32, pady=(30, 4))
        ctk.CTkLabel(card, text="Подключитесь к серверу и выберите комнату.", text_color=MUTED,
                     font=ctk.CTkFont(size=13)).pack(anchor="w", padx=32, pady=(0, 20))
        self.form_vars = {}
        fields = (("host", "Адрес сервера"), ("port", "Порт"), ("login", "Логин"),
                  ("password", "Пароль"), ("display_name", "Отображаемое имя · для регистрации"))
        for key, label in fields:
            ctk.CTkLabel(card, text=label, text_color=INK, font=ctk.CTkFont(size=12, weight="bold")) \
                .pack(anchor="w", padx=32, pady=(7, 4))
            value = tk.StringVar(value=self.credentials[key])
            self.form_vars[key] = value
            ctk.CTkEntry(card, textvariable=value, height=40, corner_radius=10,
                         show="•" if key == "password" else "") \
                .pack(fill="x", padx=32)
        self.form_notice = ctk.CTkLabel(card, text=self.notice, text_color=CORAL,
                                         wraplength=360, justify="left", font=ctk.CTkFont(size=12))
        self.form_notice.pack(anchor="w", padx=32, pady=(12, 0))
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(fill="x", padx=32, pady=(16, 30))
        self.login_button = ctk.CTkButton(actions, text="Войти", command=self._login,
                                          fg_color=TEAL, hover_color="#11756E", height=42)
        self.login_button.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.register_button = ctk.CTkButton(actions, text="Создать аккаунт", command=self._register_account,
                                             fg_color="#E9EFEC", hover_color="#DCE7E2",
                                             text_color=INK, height=42)
        self.register_button.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self._header_actions()

    def _read_form(self) -> bool:
        for key, variable in self.form_vars.items():
            self.credentials[key] = variable.get()
        try:
            port = int(self.credentials["port"])
            if not 1 <= port <= 65535:
                raise ValueError
        except ValueError:
            self.notice = "Введите порт от 1 до 65535."
            self._show_login()
            return False
        return True

    def _connect(self, register: bool) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
        if not self._read_form():
            return
        self.notice = ""
        try:
            client = NetworkClient(self.credentials["host"], int(self.credentials["port"]))
            client.start(self.credentials["login"], self.credentials["password"],
                         self.credentials["display_name"] or None, register)
        except (ValueError, OSError) as exc:
            self.notice = str(exc)
            self._show_login()
            return
        self.client = client
        self.connection_state = "connecting"
        self.pending_action = None
        self._set_connection_text("Подключение…", TEAL)
        self._header_actions()
        self.login_button.configure(state="disabled")
        self.register_button.configure(state="disabled")

    def _login(self) -> None:
        self._connect(False)

    def _register_account(self) -> None:
        self._connect(True)

    def _show_rooms(self) -> None:
        self.page = "rooms"
        self._clear_body()
        panel = ctk.CTkFrame(self.body, fg_color=PANEL, corner_radius=20, border_width=1, border_color=LINE)
        panel.pack(fill="both", expand=True, padx=120, pady=22)
        top = ctk.CTkFrame(panel, fg_color="transparent")
        top.pack(fill="x", padx=28, pady=(25, 10))
        ctk.CTkLabel(top, text="Комнаты", text_color=INK,
                     font=ctk.CTkFont(size=24, weight="bold")).pack(side="left")
        ctk.CTkButton(top, text="Обновить", width=105, command=self._request_rooms,
                      fg_color="#E9EFEC", hover_color="#DCE7E2", text_color=INK).pack(side="right")
        ctk.CTkLabel(panel, text="Выберите комнату и дождитесь соперника.", text_color=MUTED,
                     font=ctk.CTkFont(size=13)).pack(anchor="w", padx=30, pady=(0, 14))
        self.room_list = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        self.room_list.pack(fill="both", expand=True, padx=18, pady=(0, 14))
        self.room_notice = ctk.CTkLabel(panel, text=self.notice, text_color=CORAL,
                                         font=ctk.CTkFont(size=12))
        self.room_notice.pack(anchor="w", padx=30, pady=(0, 20))
        self._render_rooms()
        self._header_actions()

    def _render_rooms(self) -> None:
        if not hasattr(self, "room_list") or not self.room_list.winfo_exists():
            return
        for child in self.room_list.winfo_children():
            child.destroy()
        if not self.rooms:
            ctk.CTkLabel(self.room_list, text="Комнат пока нет. Нажмите «Обновить».",
                         text_color=MUTED, font=ctk.CTkFont(size=14)).pack(pady=32)
            return
        for room in self.rooms:
            row = ctk.CTkFrame(self.room_list, fg_color="#F8FAF8", corner_radius=12)
            row.pack(fill="x", padx=5, pady=5)
            ctk.CTkLabel(row, text=room.name, text_color=INK, width=150, anchor="w",
                         font=ctk.CTkFont(size=15, weight="bold")).pack(side="left", padx=(16, 6), pady=14)
            players = ", ".join(room.players) if room.players else "Свободна"
            ctk.CTkLabel(row, text=f"{room.count}/{room.capacity} · {players}", text_color=MUTED,
                         anchor="w", font=ctk.CTkFont(size=12)).pack(side="left", fill="x", expand=True)
            label = "Игра идёт" if room.has_game else "Войти"
            button = ctk.CTkButton(row, text=label, width=100, command=lambda name=room.name: self._join(name),
                                   fg_color=TEAL, hover_color="#11756E", state="disabled" if self.pending_action
                                   or room.has_game or room.count >= room.capacity
                                   or not self.client or not self.client.connected else "normal")
            button.pack(side="right", padx=12, pady=9)

    def _show_game(self) -> None:
        self.page = "game"
        self._clear_body()
        layout = ctk.CTkFrame(self.body, fg_color="transparent")
        layout.pack(fill="both", expand=True)
        layout.grid_columnconfigure(0, weight=1)
        layout.grid_rowconfigure(0, weight=1)
        board_panel = ctk.CTkFrame(layout, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE)
        board_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        board_panel.grid_rowconfigure(0, weight=1)
        board_panel.grid_columnconfigure(0, weight=1)
        self.canvas = tk.Canvas(board_panel, width=620, height=620, bg=BG, highlightthickness=0,
                                cursor="hand2")
        self.canvas.grid(row=0, column=0, sticky="nsew", padx=14, pady=14)
        self.canvas.bind("<Button-1>", self._board_click)
        self.canvas.bind("<Configure>", self._schedule_board_redraw)

        side = ctk.CTkFrame(layout, fg_color=PANEL, corner_radius=18, border_width=1, border_color=LINE,
                            width=290)
        side.grid(row=0, column=1, sticky="ns")
        side.grid_propagate(False)
        ctk.CTkLabel(side, text="КОМНАТА", text_color=MUTED,
                     font=ctk.CTkFont(size=11, weight="bold")).pack(anchor="w", padx=22, pady=(25, 4))
        self.room_title = ctk.CTkLabel(side, text=self.current_room or "Комната", text_color=INK,
                                       font=ctk.CTkFont(size=21, weight="bold"))
        self.room_title.pack(anchor="w", padx=22)
        ctk.CTkFrame(side, height=1, fg_color=LINE).pack(fill="x", padx=22, pady=18)
        self.game_status = ctk.CTkLabel(side, text="", text_color=INK, wraplength=240, justify="left",
                                        font=ctk.CTkFont(size=15, weight="bold"))
        self.game_status.pack(anchor="w", padx=22)
        self.opponent_status = ctk.CTkLabel(side, text="", text_color=MUTED, wraplength=240, justify="left",
                                            font=ctk.CTkFont(size=12))
        self.opponent_status.pack(anchor="w", padx=22, pady=(9, 0))
        self.ready_button = ctk.CTkButton(side, text="Готов", command=self._ready,
                                          fg_color=TEAL, hover_color="#11756E", height=44)
        self.ready_button.pack(fill="x", padx=22, pady=(26, 9))
        self.leave_button = ctk.CTkButton(side, text="Покинуть комнату", command=self._leave,
                                          fg_color="#E9EFEC", hover_color="#DCE7E2",
                                          text_color=INK, height=42)
        self.leave_button.pack(fill="x", padx=22)
        self.game_notice = ctk.CTkLabel(side, text=self.notice, text_color=CORAL, wraplength=240,
                                        justify="left", font=ctk.CTkFont(size=12))
        self.game_notice.pack(anchor="w", padx=22, pady=(16, 0))
        self._update_game()
        self._header_actions()

    def _update_game(self) -> None:
        if self.page != "game":
            return
        self.room_title.configure(text=self.current_room or self.game.room_name)
        if self.game.result:
            status = self.game.result
            color = TEAL if "Побед" in status else INK
        elif self.game.phase == "ACTIVE":
            status = ("Восстановление игры…" if self.game.turn is None else
                      "Ваш ход" if self.game.is_my_turn() else "Ход соперника")
            color = TEAL if self.game.is_my_turn() else INK
            if self.game.symbol:
                status += f" · вы играете {self.game.symbol}"
        elif self.game.phase == "PAUSED" or self.game.opponent_status in ("SHORT_LOSS", "LONG_LOSS", "DISCONNECTED"):
            status, color = "Пауза · ожидание соперника", CORAL
        else:
            status, color = "Ожидание игроков", INK
        self.game_status.configure(text=status, text_color=color)
        if self.game.phase == "WAITING":
            room = next((room for room in self.rooms if room.name == self.current_room), None)
            players = ", ".join(room.players) if room else self.game.opponent_login
            self.opponent_status.configure(
                text=f"Вы: {'готовы' if self.game.self_ready else 'не готовы'}\n"
                     f"Игроки: {players or 'ожидаем'}"
            )
        elif self.game.opponent_login:
            self.opponent_status.configure(text=f"Соперник: {self.game.opponent_login}")
        else:
            self.opponent_status.configure(text="")
        self.ready_button.configure(
            state="normal" if self.game.phase == "WAITING" and not self.game.self_ready
            and self.pending_action is None and self.client is not None and self.client.connected else "disabled"
        )
        self.leave_button.configure(
            state="normal" if self.pending_action is None and self.client is not None and self.client.connected else "disabled"
        )
        self.game_notice.configure(text=self.notice)
        self._draw_board()

    def _draw_board(self) -> None:
        if self.page != "game" or not self.canvas.winfo_exists():
            return
        canvas = self.canvas
        canvas.delete("all")
        width, height = max(1, canvas.winfo_width()), max(1, canvas.winfo_height())
        side = min(width, height) - 4
        left, top = (width - side) / 2, (height - side) / 2
        cell = side / 10
        piece_size = max(1, int(cell * .8))
        if piece_size != self._piece_size:
            self._piece_size = piece_size
            self._piece_images = {
                symbol: image.subsample(max(1, (max(image.width(), image.height()) + piece_size - 1) // piece_size))
                for symbol, image in self._images.items()
            }
        for index in range(11):
            offset = index * cell
            canvas.create_line(left + offset, top, left + offset, top + side, fill=LINE, width=1)
            canvas.create_line(left, top + offset, left + side, top + offset, fill=LINE, width=1)
        for row, values in enumerate(self.game.board):
            for column, symbol in enumerate(values):
                if symbol:
                    self._draw_piece(column, row, symbol, left, top, cell)

    def _draw_piece(self, column: int, row: int, symbol: str, left: float, top: float, cell: float) -> None:
        x, y = left + (column + 0.5) * cell, top + (row + 0.5) * cell
        image = self._piece_images.get(symbol)
        if image is not None:
            self.canvas.create_image(x, y, image=image)
        elif symbol == "X":
            radius = cell * 0.29
            self.canvas.create_line(x - radius, y - radius, x + radius, y + radius,
                                    fill=TEAL, width=max(3, int(cell * 0.09)), capstyle=tk.ROUND)
            self.canvas.create_line(x + radius, y - radius, x - radius, y + radius,
                                    fill=TEAL, width=max(3, int(cell * 0.09)), capstyle=tk.ROUND)
        else:
            radius = cell * 0.3
            self.canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                                    outline=CORAL, width=max(3, int(cell * 0.09)))

    def _schedule_board_redraw(self, _event: tk.Event) -> None:
        if self._canvas_redraw is None:
            self._canvas_redraw = self.after_idle(self._redraw_board)

    def _redraw_board(self) -> None:
        self._canvas_redraw = None
        self._draw_board()

    def _board_click(self, event: tk.Event) -> None:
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
        if self.client and self.client.connected:
            self.notice = ""
            if not self.client.request_rooms():
                self.notice = "Не удалось отправить запрос. Попробуйте ещё раз."
            if self.page == "rooms":
                self.room_notice.configure(text=self.notice)

    def _join(self, name: str) -> None:
        if self.pending_action or self.client is None or not self.client.connected:
            return
        self.pending_action = f"join:{name}"
        self.pending_join = name
        if not self.client.join_room(name):
            self.pending_action = self.pending_join = None
            self.notice = "Не удалось отправить запрос на вход."
        self._render_rooms()

    def _ready(self) -> None:
        if self.pending_action or self.client is None or not self.client.connected:
            return
        self.pending_action = "ready"
        if not self.client.ready():
            self.pending_action = None
            self.notice = "Не удалось отправить READY."
        self._update_game()

    def _leave(self) -> None:
        if self.pending_action or not self.current_room or self.client is None or not self.client.connected:
            return
        self.pending_action = "leave"
        if not self.client.leave_room(self.current_room):
            self.pending_action = None
            self.notice = "Не удалось отправить запрос на выход."
        self._update_game()

    def _poll_network(self) -> None:
        client = self.client
        if client is not None:
            if client.fatal_error:
                if self.connection_state != "manual":
                    self.notice = client.fatal_error
                    client.close()
                    self._handle_status({"state": "manual"})
                return self.after(60, self._poll_network)
            for item in client.drain_events():
                if client is not self.client:
                    break
                if item.kind == "status":
                    self._handle_status(item.data)
                elif item.kind == "error":
                    self.notice = str(item.data.get("message", "Ошибка соединения"))
                elif item.kind == "frame":
                    self._handle_frame(item.data["event"])
        if self.winfo_exists():
            self.after(60, self._poll_network)

    def _handle_status(self, data: dict[str, object]) -> None:
        state = str(data.get("state", ""))
        if state == "closed" and self.connection_state == "manual":
            return
        self.connection_state = state
        message = str(data.get("message", ""))
        if state == "connected":
            # LOGIN_OK can precede the reconnect STATE/RESTORE/TURN batch.
            self.game.turn = None
            self.game.pending_move = None
            self._set_connection_text("Подключено", TEAL)
            self._request_rooms()
        elif state == "connecting":
            self._set_connection_text("Подключение…", TEAL)
        elif state == "reconnecting":
            self.pending_action = self.pending_join = None
            self.game.turn = None
            self.game.pending_move = None
            self._set_connection_text("Восстановление связи…", CORAL)
        elif state == "manual":
            self.game.turn = None
            self.game.pending_move = None
            self._set_connection_text("Нет соединения · можно подключиться снова", CORAL)
            if message:
                self.notice = message
        elif state == "auth_error":
            self.notice = self.notice or "Проверьте логин и пароль."
            self._set_connection_text("Ошибка входа", CORAL)
            if self.client:
                self.client.close()
            self.client = None
            self.game = GameState()
            self._show_login()
        elif state == "closed":
            self._set_connection_text("Отключено", MUTED)
        self._header_actions()
        if self.page == "game":
            self._update_game()
        elif self.page == "rooms" and hasattr(self, "room_notice"):
            self._render_rooms()
            self.room_notice.configure(text=self.notice)

    def _handle_frame(self, event: object) -> None:
        kind = event.kind
        data = event.data
        try:
            if kind == "room_list":
                self.rooms = tuple(data["rooms"])
                self._render_rooms()
                self._update_game()
                return
            if kind == "ack":
                self.game.apply(event)
                message = str(data.get("message", ""))
                if not data.get("success"):
                    self.notice = message
                    self.pending_action = None
                    if self.pending_join is not None:
                        self.pending_join = None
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
                if self.page == "game":
                    self._update_game()
                elif self.page == "rooms":
                    self._render_rooms()
                    self.room_notice.configure(text=self.notice)
                return
            if kind in ("state", "start", "restore", "turn", "update", "end"):
                self.game.apply(event)
                if kind == "state":
                    room_id = int(data["room_id"])
                    if room_id != -1:
                        self.current_room = str(data["room_name"])
                        if self.pending_join is None:
                            self._show_game()
                    elif self.pending_action != "leave":
                        self.current_room = None
                        self.pending_action = self.pending_join = None
                        self.notice = self.game.result or ""
                        self._show_rooms()
                elif kind in ("start", "restore"):
                    self._show_game()
                if self.page == "game":
                    self._update_game()
        except (ValueError, KeyError, AttributeError) as exc:
            self.notice = f"Не удалось обновить состояние игры: {exc}"
            if self.client:
                self.client.close()
            self._handle_status({"state": "manual"})
            if self.page == "game":
                self._update_game()

    def _reconnect(self) -> None:
        if self.client is not None:
            self.client.close()
        self.client = None
        self.pending_action = self.pending_join = None
        self._show_login()
        self._connect(False)

    def _disconnect(self) -> None:
        if self.client:
            self.client.close()
        self.client = None
        self.game = GameState()
        self.rooms = ()
        self.current_room = None
        self.pending_action = self.pending_join = None
        self.connection_state = "disconnected"
        self.notice = ""
        self._set_connection_text("Отключено", MUTED)
        self._show_login()

    def _change_account(self) -> None:
        self._disconnect()
        self.credentials["login"] = ""
        self.credentials["password"] = ""
        self.credentials["display_name"] = ""
        self._show_login()

    def _close(self) -> None:
        if self.client:
            self.client.close()
        self.destroy()


def main() -> None:
    app = TicTacToeApp()
    app.mainloop()


if __name__ == "__main__":
    main()
