# SilkThread
# Copyright 2026 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

"""Message catalog of the protocol (JSON Lines)."""

from __future__ import annotations

from enum import IntEnum, StrEnum

from . import wire
from .wire import ProtocolError as ProtocolError

PROTOCOL_VERSION: int = wire.PROTOCOL_VERSION

# Flow control bytes of the channel bridge, sent outside any message.
MSG_XON = wire.XON
MSG_XOFF = wire.XOFF

# A line with its line end, however the reads divide the stream.
MAX_LINE_BYTES = wire.MAX_FRAME


class DriverType(IntEnum):
    SPEECH = ord(b"S")
    BRAILLE = ord(b"B")


CHANNEL_NAMES: dict[DriverType, str] = {
    DriverType.SPEECH: wire.SPEECH_CHANNEL,
    DriverType.BRAILLE: wire.BRAILLE_CHANNEL,
}


class GenericAttribute(StrEnum):
    TIME_SINCE_INPUT = "timeSinceInput"
    SUPPORTED_SETTINGS = "supportedSettings"
    CAPS_LOCK_TOGGLE = "capsLockToggle"


class MessageType(StrEnum):
    PROTOCOL_VERSION = "protocol_version"

    # Speech, from the server
    SPEAK = "speak"
    CANCEL = "cancel"
    PAUSE = "pause"
    PING = "ping"
    TONE = "tone"
    SOUND = "sound"
    CAPS_LOCK = "caps_lock"

    # Speech, from the client
    OUTPUT = "output"
    PROGRESS = "progress"
    DONE = "done"
    PONG = "pong"

    # Braille
    DISPLAY = "display"
    BRAILLE_INPUT = "braille_input"

    ATTRIBUTE_REQUEST = "attribute_request"
    ATTRIBUTE_VALUE = "attribute_value"
