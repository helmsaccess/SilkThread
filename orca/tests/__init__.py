"""Tests of SilkThread for Orca.

They run against the extension as it is built, with the core in place, in ``build/``.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "protocol/examples"))

from build_orca import stage_extension  # noqa: E402
from buildlib import artifact_version, fresh  # noqa: E402

PACKAGE = stage_extension(fresh(ROOT / "build/orca-tests"), artifact_version())
sys.path.insert(0, str(PACKAGE))
sys.path.insert(0, str(PACKAGE / "_backend"))
sys.path.insert(0, str(ROOT / "orca/installer"))
