# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Name and version of the product.  The build writes the version into each copy."""

from __future__ import annotations

PRODUCT = "SilkThread"
VERSION = "0.0.0"


def software(side: str) -> str:
    """The text a side names itself with in ``protocol_version``, for display only."""
    return f"{PRODUCT} {side} {VERSION}"


def isProduct(text: str | None) -> bool:
    """Whether a peer named itself as SilkThread; SilkThread always names itself."""
    return text is not None and text.startswith(f"{PRODUCT} ")


def isSide(text: str | None, side: str) -> bool:
    """Whether the text a peer named itself with is that of ``side``."""
    return text is not None and text.startswith(f"{PRODUCT} {side} ")
