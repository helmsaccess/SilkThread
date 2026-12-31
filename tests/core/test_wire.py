"""Framing and version check of the shared core."""

from __future__ import annotations

import unittest
from typing import Any

import examples
from silkthread_core import product
from silkthread_core.wire import (
    BRAILLE_CHANNEL,
    MAX_FRAME,
    PROTOCOL_VERSION,
    SPEECH_CHANNEL,
    ControlFrame,
    Framer,
    JsonFrame,
    ProtocolError,
    VersionMismatch,
    encode,
    hello,
    parse_hello,
)


def objects(data: bytes) -> list[dict[str, object]]:
    return [frame.fields for frame in Framer().feed(data) if isinstance(frame, JsonFrame)]


class FramingTests(unittest.TestCase):
    def test_shared_examples(self) -> None:
        shared: Any = examples.load("framing")
        for example in shared:
            with self.subTest(name=example["name"]):
                if "hex" in example:
                    data = bytes.fromhex(example["hex"])
                else:
                    data = "".join(example["pieces"]).encode()
                block = example.get("block", len(data))
                framer = Framer()
                types: object = []
                try:
                    found = [
                        frame.fields["type"]
                        for start in range(0, len(data), block)
                        for frame in framer.feed(data[start : start + block])
                        if isinstance(frame, JsonFrame)
                    ]
                    types = found
                except ProtocolError:
                    types = "protocol error"
                expected = example["types"]
                if isinstance(expected, int):
                    assert isinstance(types, list)
                    self.assertEqual(expected, len(types))
                else:
                    self.assertEqual(expected, types)

    def test_control_bytes_between_messages(self) -> None:
        frames = list(Framer().feed(b"\x11" + encode("ping") + b"\x13"))
        self.assertEqual(
            [ControlFrame(True), JsonFrame({"type": "ping"}), ControlFrame(False)], frames
        )

    def test_invalid_line_does_not_hide_the_one_before(self) -> None:
        frames = Framer().feed(encode("ping") + b"broken\n")
        self.assertEqual(JsonFrame({"type": "ping"}), next(frames))
        with self.assertRaises(ProtocolError) as caught:
            next(frames)
        self.assertNotIsInstance(caught.exception, VersionMismatch)

    def test_foreign_framing_before_the_first_message(self) -> None:
        with self.assertRaises(VersionMismatch):
            list(Framer().feed(b"\x00binary"))

    def test_duplicate_key_and_constant(self) -> None:
        for line in (b'{"type":"a","type":"a"}\n', b'{"type":"a","x":NaN}\n'):
            with self.subTest(line=line), self.assertRaises(ProtocolError):
                list(Framer().feed(encode("ping") + line))

    def test_outbound_limit(self) -> None:
        with self.assertRaises(ProtocolError):
            encode("speak", text="a" * MAX_FRAME)


class HelloTests(unittest.TestCase):
    def test_shared_examples(self) -> None:
        shared: Any = examples.load("messages")
        for example in shared["hello"]:
            with self.subTest(name=example["name"]):
                try:
                    [message] = objects(examples.line(example))
                    parse_hello(message, SPEECH_CHANNEL)
                    result = "accepted"
                except VersionMismatch as error:
                    result = "peer is newer" if error.peer_is_newer else "peer is older"
                except ProtocolError:
                    result = "protocol error"
                self.assertEqual(example["result"], result)

    def test_side_of_a_peer(self) -> None:
        self.assertTrue(product.isSide(product.software("Orca"), "Orca"))
        for text in (None, product.software("NVDA"), "Orca 52"):
            self.assertFalse(product.isSide(text, "Orca"), text)

    def test_invalid_software_is_refused(self) -> None:
        [message] = objects(hello(SPEECH_CHANNEL, "x"))
        for name in ("", "x" * 129, "a\nb", 3):
            with self.subTest(name=name), self.assertRaises(ProtocolError):
                parse_hello({**message, "software": name}, SPEECH_CHANNEL)

    def test_round_trip(self) -> None:
        [message] = objects(hello(SPEECH_CHANNEL, product.software("NVDA")))
        self.assertEqual(
            f"SilkThread NVDA {product.VERSION}", parse_hello(message, SPEECH_CHANNEL).software
        )

    def test_other_version(self) -> None:
        message: dict[str, object] = {
            "type": "protocol_version",
            "version": PROTOCOL_VERSION + 1,
            "software": "other",
        }
        with self.assertRaises(VersionMismatch) as caught:
            parse_hello(message, SPEECH_CHANNEL)
        self.assertTrue(caught.exception.peer_is_newer)
        self.assertEqual("other", caught.exception.peer)

    def test_first_message_is_not_a_hello(self) -> None:
        with self.assertRaises(VersionMismatch):
            parse_hello({"type": "speak"}, SPEECH_CHANNEL)

    def test_other_channel(self) -> None:
        [message] = objects(hello(BRAILLE_CHANNEL, "x"))
        with self.assertRaises(ProtocolError):
            parse_hello(message, SPEECH_CHANNEL)

    def test_version_must_be_an_integer(self) -> None:
        [message] = objects(hello(SPEECH_CHANNEL, "x"))
        for value in (float(PROTOCOL_VERSION), str(PROTOCOL_VERSION)):
            with self.subTest(value=value), self.assertRaises(VersionMismatch):
                parse_hello({**message, "version": value}, SPEECH_CHANNEL)


if __name__ == "__main__":
    unittest.main()
