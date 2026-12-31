# SilkThread
# Copyright 2026 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

"""The names of NVDA that the add-on takes from one place.

The braille names are re-exported with a ``braille``/``BRAILLE`` prefix where they do not name
braille already, so they read unambiguously through the ``nvdaCompat`` namespace.

On NVDA 2027.1 and later the ``GENERIC_READ``, ``GENERIC_WRITE`` and ``DUPLICATE_SAME_ACCESS``
constants live in the ``winBindings.kernel32.GENERIC`` and ``winBindings.kernel32.DUPLICATE``
enums. NVDA 2026.3 has them as module attributes of ``winKernel``.
"""

from __future__ import annotations

import buildVersion
from braille.constants import AUTOMATIC_PORT as BRAILLE_AUTOMATIC_PORT
from braille.display.driver import BrailleDisplayDriver
from braille.display.gesture import BrailleDisplayGesture
from braille.extensions import decide_enabled as braille_decide_enabled
from braille.extensions import displayChanged as braille_displayChanged
from braille.input.gesture import BrailleInputGesture

if (buildVersion.version_year, buildVersion.version_major) >= (2027, 1):
	from winBindings.kernel32 import DUPLICATE, GENERIC  # type: ignore[attr-defined]

	DUPLICATE_SAME_ACCESS = DUPLICATE.SAME_ACCESS
	GENERIC_READ = GENERIC.READ
	GENERIC_WRITE = GENERIC.WRITE
else:
	from winKernel import DUPLICATE_SAME_ACCESS, GENERIC_READ, GENERIC_WRITE

__all__ = (
	"BRAILLE_AUTOMATIC_PORT",
	"BrailleDisplayDriver",
	"BrailleDisplayGesture",
	"BrailleInputGesture",
	"braille_decide_enabled",
	"braille_displayChanged",
	"getRoutingIndex",
	"brailleInputHasModifiers",
	"applyRoutingIndex",
	"DUPLICATE_SAME_ACCESS",
	"GENERIC_READ",
	"GENERIC_WRITE",
)


def getRoutingIndex(gesture: BrailleDisplayGesture) -> int | None:
	"""The highest cell the gesture routes to, or ``None``."""
	return max(gesture.cellIndexes) if gesture.cellIndexes else None


def applyRoutingIndex(gesture: BrailleDisplayGesture, routingIndex: int | None) -> None:
	gesture.cellIndexes = [routingIndex] if routingIndex is not None else None


def brailleInputHasModifiers() -> bool:
	"""Keep NVDA's virtual braille modifiers in its native keyboard emulation path."""
	from braille import input as brailleInput

	return bool(brailleInput.handler and brailleInput.handler.currentModifiers)
