# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The choice of the language of the user guide and the changelog."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _backend.silkthread.documents import document


class DocumentTests(unittest.TestCase):
    def test_language(self) -> None:
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            for language in ("de", "en"):
                (directory / language).mkdir()
                (directory / language / "guide.html").touch()
            # As GLib.get_language_names returns them.
            for languages, expected in (
                (["de_AT.UTF-8", "de_AT", "de", "C"], "de"),
                (["en_US.UTF-8", "en_US", "en", "C"], "en"),
                (["fr_FR", "fr", "de", "C"], "de"),
                (["fr_FR", "fr", "C"], "en"),
            ):
                with self.subTest(languages):
                    self.assertEqual(
                        directory / expected / "guide.html",
                        document("guide", languages, directory),
                    )


if __name__ == "__main__":
    unittest.main()
