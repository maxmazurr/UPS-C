"""Single-threaded socket worker and bounded event/command seam for the GUI.

File: client/network.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""

from __future__ import annotations

from dataclasses import dataclass
import queue
import select
import socket
import threading
import time

from .event_log import logger

from .protocol import (
    MAX_BUFFER,
    OPPONENT_STATUS_ACKS,
    FrameDecoder,
    ProtocolError,
    ServerEvent,
    encode_frame,
    is_recognized_server_event,
    parse_server_frame,
    validate_field,
)

INVALID_SERVER_MESSAGE_LIMIT = 3
PING_INTERVAL_SECONDS = 5.0
SILENCE_TIMEOUT_SECONDS = 15.0
AUTH_TIMEOUT_SECONDS = 10.0
REQUEST_TIMEOUT_SECONDS = 8.0


def _matches_pending_request(opcode: int, event: ServerEvent) -> bool:
    """True when an incoming server event answers a pending client request."""
    if opcode == 2:
        return event.kind == "room_list" or (event.kind == "ack" and event.opcode == 2)
    if opcode == 5:
        return (event.kind == "ack" and event.opcode == 5
                and str(event.data.get("message", "")) not in OPPONENT_STATUS_ACKS)
    return event.kind == "ack" and event.opcode == opcode


@dataclass(frozen=True)
class NetworkEvent:
    """Message for the GUI: a status change, an error or a server frame."""

    kind: str
    data: dict[str, object]


class NetworkClient:
    """Own one network thread. The Tk thread only calls methods and drains events."""

    def __init__(self, host: str, port: int) -> None:
        """Check the address and the port; start() opens the connection."""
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
        self._wake_r: socket.socket | None = None
        self._wake_w: socket.socket | None = None
        self._connected = False
        self._fatal_error: str | None = None
        self._login = ""
        self._password = ""
        self._display_name = ""
        self._register = False
        self._guest = False

    @property
    def connected(self) -> bool:
        """True from a successful login until the connection is lost."""
        with self._lock:
            return self._connected

    @property
    def fatal_error(self) -> str | None:
        """Set if the event queue overflowed because the GUI did not empty it."""
        with self._lock:
            return self._fatal_error

    @property
    def running(self) -> bool:
        """True while the network thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def start(
        self,
        login: str,
        password: str,
        display_name: str | None = None,
        register: bool = False,
        *, guest: bool = False,
    ) -> bool:
        """Check the login data and start the network thread; possible only once."""
        if self._thread is not None:
            return False
        self._login = validate_field(login, 32, "login")
        self._password = validate_field(password, 128, "password")
        self._register = bool(register)
        self._guest = guest
        if guest and (len(password) != 64 or any(ch not in '0123456789abcdef' for ch in password)):
            raise ValueError("invalid session key")
        if self._register:
            self._display_name = validate_field(display_name or "", 64, "display name")
        logger.info("connect_requested player=%r host=%r port=%d guest=%s",
                    self._login, self.host, self.port, self._guest)
        self._post("status", state="connecting")
        self._thread = threading.Thread(target=self._run, name="tictactoe-network", daemon=True)
        self._thread.start()
        return True

    def start_guest(self, name: str, key: str) -> bool:
        """Enter with a name and a session key instead of an account."""
        return self.start(name, key, guest=True)

    def drain_events(self, limit: int = 64) -> list[NetworkEvent]:
        """Take the waiting events without blocking; the GUI calls this regularly."""
        result: list[NetworkEvent] = []
        for _ in range(max(0, min(limit, 256))):
            try:
                result.append(self._events.get_nowait())
            except queue.Empty:
                break
        return result

    def _discard_commands(self) -> None:
        """Drop the unsent commands of a lost connection."""
        while True:
            try:
                self._commands.get_nowait()
            except queue.Empty:
                return

    def request_rooms(self) -> bool:
        """02 LIST: ask for the room list."""
        return self._send(2, "")

    def join_room(self, name: str) -> bool:
        """03 JOIN: ask to enter a room."""
        return self._send(3, validate_field(name, 16, "room name"))

    def leave_room(self, name: str) -> bool:
        """04 LEAVE: ask to leave a room."""
        return self._send(4, validate_field(name, 16, "room name"))

    def ready(self) -> bool:
        """05 READY: announce that the player wants to start."""
        return self._send(5, "READY")

    def move(self, row: int, column: int) -> bool:
        """05 MOVE: send a move; coordinates outside the board are refused here."""
        if type(row) is not int or type(column) is not int or not 0 <= row <= 9 or not 0 <= column <= 9:
            return False
        return self._send(5, f"MOVE;{row};{column}")

    def close(self) -> None:
        """Stop the network thread without waiting for its end."""
        if not self._stop.is_set():
            logger.info("connection_closed player=%r host=%r port=%d", self._login, self.host, self.port)
        self._stop.set()
        self._wake()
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
        # DNS/connect may still be in progress. The GUI waits asynchronously
        # for running to become false before starting a replacement worker.

    def _wake(self) -> None:
        """Interrupt select() so that a new command is sent at once."""
        with self._lock:
            wake = self._wake_w
        if wake is not None:
            try:
                wake.send(b"\x01")
            except OSError:
                pass

    def _send(self, opcode: int, payload: str) -> bool:
        """Queue a command; False if the client is offline or the queue is full."""
        with self._lock:
            if not self._connected or self._stop.is_set():
                return False
            try:
                self._commands.put_nowait((opcode, payload))
            except queue.Full:
                return False
        self._wake()
        return True

    def _post(self, kind: str, **data: object) -> bool:
        """Pass an event to the GUI; if its queue is full, stop the client."""
        if kind in ("status", "error"):
            # Do not log frame data or command payloads (LOGIN/GUEST contain secrets).
            details = {key: str(data[key])[:256] for key in
                       ("state", "reason", "message", "seconds", "restored") if key in data}
            logger.log(40 if kind == "error" else 20, "network %s player=%r details=%r",
                       kind, self._login, details)
        try:
            self._events.put_nowait(NetworkEvent(kind, data))
            return True
        except queue.Full:
            logger.error("network_event_overflow player=%r; connection stopped", self._login)
            with self._lock:
                self._fatal_error = "Too many network events; connection stopped"
                self._connected = False
            self._stop.set()
            return False

    def _set_socket(self, sock: socket.socket | None) -> None:
        """Share the current socket with close(), which runs in another thread."""
        with self._lock:
            self._socket = sock

    def _set_connected(self, value: bool) -> None:
        """Change the flag that the GUI thread reads."""
        with self._lock:
            self._connected = value

    def _run(self) -> None:
        """Network thread: connect, log in and exchange frames until close().

        Each pass of the outer loop is one connection. The inner loop waits in select()
        for server data, for a command from the GUI or for the next deadline: PING every
        5 s, 15 s of silence, 20 s for the login. After a failure it retries every second
        for 60 s and then leaves reconnecting to the player. An invalid server response
        ends the thread at once.
        """
        started = time.monotonic()
        ever_authenticated = False
        registration_done = not self._register
        retry_deadline: float | None = started + 60.0
        last_reason = "server_unavailable"
        attempt = 0
        wake_r: socket.socket | None = None
        wake_w: socket.socket | None = None
        try:
            wake_r, wake_w = socket.socketpair()
            wake_r.setblocking(False)
            wake_w.setblocking(False)
            with self._lock:
                self._wake_r, self._wake_w = wake_r, wake_w
        except OSError:
            for s in (wake_r, wake_w):
                if s is not None:
                    try:
                        s.close()
                    except OSError:
                        pass
            wake_r = wake_w = None

        try:
            while not self._stop.is_set():
                sock: socket.socket | None = None
                authenticated_here = False
                failure_reason = "server_unavailable"
                try:
                    connect_timeout = 3.0
                    if attempt > 0 and retry_deadline is not None:
                        remaining = retry_deadline - time.monotonic()
                        if remaining <= 0.0:
                            reason = "recovery_expired" if ever_authenticated else last_reason
                            self._post("status", state="manual", reason=reason, message="connection timed out")
                            return
                        connect_timeout = min(3.0, remaining)
                    attempt += 1
                    sock = socket.create_connection((self.host, self.port), timeout=connect_timeout)
                    if self._stop.is_set():
                        sock.close()
                        return
                    sock.setblocking(False)
                    self._set_socket(sock)
                    if self._stop.is_set():
                        return
                    decoder = FrameDecoder()
                    outgoing = bytearray()
                    expected_opcode = 7 if self._guest else 1 if registration_done else 0
                    if self._guest:
                        outgoing.extend(encode_frame(7, f"{self._login};{self._password}"))
                    elif registration_done:
                        outgoing.extend(encode_frame(1, f"{self._login};{self._password}"))
                    else:
                        outgoing.extend(
                            encode_frame(0, f"{self._login};{self._password};{self._display_name}")
                        )
                    auth_started = time.monotonic()
                    last_received = auth_started
                    next_ping = auth_started + PING_INTERVAL_SECONDS
                    invalid_messages = 0
                    pending_requests: list[tuple[int, float]] = []

                    while not self._stop.is_set():
                        now = time.monotonic()
                        auth_deadline = auth_started + AUTH_TIMEOUT_SECONDS
                        if retry_deadline is not None:
                            auth_deadline = min(auth_deadline, retry_deadline)
                        if authenticated_here and now - last_received > SILENCE_TIMEOUT_SECONDS:
                            failure_reason = "server_timeout"
                            raise TimeoutError("server is not responding")
                        if (authenticated_here and pending_requests
                                and now - pending_requests[0][1] >= REQUEST_TIMEOUT_SECONDS):
                            failure_reason = "request_timeout"
                            raise TimeoutError("server did not respond to the request")
                        if not authenticated_here and now >= auth_deadline:
                            failure_reason = "no_response"
                            raise TimeoutError("server did not confirm the connection")

                        if authenticated_here and now >= next_ping:
                            outgoing.extend(encode_frame(6, "PING"))
                            next_ping = now + PING_INTERVAL_SECONDS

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
                                pending_requests.append((opcode, now))

                        if authenticated_here:
                            next_deadline = min(next_ping, last_received + SILENCE_TIMEOUT_SECONDS)
                            if pending_requests:
                                next_deadline = min(next_deadline,
                                                    pending_requests[0][1] + REQUEST_TIMEOUT_SECONDS)
                        else:
                            next_deadline = auth_deadline
                        if wake_r is not None:
                            timeout = max(0.0, min(2.0, next_deadline - now))
                            read_list = [sock, wake_r]
                        else:
                            timeout = max(0.0, min(0.2, next_deadline - now))
                            read_list = [sock]
                        readable, writable, _ = select.select(
                            read_list, [sock] if outgoing else [], [], timeout
                        )
                        if wake_r is not None and wake_r in readable:
                            try:
                                while wake_r.recv(1024):
                                    pass
                            except (BlockingIOError, OSError):
                                pass
                        if sock in readable:
                            try:
                                chunk = sock.recv(4096)
                            except BlockingIOError:
                                chunk = None
                            if chunk == b"":
                                raise ConnectionError("connection closed by the server")
                            for frame in decoder.feed(chunk) if chunk is not None else ():
                                event = parse_server_frame(frame)
                                if not authenticated_here:
                                    last_received = time.monotonic()
                                    if retry_deadline is not None and last_received >= retry_deadline:
                                        failure_reason = "no_response"
                                        raise TimeoutError("server did not confirm the connection")
                                    if frame.opcode != expected_opcode or event.kind != "ack":
                                        raise ProtocolError("unexpected response before login")
                                    if not event.data["success"]:
                                        # After a network outage the server can retain the old
                                        # transport until its idle timeout. Retry only recovery.
                                        if ((ever_authenticated and expected_opcode == 1
                                             and event.data["message"] == "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT")
                                                or (self._guest and event.data["message"] == "SESSION_IN_USE")):
                                            failure_reason = "session_busy"
                                            raise ConnectionError("waiting for the previous connection to close")
                                        self._post("frame", event=event)
                                        self._post("status", state="auth_error", reason=event.data["message"])
                                        return
                                    message = str(event.data["message"])
                                    if expected_opcode == 0:
                                        if message not in ("REGISTER_OK", "REGISTER_SUCCESS"):
                                            self._post("frame", event=event)
                                            self._post("status", state="auth_error", reason=message)
                                            return
                                        registration_done = True
                                        self._post("frame", event=event)
                                        expected_opcode = 1
                                        login_frame = encode_frame(1, f"{self._login};{self._password}")
                                        if len(outgoing) + len(login_frame) > MAX_BUFFER:
                                            raise ProtocolError("client output buffer exceeded 64 KiB")
                                        outgoing.extend(login_frame)
                                        continue
                                    expected = ("GUEST_OK",) if self._guest else ("LOGIN_OK", "LOGIN_RECONNECT_OK")
                                    if message not in expected:
                                        self._post("frame", event=event)
                                        self._post("status", state="auth_error", reason=message)
                                        return
                                    authenticated_here = True
                                    self._set_connected(True)
                                    self._post(
                                        "status",
                                        state="connected",
                                        restored=ever_authenticated,
                                    )
                                    ever_authenticated = True
                                    retry_deadline = None
                                else:
                                    if not is_recognized_server_event(event):
                                        invalid_messages += 1
                                        logger.warning("unrecognized_server_event count=%d opcode=%d kind=%s",
                                                       invalid_messages, frame.opcode, event.kind)
                                        if invalid_messages >= INVALID_SERVER_MESSAGE_LIMIT:
                                            raise ProtocolError("too many unrecognized server messages")
                                        continue
                                    last_received = time.monotonic()
                                    for index, (req_opcode, _) in enumerate(pending_requests):
                                        if _matches_pending_request(req_opcode, event):
                                            del pending_requests[index]
                                            break
                                self._post("frame", event=event)
                        if writable:
                            try:
                                sent = sock.send(outgoing)
                            except BlockingIOError:
                                sent = None
                            if sent == 0:
                                raise ConnectionError("could not send data")
                            if sent is not None:
                                del outgoing[:sent]

                    if self._stop.is_set():
                        break
                    if not authenticated_here:
                        raise ConnectionError("sign-in did not complete")

                except ProtocolError as exc:
                    self._set_connected(False)
                    self._post("error", message=f"Invalid server response: {exc}")
                    self._post("status", state="manual", reason="protocol_error")
                    return
                except (OSError, TimeoutError, ConnectionError, ValueError) as exc:
                    self._set_connected(False)
                    if self._stop.is_set():
                        break
                    now = time.monotonic()
                    self._discard_commands()
                    last_reason = failure_reason
                    if retry_deadline is None:
                        retry_deadline = now + 60.0
                    remaining = retry_deadline - now
                    if remaining <= 0.0:
                        reason = "recovery_expired" if ever_authenticated else failure_reason
                        self._post("status", state="manual", reason=reason, message=str(exc))
                        return
                    if ever_authenticated:
                        self._post(
                            "status",
                            state="reconnecting",
                            reason=failure_reason,
                            seconds=max(0, int(remaining)),
                            message=str(exc),
                        )
                    else:
                        self._post("status", state="connecting", reason=failure_reason, message=str(exc))
                    self._stop.wait(min(1.0, remaining))
                finally:
                    self._set_connected(False)
                    self._set_socket(None)
                    if sock is not None:
                        try:
                            sock.close()
                        except OSError:
                            pass

            self._post("status", state="closed")
        finally:
            with self._lock:
                self._wake_r = self._wake_w = None
            for s in (wake_r, wake_w):
                if s is not None:
                    try:
                        s.close()
                    except OSError:
                        pass
