# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later
"""The braille input actions of the core and the scripts of this NVDA that implement them."""

from __future__ import annotations

from ..silkthread_core import braille_actions
from ..silkthread_core.braille_actions import MAX_CELLS, BrailleAction, dimensions, fromGesture

__all__ = ("MAX_CELLS", "BrailleAction", "dimensions", "fromGesture", "toScript")

# Script of the local NVDA that implements an action without an argument.
ACTION_SCRIPTS = {
	"pan_left": "braille_scrollBack",
	"pan_right": "braille_scrollForward",
	"line_up": "braille_previousLine",
	"line_down": "braille_nextLine",
	"focus": "braille_toFocus",
}
KEY_SCRIPTS = {1: "braille_enter", 3: "braille_eraseLastCell"}
ARGUMENT_SCRIPTS = {"route": "braille_routeTo", "dots": "braille_dots"}


def toScript(action: object, argument: object, numCells: int) -> str:
	"""Return the NVDA script name implementing a received action.

	Raises ValueError when the action or its argument is invalid.
	"""
	name, value = braille_actions.check(action, argument, numCells)
	if name == "key":
		return KEY_SCRIPTS[value]
	return ARGUMENT_SCRIPTS.get(name) or ACTION_SCRIPTS[name]
