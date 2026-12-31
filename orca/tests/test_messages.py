# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The German catalogue of the built extension translates every text it uses."""

from __future__ import annotations

import ast
import gettext
import string
import unittest

from tests import PACKAGE, ROOT

SOURCES = (PACKAGE, ROOT / "orca/installer/silkthread_installer")


def _fields(text: str) -> list[str]:
    return sorted(
        name for _text, name, _spec, _conversion in string.Formatter().parse(text) if name
    )


class CatalogueTests(unittest.TestCase):
    def test_german_is_complete(self) -> None:
        german = gettext.translation("silkthread", str(PACKAGE / "locale"), ["de"])
        texts = set()
        for source in SOURCES:
            for path in source.rglob("*.py"):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if not isinstance(node, ast.Call) or not node.args:
                        continue
                    name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                    if name in ("_", "N_") and isinstance(node.args[0], ast.Constant):
                        texts.add(node.args[0].value)
        self.assertGreater(len(texts), 100)
        catalogue = german._catalog  # type: ignore[attr-defined]
        self.assertEqual(set(), texts - set(catalogue))
        for text in texts:
            self.assertEqual(_fields(text), _fields(catalogue[text]), text)


if __name__ == "__main__":
    unittest.main()
