# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""Every module of the add-on loads from the layout of the package."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT.parent / "tools"))

from build_nvda import stage_sources  # noqa: E402


class PackageTests(unittest.TestCase):
	def test_every_module_and_driver_loads(self):
		with tempfile.TemporaryDirectory() as directory:
			stage = Path(directory)
			stage_sources(stage, "0.0.0")
			result = subprocess.run(
				[sys.executable, "-B", "-m", "tests._loadPackage", str(stage)],
				cwd=_ROOT,
				capture_output=True,
				text=True,
				timeout=60,
				check=False,
			)
		self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
	unittest.main()
