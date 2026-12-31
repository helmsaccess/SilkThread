# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""User-respecting automatic selection, independent of Orca/GTK."""

from __future__ import annotations

from dataclasses import dataclass

REMOTE = "silkthread"


@dataclass
class RoutingPolicy:
    fallback: str = "espeak-ng"
    automatic: bool = True
    last_applied: str | None = None

    def choose(self, ready: bool, current: str) -> str | None:
        if not self.automatic:
            return None
        if self.last_applied is not None and current != self.last_applied:
            # A user/profile changed synthesizers after our last operation: respect it.
            self.automatic = False
            self.last_applied = None
            return None
        if ready:
            if current != REMOTE:
                return REMOTE
            self.last_applied = REMOTE
        elif current == REMOTE:
            return self.fallback
        return None

    def applied(self, previous: str, target: str) -> None:
        if target == REMOTE and previous and previous != REMOTE:
            self.fallback = previous
        self.last_applied = target
