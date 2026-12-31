# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The scale of Speech Dispatcher and the language of this computer.

Values of the protocol are whole numbers from 0 to 100, Speech Dispatcher
counts from -100 to 100.
"""

from __future__ import annotations

import os
import re


def percent(ssip: int) -> int:
    """A Speech Dispatcher value in the protocol's scale; halves are rounded up."""
    return (ssip + 101) // 2


def ssip(value: int) -> int:
    return value * 2 - 100


def ssip_value(value: float, top: int) -> int:
    """A value of Orca from 0 to ``top`` as Orca itself gives it to Speech Dispatcher."""
    return int(200 // top * max(0, min(top, value)) - 100)


def locale_language() -> str:
    """The language of this computer's messages, for example ``de``."""
    names = (os.environ.get(name) for name in ("LC_ALL", "LC_MESSAGES", "LANG"))
    code = re.split(r"[-_.@]", next(filter(None, names), "en"))[0].lower()
    return code if code.isascii() and code.isalpha() and code not in ("c", "posix") else "en"
