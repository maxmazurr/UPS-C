import unittest

from client.model import GameState
from client.protocol import (
    Frame,
    FrameDecoder,
    ProtocolError,
    encode_frame,
    parse_server_frame,
)


def server_frame(opcode: int, payload: str) -> bytes:
    return encode_frame(opcode, payload) + b"\n"


class FrameTests(unittest.TestCase):
    def test_fragmented_and_coalesced_server_frames(self) -> None:
        decoder = FrameDecoder()
        stream = server_frame(1, "1;LOGIN_OK") + server_frame(2, "1;MENU[]")
        self.assertEqual(decoder.feed(stream[:4]), [])
        self.assertEqual(decoder.feed(stream[4:17]), [])
        frames = decoder.feed(stream[17:])
        self.assertEqual(frames, [Frame(1, "1;LOGIN_OK"), Frame(2, "1;MENU[]")])
        self.assertEqual(decoder.buffered_bytes, 0)

    def test_requires_server_lf_outside_declared_payload(self) -> None:
        decoder = FrameDecoder()
        with self.assertRaises(ProtocolError):
            decoder.feed(encode_frame(1, "1;LOGIN_OK") + b"X")

    def test_room_list_entries_are_semicolon_separated(self) -> None:
        event = parse_server_frame(
            Frame(2, "1;MENU[LOBBY[0;Lobby1;1/2;0;alice];LOBBY[1;Lobby2;0/2;1;]]")
        )
        rooms = event.data["rooms"]
        self.assertEqual([room.name for room in rooms], ["Lobby1", "Lobby2"])
        self.assertEqual(rooms[0].players, ("alice",))
        self.assertEqual(rooms[1].players, ())

    def test_room_list_rejects_trailing_separator(self) -> None:
        with self.assertRaises(ProtocolError):
            parse_server_frame(Frame(2, "1;MENU[LOBBY[0;Lobby1;0/2;0;];]"))

    def test_rejects_inconsistent_or_ambiguous_rooms(self):
        for payload in (
            "1;MENU[LOBBY[0;Lobby1;1/2;0;]]",
            "1;MENU[LOBBY[0;Lobby1;0/2;0;];LOBBY[0;Lobby1;0/2;0;]]",
        ):
            with self.subTest(payload=payload), self.assertRaises(ProtocolError):
                parse_server_frame(Frame(2, payload))

    def test_rejects_malformed_ack_and_oversized_integer(self):
        for frame in (Frame(1, "1;LOGIN_OK;extra"),
                      Frame(5, "UPDATE;" + "9" * 5000 + ";0;X")):
            with self.assertRaises(ProtocolError):
                parse_server_frame(frame)

    def test_board_coordinates_are_bounded_to_ten_by_ten(self) -> None:
        event = parse_server_frame(Frame(5, "UPDATE;9;9;X"))
        self.assertEqual((event.data["row"], event.data["column"]), (9, 9))
        with self.assertRaises(ProtocolError):
            parse_server_frame(Frame(5, "UPDATE;10;0;X"))

    def test_turn_does_not_override_paused_snapshot(self) -> None:
        state = GameState()
        snapshot = parse_server_frame(
            Frame(5, "STATE;0;Lobby1;0;alice;0;ONLINE;PAUSED")
        )
        turn = parse_server_frame(Frame(5, "TURN;X"))
        state.apply(snapshot)
        state.apply(parse_server_frame(Frame(5, "RESTORE;X")))
        state.apply(turn)
        self.assertEqual(state.phase, "PAUSED")
        self.assertFalse(state.can_move(0, 0))


if __name__ == "__main__":
    unittest.main()
