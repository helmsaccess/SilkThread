# SilkThread
# Copyright 2026 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

"""Unit test package bootstrap.

Importing this package prepares an environment in which ``addon/lib/protocol``
can be imported without a running NVDA instance:

* ``addon`` is put on ``sys.path`` so the protocol package resolves as ``lib.protocol``.
* The NVDA source checkout next to this repository (``../nvda/source``) is put on ``sys.path`` so the
  real ``baseObject`` and ``extensionPoints`` modules are used.
* Light-weight stand-ins for NVDA runtime modules are installed into ``sys.modules``
  (see :mod:`tests._stubs`) before anything imports them.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_NVDA_SOURCE = Path(os.environ.get("NVDA_SOURCE", _REPO_ROOT.parents[1] / "nvda" / "source")).resolve()
if not (_NVDA_SOURCE / "baseObject.py").is_file():
	raise RuntimeError(
		"The unit tests require an NVDA source checkout in a directory next to this repository. "
		f"Expected to find {_NVDA_SOURCE / 'baseObject.py'}. "
		"Clone https://github.com/nvaccess/nvda.git as a sibling of this repository.",
	)
sys.path.insert(0, str(_NVDA_SOURCE))
sys.path.insert(0, str(_REPO_ROOT / "addon"))
# The build copies the shared core into the add-on; the tests read it where it is kept.
import lib  # noqa: E402

lib.__path__.append(str(_REPO_ROOT.parent / "core"))
# The example files of the protocol, shared by every implementation.
sys.path.insert(0, str(_REPO_ROOT.parent / "protocol" / "examples"))

from . import _stubs, _win32  # noqa: E402

_win32.install()
_stubs.install()
