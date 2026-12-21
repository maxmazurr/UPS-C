"""Strict, dependency-free codec for the server's HHTTT TCP protocol.

File: client/protocol.py
Author: Maksym Mazur
Project: KIV/UPS - Network Tic-Tac-Toe (10x10, five-in-a-row)
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re


MAGIC = b"HHTTT"
HEADER_SIZE = 11
MAX_PAYLOAD = 9999
MAX_BUFFER = 65536
_DIGITS = re.compile(r"^[0-9]+$")
_FIELD_FORBIDDEN = ";[],"
KNOWN_OPCODES = frozenset(range(8))
OPPONENT_STATUS_ACKS = frozenset({
    "OPP_SHORT_LOSS",
    "OPP_LONG_LOSS",
    "OPP_BACK",
    "OPP_DISCONNECTED",
})
KNOWN_ACK_CODES = frozenset({
    "REGISTER_OK",
    "REGISTER_SUCCESS",
    "LOGIN_OK",
    "LOGIN_RECONNECT_OK",
    "GUEST_OK",
    "JOIN_OK",
    "LEAVE_OK",
    "READY_OK",
    "MOVE_OK",
    "PONG",
    "USER_ALREADY_LOGGED_IN",
    "USER_ALREADY_EXISTS",
    "REGISTRATION_LIMIT_REACHED",
    "REGISTRATION_FULL",
    "USER_NOT_FOUND",
    "INVALID_CREDENTIALS",
    "USER_HAS_ALREADY_LOGGED_IN_VIA_ANOTHER_CLIENT",
    "NAME_IN_USE",
    "SESSION_IN_USE",
    "SERVER_FULL",
    "UNAUTHORIZED",
    "RATE_LIMITED",
    "LOBBY_NOT_FOUND",
    "YOU_ARE_ALREADY_IN_ANOTHER_LOBBY",
    "LOBBY_IS_FULL",
    "USER_NOT_IN_LOBBY",
    "GAME_ALREADY_STARTED",
    "GAME_NOT_STARTED",
    "NOT_YOUR_TURN",
    "INVALID_MOVE",
    "UNKNOWN_GAME_SUBTYPE",
    "INVALID_PING_FORMAT",
    "INVALID_MESSAGE_FORMAT",
    "UNKNOWN_OPCODE",
}) | OPPONENT_STATUS_ACKS


class ProtocolError(ValueError):
    """Raised when a frame or a known server event is malformed."""


@dataclass(frozen=True)
class Frame:
    """One message without its header and final LF."""

    opcode: int
    payload: str


@dataclass(frozen=True)
class Room:
    """One room from the room list."""

    index: int
    name: str
    players: tuple[str, ...]
    count: int
    capacity: int
    has_game: bool


@dataclass(frozen=True)
class ServerEvent:
    """A checked server message: its kind and named values."""

    kind: str
    opcode: int
    data: dict[str, object] = field(default_factory=dict)


def validate_field(value: str, limit: int, label: str = "field") -> str:
    """Validate one protocol field and return it unchanged."""
    if not isinstance(value, str) or not value:
        raise ValueError(f"{label} is required")
    try:
        encoded = value.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError(f"{label} must use ASCII characters") from exc
    if len(encoded) > limit:
        raise ValueError(f"{label} is longer than {limit} bytes")
    if value != value.strip() or any(ch in _FIELD_FORBIDDEN for ch in value):
        raise ValueError(f"{label} contains unsupported characters or spacing")
    if any(ord(ch) < 0x20 or ord(ch) > 0x7E for ch in value):
        raise ValueError(f"{label} must use printable ASCII characters")
    return value


def encode_frame(opcode: int, payload: str = "") -> bytes:
    """Build a client frame: HHTTT, opcode, length and a printable ASCII payload."""
    if not isinstance(opcode, int) or isinstance(opcode, bool) or not 0 <= opcode <= 99:
        raise ValueError("opcode must be an integer from 0 through 99")
    if not isinstance(payload, str):
        raise ValueError("payload must be text")
    try:
        body = payload.encode("ascii")
    except UnicodeEncodeError as exc:
        raise ValueError("payload must use ASCII characters") from exc
    if len(body) > MAX_PAYLOAD:
        raise ValueError(f"payload exceeds {MAX_PAYLOAD} bytes")
    if any(byte < 0x20 or byte > 0x7E for byte in body):
        raise ValueError("payload must contain printable ASCII only")
    return MAGIC + f"{opcode:02d}{len(body):04d}".encode("ascii") + body


class FrameDecoder:
    """Incremental decoder for server frames, including their trailing LF."""

    def __init__(self) -> None:
        """Start with no received bytes."""
        self._buffer = bytearray()

    @property
    def buffered_bytes(self) -> int:
        """Number of received bytes that do not form a complete frame yet."""
        return len(self._buffer)

    def feed(self, data: bytes) -> list[Frame]:
        """Add bytes and return the complete frames; malformed data raises ProtocolError."""
        if not isinstance(data, bytes):
            raise TypeError("frame input must be bytes")
        if len(self._buffer) + len(data) > MAX_BUFFER:
            raise ProtocolError("server input buffer exceeded 64 KiB")
        self._buffer.extend(data)
        frames: list[Frame] = []

        while True:
            if len(self._buffer) < len(MAGIC):
                break
            if self._buffer[:5] != MAGIC:
                raise ProtocolError("invalid frame magic")
            if len(self._buffer) < HEADER_SIZE:
                break

            header = self._buffer[5:HEADER_SIZE]
            if any(byte < 0x30 or byte > 0x39 for byte in header):
                raise ProtocolError("opcode and payload length must be decimal ASCII")
            opcode = int(header[:2])
            length = int(header[2:])
            if length > MAX_PAYLOAD:
                raise ProtocolError("payload length exceeds 9999 bytes")

            frame_size = HEADER_SIZE + length + 1
            if len(self._buffer) < frame_size:
                break
            if self._buffer[HEADER_SIZE + length] != 0x0A:
                raise ProtocolError("server frame is missing its trailing LF")

            payload_bytes = bytes(self._buffer[HEADER_SIZE : HEADER_SIZE + length])
            if any(byte < 0x20 or byte > 0x7E for byte in payload_bytes):
                raise ProtocolError("payload contains non-printable or non-ASCII bytes")
            payload = payload_bytes.decode("ascii")
            del self._buffer[:frame_size]
            frames.append(Frame(opcode, payload))

        if len(self._buffer) > MAX_BUFFER:
            raise ProtocolError("server input buffer exceeded 64 KiB")
        return frames


def _strict_int(value: str, label: str, minimum: int, maximum: int) -> int:
    """Number in the given range, written only with digits."""
    if len(value) > 10 or not _DIGITS.fullmatch(value):
        raise ProtocolError(f"invalid {label}")
    number = int(value)
    if not minimum <= number <= maximum:
        raise ProtocolError(f"{label} is outside its allowed range")
    return number


def _validate_response_field(value: str, limit: int, label: str, allow_empty: bool = False) -> str:
    """Check a text from the server; a bad one is a protocol error."""
    if allow_empty and value == "":
        return value
    try:
        return validate_field(value, limit, label)
    except ValueError as exc:
        raise ProtocolError(str(exc)) from exc


def parse_room_list(payload: str) -> tuple[Room, ...]:
    """Parse MENU[...] without accepting stray text or malformed brackets."""
    if not payload.startswith("1;MENU[") or not payload.endswith("]"):
        raise ProtocolError("invalid room-list envelope")
    body = payload[7:-1]
    if body in ("", "NO_LOBBIES"):
        return ()

    rooms: list[Room] = []
    offset = 0
    while offset < len(body):
        if not body.startswith("LOBBY[", offset):
            raise ProtocolError("unexpected text in room list")
        close = body.find("]", offset + 6)
        if close < 0 or "[" in body[offset + 6 : close]:
            raise ProtocolError("malformed room entry")
        fields = body[offset + 6 : close].split(";")
        if len(fields) != 5:
            raise ProtocolError("room entry must contain five fields")

        index = _strict_int(fields[0], "room index", 0, 9999)
        name = _validate_response_field(fields[1], 16, "room name")
        count_fields = fields[2].split("/")
        if len(count_fields) != 2:
            raise ProtocolError("invalid room player count")
        count = _strict_int(count_fields[0], "player count", 0, 1024)
        capacity = _strict_int(count_fields[1], "room capacity", 1, 1024)
        if count > capacity:
            raise ProtocolError("room player count exceeds capacity")
        if fields[3] not in ("0", "1"):
            raise ProtocolError("invalid room game flag")
        if fields[4] == "":
            players: tuple[str, ...] = ()
        else:
            names = fields[4].split(",")
            players = tuple(_validate_response_field(n, 64, "player name") for n in names)
        if len(players) != count:
            raise ProtocolError("room player names do not match player count")
        if any(room.index == index or room.name == name for room in rooms):
            raise ProtocolError("duplicate room")
        if len(rooms) >= 32:
            raise ProtocolError("too many rooms")
        rooms.append(Room(index, name, players, count, capacity, fields[3] == "1"))
        offset = close + 1
        if offset < len(body):
            if body[offset] != ";":
                raise ProtocolError("room entries must be separated by semicolons")
            offset += 1
            if offset == len(body):
                raise ProtocolError("room list has a trailing separator")
    return tuple(rooms)


def parse_server_frame(frame: Frame) -> ServerEvent:
    """Validate a known response/event; preserve unknown valid opcodes as ignorable."""
    payload = frame.payload
    if frame.opcode == 2 and payload.startswith("1;MENU["):
        return ServerEvent("room_list", frame.opcode, {"rooms": parse_room_list(payload)})

    if payload.startswith("1;") or payload.startswith("0;"):
        success = payload[0] == "1"
        message = payload[2:]
        if not re.fullmatch(r"[A-Z][A-Z0-9_]*", message):
            raise ProtocolError("invalid acknowledgement code")
        return ServerEvent(
            "ack",
            frame.opcode,
            {"success": success, "message": message},
        )

    if frame.opcode != 5:
        return ServerEvent("unknown", frame.opcode, {})

    parts = payload.split(";")
    subtype = parts[0]
    if subtype == "STATE":
        if len(parts) != 8:
            raise ProtocolError("STATE must contain seven fields")
        room_id = parts[1]
        room_number = -1 if room_id == "-1" else _strict_int(room_id, "room id", 0, 9999)
        room_name = _validate_response_field(parts[2], 16, "room name")
        if parts[3] not in ("0", "1") or parts[5] not in ("0", "1"):
            raise ProtocolError("STATE ready flags must be 0 or 1")
        opponent = _validate_response_field(parts[4], 32, "opponent login", allow_empty=True)
        if parts[6] not in ("NONE", "ONLINE", "SHORT_LOSS", "LONG_LOSS", "DISCONNECTED"):
            raise ProtocolError("invalid STATE opponent status")
        if parts[7] not in ("WAITING", "ACTIVE", "PAUSED"):
            raise ProtocolError("invalid STATE phase")
        if room_number == -1 and room_name != "GENERAL":
            raise ProtocolError("general state must use the GENERAL room name")
        return ServerEvent(
            "state",
            frame.opcode,
            {
                "room_id": room_number,
                "room_name": room_name,
                "self_ready": parts[3] == "1",
                "opponent_login": opponent,
                "opponent_ready": parts[5] == "1",
                "opponent_status": parts[6],
                "phase": parts[7],
            },
        )

    if subtype == "START" or subtype == "RESTORE":
        if len(parts) != 2 or parts[1] not in ("X", "O"):
            raise ProtocolError(f"invalid {subtype} event")
        return ServerEvent(subtype.lower(), frame.opcode, {"symbol": parts[1]})
    if subtype == "TURN":
        if len(parts) != 2 or parts[1] not in ("X", "O"):
            raise ProtocolError("invalid TURN event")
        return ServerEvent("turn", frame.opcode, {"symbol": parts[1]})
    if subtype == "TIMER":
        if len(parts) != 4 or parts[1] not in ("TURN", "RECONNECT") or parts[2] not in ("X", "O"):
            raise ProtocolError("invalid TIMER event")
        milliseconds = _strict_int(parts[3], "timer milliseconds", 0, 60000)
        return ServerEvent("timer", frame.opcode, {
            "timer": parts[1], "symbol": parts[2], "milliseconds": milliseconds,
        })
    if subtype == "UPDATE":
        if len(parts) != 4:
            raise ProtocolError("UPDATE must contain row, column and symbol")
        row = _strict_int(parts[1], "row", 0, 9)
        column = _strict_int(parts[2], "column", 0, 9)
        if parts[3] not in ("X", "O"):
            raise ProtocolError("invalid UPDATE symbol")
        return ServerEvent("update", frame.opcode, {"row": row, "column": column, "symbol": parts[3]})
    # Additive timeout event: older clients ignore it and still process GENERAL.
    if subtype == "RESULT":
        if parts == ["RESULT", "CANCEL", "DISCONNECTED"]:
            return ServerEvent("end", frame.opcode, {"result": "CANCEL", "reason": "DISCONNECTED"})
        if len(parts) == 4 and parts[1:3] == ["CANCEL", "INACTIVE"] and parts[3] in ("X", "O"):
            return ServerEvent("end", frame.opcode, {
                "result": "CANCEL", "reason": "INACTIVE", "symbol": parts[3],
            })
        if len(parts) == 4 and parts[1] == "WIN" and parts[2] in ("X", "O") and parts[3] == "DISCONNECTED":
            return ServerEvent("end", frame.opcode, {
                "result": "WIN", "symbol": parts[2], "reason": "DISCONNECTED",
            })
        raise ProtocolError("invalid RESULT event")
    if subtype == "END":
        if parts == ["END", "DRAW"]:
            return ServerEvent("end", frame.opcode, {"result": "DRAW"})
        if len(parts) == 3 and parts[1] == "WIN" and parts[2] in ("X", "O"):
            return ServerEvent("end", frame.opcode, {"result": "WIN", "symbol": parts[2]})
        raise ProtocolError("invalid END event")

    # A well-framed printable-ASCII event unknown to this client is tagged for counting.
    return ServerEvent("unknown", frame.opcode, {"subtype": subtype})


def is_recognized_server_event(event: ServerEvent) -> bool:
    """Return True only for known server events and documented ACK codes/opcodes."""
    if event.kind == "unknown":
        return False
    if event.kind == "ack":
        return (event.opcode in KNOWN_OPCODES
                and str(event.data.get("message", "")) in KNOWN_ACK_CODES)
    return True

