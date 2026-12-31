"""The rules of core/README.md, so that the core stays loadable on both sides."""

from __future__ import annotations

import ast
import sys
import unittest

from tests import ROOT

CORE = ROOT / "core/silkthread_core"


class CoreConstraintTests(unittest.TestCase):
    def test_flat(self) -> None:
        self.assertEqual(
            [], [p.name for p in CORE.iterdir() if p.is_dir() and p.name != "__pycache__"]
        )

    def test_python_3_11_syntax(self) -> None:
        for path in CORE.glob("*.py"):
            with self.subTest(module=path.name):
                ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 11))

    def test_only_standard_library_and_relative_imports(self) -> None:
        for path in CORE.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level:
                    names = [node.module or ""]
                else:
                    continue
                for name in names:
                    with self.subTest(module=path.name, imported=name):
                        self.assertIn(name.split(".")[0], sys.stdlib_module_names)


if __name__ == "__main__":
    unittest.main()
