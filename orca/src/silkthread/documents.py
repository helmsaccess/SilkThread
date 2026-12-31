# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The user guide and the changelog that the build puts into the extension."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[2] / "doc"


def document(name: str, languages: Iterable[str], directory: Path = DIRECTORY) -> Path:
    """The page in the first of the user's languages that has it, otherwise in English."""
    pages = (directory / language / f"{name}.html" for language in languages)
    return next(filter(Path.is_file, pages), directory / "en" / f"{name}.html")
