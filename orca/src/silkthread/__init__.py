# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The backend of SilkThread for Orca, run by its extension and in processes of its own."""

from pathlib import Path

from ..silkthread_core import product

# Child processes run a module of this package by this name, with ROOT on the module path.
PACKAGE = "_backend.silkthread"
ROOT = Path(__file__).resolve().parents[2]

SIDE = "Orca"
SOFTWARE = product.software(SIDE)
