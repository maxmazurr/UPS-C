"""Single-threaded socket worker and bounded event/command seam for the GUI."""

from __future__ import annotations

from dataclasses import dataclass
import queue
import select
import socket
import threading
import time

from .protocol import (
    MAX_BUFFER,
    FrameDecoder,
    ProtocolError,
    encode_frame,
    parse_server_frame,
    validate_field,
)


@dataclass(frozen=True)
class NetworkEvent:
    kind: str
    data: dict[str, object]


class NetworkClient:
    """Own one network thread. The Tk thread only calls methods and drains events."""

    def __init__(self, host: str, port: int) -> None:
        host = host.strip()
        if not host or len(host) > 253 or any(ord(ch) < 0x21 or ord(ch) > 0x7E for ch in host):
            raise ValueError("server address must be printable ASCII")
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise ValueError("port must be from 1 through 65535")
        self.host = host
        self.port = port
        self._events: queue.Queue[NetworkEvent] = queue.Queue(maxsize=256)
        self._commands: queue.Queue[tuple[int, str]] = queue.Queue(maxsize=64)
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._socket: socket.socket | None = None
        self._connected = False
        self._fatal_error: str | None = None
        self._login = ""
        self._password = ""
        self._display_name = ""
        self._register = False

    @property
    def connected(self) -> bool:
        with self._lock:
            return self._connected

    @property
    def fatal_error(self) -> str | None:
        with self._lock:
            return self._fatal_error

    def start(
        self,
        login: str,
        password: str,
        display_name: str | None = None,
        register: bool = False,
    ) -> bool:
        if self._thread is not None:
            return False
        self._login = validate_field(login, 32, "login")
        self._password = validate_field(password, 128, "password")
        self._register = bool(register)
        if self._register:
            self._display_name = validate_field(display_name or "", 64, "display name")
        self._post("status", state="connecting")
        self._thread = threading.Thread(target=self._run, name="tictactoe-network", daemon=True)
        self._thread.start()
        return True

    def drain_events(self, limit: int = 64) -> list[NetworkEvent]:
        result: list[NetworkEvent] = []
        for _ in range(max(0, min(limit, 256))):
            try:
                result.append(self._events.get_nowait())
            except queue.Empty:
                break
        return result

    def _discard_commands(self) -> None:
        while True:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                return

    def request_rooms(self) -> bool:
        return self._send(2, "")

    def join_room(self, name: str) -> bool:
        return self._send(3, validate_field(name, 16, "room name"))

    def leave_room(self, name: str) -> bool:
        return self._send(4, validate_field(name, 16, "room name"))

    def ready(self) -> bool:
        return self._send(5, "READY")

    def move(self, row: int, column: int) -> bool:
        if type(row) is not int or type(column) is not int or not 0 <= row <= 9 or not 0 <= column <= 9:
            return False
        return self._send(5, f"MOVE;{row};{column}")

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            sock = self._socket
            self._connected = False
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=0.2)

    def _send(self, opcode: int, payload: str) -> bool:
        with self._lock:
            if not self._connected or self._stop.is_set():
                return False
            try:
                self._commands.put_nowait((opcode, payload))
                return True
            except queue.Full:
                return False

    def _post(self, kind: str, **data: object) -> bool:
        try:
            self._events.put_nowait(NetworkEvent(kind, data))
            return True
        except queue.Full:
            with self._lock:
                self._fatal_error = "Слишком много сетевых событий; соединение остановлено"
                self._connected = False
            self._stop.set()
            return False

    def _set_socket(self, sock: socket.socket | None) -> None:
        with self._lock:
            self._socket = sock

    def _set_connected(self, value: bool) -> None:
        with self._lock:
            self._connected = value

    def _run(self) -> None:
        started = time.monotonic()
        ever_authenticated = False
        registration_done = not self._register
        reconnect_deadline: float | None = None

        while not self._stop.is_set():
            sock: socket.socket | None = None
            authenticated_here = False
            try:
                sock = socket.create_connection((self.host, self.port), timeout=3.0)
                if self._stop.is_set():
                    sock.close()
                    return
                sock.setblocking(False)
                self._set_socket(sock)
                if self._stop.is_set():
                    return
                decoder = FrameDecoder()
                outgoing = bytearray()
                expected_opcode = 1 if registration_done else 0
                if registration_done:
                    outgoing.extend(encode_frame(1, f"{self._login};{self._password}"))
                else:
                    outgoing.extend(
                        encode_frame(0, f"{self._login};{self._password};{self._display_name}")
                    )
                auth_started = time.monotonic()
                last_received = auth_started
                next_ping = auth_started + 5.0

                while not self._stop.is_set():
                    now = time.monotonic()
                    if authenticated_here and now - last_received > 15.0:
                        raise TimeoutError("сервер не отвечает")
                    if not authenticated_here and now - auth_started > 20.0:
                        raise TimeoutError("сервер не подтвердил вход")

                    if authenticated_here and now >= next_ping:
                        outgoing.extend(encode_frame(6, "PING"))
                        next_ping = now + 5.0

                    if authenticated_here:
                        while True:
                            try:
                                opcode, payload = self._commands.get_nowait()
                            except queue.Empty:
                                break
                            encoded = encode_frame(opcode, payload)
                            if len(outgoing) + len(encoded) > MAX_BUFFER:
                                raise ProtocolError("client output buffer exceeded 64 KiB")
                            outgoing.extend(encoded)

                    readable, writable, _ = select.select(
                        [sock], [sock] if outgoing else [], [], 0.2
                    )
                    if readable:
                        try:
                            chunk = sock.recv(4096)
                        except BlockingIOError:
                            chunk = None
                        if chunk == b"":
                            raise ConnectionError("соединение закрыто сервером")
                        for frame in decoder.feed(chunk) if chunk is not None else ():
                            event = parse_server_frame(frame)
                            last_received = time.monotonic()
                            if not authenticated_here:
                                if frame.opcode != expected_opcode or event.kind != "ack":
                                    raise ProtocolError("unexpected response before login")
                                if not event.data["success"]:
                                    # After a network outage the server can retain the old
                                    # transport until its idle timeout. Retry only recovery.
                                    if (ever_authenticated and expected_opcode == 1
                                            and event.data["message"] ==
                                            "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT"):
                                        raise ConnectionError("ожидание завершения старого соединения")
                                    self._post("frame", event=event)
                                    self._post("status", state="auth_error")
                                    return
                                message = str(event.data["message"])
                                if expected_opcode == 0:
                                    if message not in ("REGISTER_OK", "REGISTER_SUCCESS"):
                                        self._post("frame", event=event)
                                        self._post("status", state="auth_error")
                                        return
                                    registration_done = True
                                    self._post("frame", event=event)
                                    expected_opcode = 1
                                    login_frame = encode_frame(1, f"{self._login};{self._password}")
                                    if len(outgoing) + len(login_frame) > MAX_BUFFER:
                                        raise ProtocolError("client output buffer exceeded 64 KiB")
                                    outgoing.extend(login_frame)
                                    continue
                                if message not in ("LOGIN_OK", "LOGIN_RECONNECT_OK"):
                                    self._post("frame", event=event)
                                    self._post("status", state="auth_error")
                                    return
                                authenticated_here = True
                                self._set_connected(True)
                                self._post(
                                    "status",
                                    state="connected",
                                    restored=ever_authenticated,
                                )
                                ever_authenticated = True
                                reconnect_deadline = None
                            self._post("frame", event=event)
                    if writable:
                        try:
                            sent = sock.send(outgoing)
                        except BlockingIOError:
                            sent = None
                        if sent == 0:
                            raise ConnectionError("не удалось отправить данные")
                        if sent is not None:
                            del outgoing[:sent]

                if self._stop.is_set():
                    break
                if not authenticated_here:
                    raise ConnectionError("вход не завершён")

            except ProtocolError as exc:
                self._set_connected(False)
                self._post("error", message=f"Некорректный ответ сервера: {exc}")
                self._post("status", state="manual")
                return
            except (OSError, TimeoutError, ConnectionError, ValueError) as exc:
                self._set_connected(False)
                if self._stop.is_set():
                    break
                now = time.monotonic()
                self._discard_commands()
                if ever_authenticated:
                    if reconnect_deadline is None:
                        reconnect_deadline = now + 60.0
                    if now >= reconnect_deadline:
                        self._post("status", state="manual", message=str(exc))
                        return
                    self._post(
                        "status",
                        state="reconnecting",
                        seconds=max(0, int(reconnect_deadline - now)),
                    )
                elif now - started >= 60.0:
                    self._post("status", state="manual", message=str(exc))
                    return
                else:
                    self._post("status", state="connecting", message=str(exc))
                self._stop.wait(1.0)
            finally:
                self._set_connected(False)
                self._set_socket(None)
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass

        self._post("status", state="closed")

