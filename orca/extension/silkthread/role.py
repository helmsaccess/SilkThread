# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""What the two roles of the extension have in common.

Orca loads one extension with one settings page.  Each role is a class of its own that
works through the extension's controller and settings.
"""

from __future__ import annotations

from pathlib import Path

from orca import extension
from orca.extension import Extension

# Orca finds the catalogues only for the package's __init__ file.
_ = extension.get_translation(str(Path(__file__).with_name("__init__.py"))).gettext


class Role:
    def __init__(self, extension: Extension) -> None:
        self.controller = extension.controller
        self.settings = extension.settings
