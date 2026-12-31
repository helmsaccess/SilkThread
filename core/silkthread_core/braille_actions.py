# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later
"""Semantic braille input actions, the action form of the braille_input message."""

from __future__ import annotations

from dataclasses import dataclass

from .wire import ProtocolError

MAX_CELLS = 512
MAX_ROWS = 16


@dataclass(frozen=True)
class BrailleAction:
    action: str
    argument: int = 0


def fromGesture(
    scriptName: str | None,
    routingIndex: int | None = None,
    dots: int = 0,
    space: bool = False,
) -> BrailleAction | None:
    """Use the resolved user binding, never guess a hardware model's key names.

    None lets the screen reader execute its ordinary local gesture, including keyboard emulation
    which mstsc forwards normally. No script name received from the server executes.
    """
    if scriptName == "braille_routeTo":
        if type(routingIndex) is int and 0 <= routingIndex < MAX_CELLS:
            return BrailleAction("route", routingIndex)
        return None
    if scriptName == "braille_dots":
        if type(dots) is not int or not 0 <= dots <= 255 or type(space) is not bool:
            return None
        # Dots alone or the space key alone (dots 0); chords with space stay local.
        if (dots and not space) or (not dots and space):
            return BrailleAction("dots", dots)
        return None
    action = {
        "braille_scrollBack": "pan_left",
        "braille_scrollForward": "pan_right",
        "braille_previousLine": "line_up",
        "braille_nextLine": "line_down",
        "braille_toFocus": "focus",
    }.get(scriptName or "")
    if action is not None:
        return BrailleAction(action)
    key = {"braille_eraseLastCell": 3, "braille_enter": 1}.get(scriptName or "")
    return BrailleAction("key", key) if key is not None else None


def dimensions(columns: int, rows: int) -> list[int]:
    """Validate a display size and encode it as the displayDimensions value [columns, rows]."""
    if type(columns) is not int or type(rows) is not int:
        raise ProtocolError("Invalid braille dimension types")
    if columns < 0 or rows < 0:
        raise ProtocolError("Invalid negative braille dimensions")
    if columns == 0 or rows == 0:
        return [0, 0]
    if not 0 < rows <= MAX_ROWS or columns * rows > MAX_CELLS:
        raise ProtocolError("Unsupported braille dimensions")
    return [columns, rows]


# Actions without an argument, and the keys of the "key" action.
ACTIONS = frozenset(("pan_left", "pan_right", "line_up", "line_down", "focus"))
KEYS = frozenset((1, 3))


def check(action: object, argument: object, cells: int) -> tuple[str, int]:
    """A received action and its argument for a display of ``cells`` cells.

    Raises ProtocolError when either is invalid.
    """
    if type(action) is not str or type(argument) is not int:
        raise ProtocolError("Invalid braille action")
    if action in ACTIONS:
        if argument != 0:
            raise ProtocolError("Unexpected argument for braille action")
    elif action == "route":
        if not 0 <= argument < min(cells, MAX_CELLS):
            raise ProtocolError("Routing cell out of range")
    elif action == "dots":
        if not 0 <= argument <= 255:
            raise ProtocolError("Braille dots out of range")
    elif action != "key" or argument not in KEYS:
        raise ProtocolError("Unknown braille action")
    return action, argument
