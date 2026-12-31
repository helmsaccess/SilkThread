# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validated messages of the braille channel and the native-driver protocol."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from ..silkthread_core.attributes import checkGestureMap, checkSettings
from ..silkthread_core.braille_actions import MAX_CELLS, BrailleAction, check, dimensions
from ..silkthread_core.wire import BRAILLE_CHANNEL as CHANNEL
from ..silkthread_core.wire import ControlFrame, Framer, ProtocolError, parse_hello, require_fields

# The numbers of the actions for the native driver, from 1.
_NATIVE = ("pan_left", "pan_right", "line_up", "line_down", "route", "focus", "dots", "key")


def native_input(command: BrailleAction, cells: int) -> bytes:
    """The command for the native driver of a display with ``cells`` cells."""
    action, argument = check(command.action, command.argument, cells)
    return b"K" + struct.pack("<BH", _NATIVE.index(action) + 1, argument)


@dataclass(frozen=True)
class Message:
    kind: str
    value: int | bool | str | BrailleAction | tuple[int, int] | None = None


def decode_dimensions(data: object) -> tuple[int, int]:
    """[columns, rows] of one coherent display snapshot; [0, 0] means no display."""
    if not isinstance(data, list) or len(data) != 2 or dimensions(*data) != data:
        raise ProtocolError("invalid braille dimensions")
    return data[0], data[1]


class Decoder:
    """Server side: the client's protocol_version must come before anything else."""

    def __init__(self) -> None:
        self.framer = Framer()
        self.peer: str | None = None

    def feed(self, data: bytes) -> list[Message]:
        out: list[Message] = []
        for frame in self.framer.feed(data):
            if isinstance(frame, ControlFrame):
                self.peer = None
                out.append(Message("connected" if frame.connected else "disconnected"))
            elif self.peer is None:
                self.peer = parse_hello(frame.fields, CHANNEL).software
                out.append(Message("version", self.peer))
            else:
                message = self._message(frame.fields)
                if message is not None:
                    out.append(message)
        return out

    def _message(self, value: dict[str, object]) -> Message | None:
        kind = value.get("type")
        if kind == "attribute_request":
            require_fields(value, "attribute")
            attribute = value.get("attribute")
            if not isinstance(attribute, str) or len(attribute) > 64:
                raise ProtocolError("invalid braille attribute")
            return Message("request", attribute)
        if kind == "attribute_value":
            require_fields(value, "attribute", "value")
            attribute, data = value["attribute"], value["value"]
            if attribute == "displayDimensions":
                return Message("dimensions", decode_dimensions(data))
            # Client state this server has no use for.
            if attribute == "gestureMap":
                checkGestureMap(data)
                return None
            if attribute == "supportedSettings":
                checkSettings(data)
                return None
            raise ProtocolError("unsupported braille attribute")
        if kind == "braille_input":
            if set(value) != {"type", "action", "argument"}:
                # Only the action form; the gesture form needs NVDA gesture maps.
                raise ProtocolError("unsupported braille input form")
            action = check(value["action"], value["argument"], MAX_CELLS)
            return Message("input", BrailleAction(*action))
        raise ProtocolError("unsupported braille message")


class CellDecoder:
    """Only the newest validated native cell frame needs to be displayed."""

    def __init__(self, cells: int) -> None:
        if type(cells) is not int or not 0 < cells <= MAX_CELLS:
            raise ProtocolError("invalid native display size")
        self.cells = cells
        self.buffer = bytearray()

    def feed(self, data: bytes) -> bytes | None:
        if len(self.buffer) + len(data) > 8192:
            raise ProtocolError("native receive buffer too large")
        self.buffer.extend(data)
        latest: bytes | None = None
        while len(self.buffer) >= 3:
            if (
                self.buffer[0] != ord("D")
                or int.from_bytes(self.buffer[1:3], "little") != self.cells
            ):
                raise ProtocolError("native cell frame mismatch")
            end = self.cells + 3
            if len(self.buffer) < end:
                break
            latest = bytes(self.buffer[3:end])
            del self.buffer[:end]
        return latest
