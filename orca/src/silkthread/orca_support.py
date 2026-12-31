# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whether this Orca can open remote sessions.

A remote session needs Orca to stay asleep while the session window has the
focus.  Early states of 52.alpha forget the window when they fall asleep, and
the first key pressed in it wakes them ("Sleep mode: Fix brief wake up when
switching to an app in sleep mode", 2026-12-25).  Every state of the
development carries the version 52.alpha, so there the code decides: whether
the sleep mode keeps the window it is activated for.  Remove this with 52.0.
"""

from __future__ import annotations

from importlib import import_module


def supports_sessions() -> bool:
    if import_module("orca.orca_platform").version != "52.alpha":
        return True
    script = import_module("orca.scripts.sleepmode.script").Script
    return "set_active_window" in script._on_window_activated.__code__.co_names
