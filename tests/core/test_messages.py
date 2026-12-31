"""The speech messages and braille actions of the core against the shared examples."""

from __future__ import annotations

import json
import unittest
from typing import Any

import examples
from silkthread_core import braille_actions, speech_messages
from silkthread_core.messages import ProtocolError
from silkthread_core.wire import Framer, JsonFrame

MESSAGES: Any = examples.load("messages")
PARSERS: Any = {
    "client": speech_messages.parseClientMessage,
    "host": speech_messages.parseHostMessage,
}


def fields_of(example: dict[str, object]) -> tuple[object, dict[str, object]]:
    """Type and fields of an example, read as a later line of its connection."""
    (_first, frame) = Framer().feed(b"{}\n" + examples.line(example))
    assert isinstance(frame, JsonFrame)
    return frame.fields.pop("type", None), frame.fields


class SpeechMessageExamples(unittest.TestCase):
    def test_valid_messages_are_read_and_written(self) -> None:
        for side, parse in PARSERS.items():
            for example in MESSAGES[side]["valid"]:
                with self.subTest(side=side, name=example["name"]):
                    message = parse(*fields_of(example))
                    written = json.loads(speech_messages.encodeMessage(message))
                    self.assertEqual(example.get("canonical", example["message"]), written)

    def test_invalid_messages_are_refused(self) -> None:
        for side, group in (
            ("client", "invalid"),
            ("host", "invalid"),
            ("host", "invalid_without_attributes"),
        ):
            for example in MESSAGES[side][group]:
                with (
                    self.subTest(side=side, name=example["name"]),
                    self.assertRaises(ProtocolError),
                ):
                    PARSERS[side](*fields_of(example))

    def test_caps_lock_state(self) -> None:
        for example in MESSAGES["host"]["only_for_a_client_naming_caps_lock"]:
            with self.subTest(example["name"]):
                message = speech_messages.parseHostMessage(*fields_of(example))
                written = json.loads(speech_messages.encodeMessage(message))
                self.assertEqual(example["message"], written)

    def test_errors_do_not_contain_the_message(self) -> None:
        with self.assertRaises(ProtocolError) as caught:
            speech_messages.parseHostMessage("secret text", {})
        self.assertNotIn("secret", str(caught.exception))

    def test_languages_and_heard_values(self) -> None:
        calculation: Any = examples.load("calculation")
        for case in calculation["heard"]:
            self.assertEqual(
                case["result"], speech_messages.heard(case["local"], *case["offsets"]), case
            )
        for case in calculation["languages"]:
            self.assertEqual(
                case["used"], speech_messages.findLanguage(case["wanted"], case["known"]), case
            )


class BrailleActionTests(unittest.TestCase):
    def test_actions_of_a_display(self) -> None:
        for action, argument in (("pan_left", 0), ("route", 39), ("dots", 255), ("key", 3)):
            self.assertEqual((action, argument), braille_actions.check(action, argument, 40))

    def test_invalid_actions(self) -> None:
        for action, argument in (
            ("pan_left", 1),
            ("route", 40),
            ("dots", 256),
            ("key", 2),
            ("quit", 0),
            ("route", True),
        ):
            with self.subTest(action=action, argument=argument), self.assertRaises(ValueError):
                braille_actions.check(action, argument, 40)

    def test_protocol_error_is_the_one_of_the_framing(self) -> None:
        from silkthread_core import wire

        self.assertIs(ProtocolError, wire.ProtocolError)


if __name__ == "__main__":
    unittest.main()
