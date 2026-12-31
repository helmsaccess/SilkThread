# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded JSON Lines framing and the version check of the protocol (protocol/README.md).

Invalid peer data raises ``ProtocolError``; its arguments never contain payloads.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass

PROTOCOL_VERSION = 5
# The start of every channel name; the NVDA side finds its pipes by it.
CHANNEL_PREFIX = "SILKTHREAD-"
SPEECH_CHANNEL = CHANNEL_PREFIX + "SPEECH"
BRAILLE_CHANNEL = CHANNEL_PREFIX + "BRAILLE"
# The speech channel of RDAccess, RD Access Orca Mod and Orca Remote. Both roles use it for
# SilkThread's own first message only: that is where the two sides find out, and say, that
# they do not work together.
FORMER_SPEECH_CHANNEL = "NVDA-SPEECH"
MAX_FRAME = 262144
MAX_SOFTWARE = 128
# The server pings a client that can speak, gives it up after this long without any
# message, and waits this long for its first ``output``.
PING_SECONDS = 0.5
LOST_SECONDS = 5.0
OUTPUT_SECONDS = 15.0
# Transport bytes of the channel bridge; only a server receives them.
XON = 0x11
XOFF = 0x13


class ProtocolError(ValueError):
    """The peer violated the protocol; the connection must be dropped."""


class VersionMismatch(ProtocolError):
    """The peer speaks another protocol version or does not announce one.

    ``peer`` is the validated software text of the peer and ``peer_version`` its
    protocol version; either is None if the peer did not name it in a usable form.
    """

    def __init__(self, peer: str | None = None, peer_version: int | None = None) -> None:
        self.peer = peer
        self.peer_version = peer_version
        shown = "?" if peer_version is None else peer_version
        super().__init__(
            f"remote session refused: peer {peer or '(unnamed)'} speaks protocol {shown}, "
            f"expected {PROTOCOL_VERSION}"
        )

    @property
    def peer_is_newer(self) -> bool:
        return self.peer_version is not None and self.peer_version > PROTOCOL_VERSION


@dataclass(frozen=True)
class ControlFrame:
    connected: bool


@dataclass(frozen=True)
class JsonFrame:
    fields: dict[str, object]


Frame = ControlFrame | JsonFrame


@dataclass(frozen=True)
class Hello:
    """The peer's protocol_version message, validated against this channel."""

    software: str


def encode(kind: str, /, **fields: object) -> bytes:
    """One message as a line."""
    data = (
        json.dumps({"type": kind, **fields}, ensure_ascii=False, allow_nan=False).encode() + b"\n"
    )
    if len(data) > MAX_FRAME:
        raise ProtocolError("outbound frame too large")
    return data


def require_fields(obj: dict[str, object], *names: str) -> None:
    """Refuses a message with a missing or an unknown field."""
    if set(obj) != {"type", *names}:
        raise ProtocolError("missing or unknown field")


def hello(channel: str, software: str) -> bytes:
    """The first message of each side on a channel."""
    return encode(
        "protocol_version", version=PROTOCOL_VERSION, channel=channel, software=software
    )


def parse_hello(obj: dict[str, object], channel: str) -> Hello:
    """Validate the first message of a connection; there is no negotiation."""
    if obj.get("type") != "protocol_version":
        raise VersionMismatch()
    peer = obj.get("software")
    if not (isinstance(peer, str) and 0 < len(peer) <= MAX_SOFTWARE and peer.isprintable()):
        peer = None
    version = obj.get("version")
    if type(version) is not int or version != PROTOCOL_VERSION:
        raise VersionMismatch(peer, version if type(version) is int else None)
    require_fields(obj, "version", "channel", "software")
    if peer is None:
        raise ProtocolError("invalid peer software")
    if obj.get("channel") != channel:
        raise ProtocolError("protocol_version for another channel")
    return Hello(peer)


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("duplicate field")
        result[key] = value
    return result


def _invalid_constant(_value: str) -> None:
    raise ProtocolError("non-finite JSON value")


class Framer:
    """Splits the byte stream into transport control bytes and JSON objects."""

    def __init__(self) -> None:
        self.buffer = bytearray()
        self._before_first_object = True

    def feed(self, data: bytes) -> Iterator[Frame]:
        """Each frame is given out before the next one is read, so an invalid line does not
        hide the ones before it.
        """
        self.buffer.extend(data)
        while self.buffer:
            try:
                frame = self._next()
            except ProtocolError as error:
                if self._before_first_object:
                    # The first object is the peer's protocol_version.  A peer that frames
                    # differently is told apart from a defective one.
                    raise VersionMismatch() from error
                raise
            if frame is None:
                return
            if isinstance(frame, JsonFrame):
                self._before_first_object = False
            yield frame

    def _next(self) -> Frame | None:
        """Takes one frame from the buffer; None if its end is still missing."""
        first = self.buffer[0]
        if first in (XON, XOFF):
            del self.buffer[0]
            return ControlFrame(first == XON)
        if first != ord("{"):
            raise ProtocolError("unsupported framing")
        # The limit is one of the line, however the reads divide the stream.
        end = self.buffer.find(b"\n", 0, MAX_FRAME)
        if end < 0:
            if len(self.buffer) >= MAX_FRAME:
                raise ProtocolError("line too long")
            return None
        line = bytes(self.buffer[:end])
        del self.buffer[: end + 1]
        try:
            value = json.loads(
                line.decode("utf-8"),
                object_pairs_hook=_unique,
                parse_constant=_invalid_constant,
            )
        except (ValueError, UnicodeError, RecursionError) as error:
            raise ProtocolError("invalid JSON") from error
        if not isinstance(value, dict):
            raise ProtocolError("expected object")
        return JsonFrame(value)
