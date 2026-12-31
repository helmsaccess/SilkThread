# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""Imports every module of a staged add-on as NVDA does; run in a process of its own.

``python -m tests._loadPackage <directory>``. The plugin and driver folders extend NVDA's
packages, ``loadModule`` loads below ``addons``. Modules of NVDA that the tests have no
stand-in for are placeholders, but only those NVDA's source has: any other name fails
to import as it does in NVDA.
"""

from __future__ import annotations

import ast
import importlib
import importlib.abc
import importlib.machinery
import platform
import sys
import sysconfig
import types
from pathlib import Path

from baseObject import AutoPropertyObject

from . import _NVDA_SOURCE

EXTENDED = ("globalPlugins", "synthDrivers", "brailleDisplayDrivers")
# Not part of NVDA's source: libraries it brings along, and Windows modules of Python.
LIBRARIES = {"wx", "comtypes", "serial", "winreg"}
# Enumerations of the add-on derive from classes of these, so they are the real ones.
REAL = {"utils", "utils.displayString"}


class _PlaceholderType(type(AutoPropertyObject)):  # type: ignore[misc]
	"""The add-on derives classes from placeholders and from this real class of NVDA at once."""

	def __getattr__(cls, name: str):
		if name.startswith("__") or "isPlaceholder" not in vars(cls):
			raise AttributeError(name)
		return _placeholder(name)


def _placeholder(name: str) -> type:
	return _PlaceholderType(name, (), {"isPlaceholder": True, "__init__": lambda *_args, **_kwargs: None})


def _moduleAttribute(name: str) -> type:
	if name.startswith("__"):
		raise AttributeError(name)
	return _placeholder(name)


class _Placeholders(importlib.abc.MetaPathFinder, importlib.abc.Loader):
	def find_spec(self, fullname, path=None, target=None):
		root = fullname.partition(".")[0]
		if root in EXTENDED or fullname in REAL:
			return None
		base = _NVDA_SOURCE.joinpath(*fullname.split("."))
		if root in LIBRARIES:
			if root in sys.modules or importlib.machinery.PathFinder.find_spec(root):
				return None
		elif not (base.with_suffix(".py").is_file() or base.is_dir()):
			return None
		return importlib.machinery.ModuleSpec(fullname, self, is_package=True)

	def create_module(self, spec):
		return None

	def exec_module(self, module):
		module.__getattr__ = _moduleAttribute


def _package(name: str, *paths: Path) -> None:
	package = types.ModuleType(name)
	package.__path__ = [str(path) for path in paths]
	sys.modules[name] = package


def load(stage: Path) -> None:
	# The other tests import the library as ``lib``, which NVDA does not offer.
	for name in [name for name in sys.modules if name.partition(".")[0] == "lib"]:
		del sys.modules[name]
	sys.path[:] = [path for path in sys.path if Path(path) != Path(__file__).parents[1] / "addon"]
	for module in list(sys.modules.values()):
		file = getattr(module, "__file__", None)
		if isinstance(module, types.ModuleType) and file is None and "__getattr__" not in vars(module):
			if module.__name__ not in sys.builtin_module_names:
				module.__getattr__ = _moduleAttribute
	if sys.platform != "win32":
		platform.machine = lambda: "AMD64"
		sysconfig.get_platform = lambda: "win-amd64"
	sys.meta_path.insert(0, _Placeholders())
	for name in EXTENDED:
		_package(name, stage / name, _NVDA_SOURCE / name)
	_package("addons")
	_package("addons.silkThread", stage)

	class Addon:
		name = "silkThread"

		def loadModule(self, name: str) -> types.ModuleType:
			return importlib.import_module(f"addons.silkThread.{name}")

	addonHandler = sys.modules["addonHandler"]
	addonHandler.Addon = Addon
	addonHandler.getCodeAddon = Addon

	for path in sorted(stage.rglob("*.py")):
		parts = path.relative_to(stage).with_suffix("").parts
		name = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
		importlib.import_module(name if parts[0] in EXTENDED else f"addons.silkThread.{name}")
		# Also those a function loads only when it runs.
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
			if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "loadModule":
				Addon().loadModule(ast.literal_eval(node.args[0]))

	# NVDA finds a driver by a module with its name, and the class by a fixed one.
	name = Addon().loadModule("lib.driver").RemoteDriver.name
	for package, driver in (
		("synthDrivers", "SynthDriver"),
		("brailleDisplayDrivers", "BrailleDisplayDriver"),
	):
		if not (stage / package / f"{name}.py").is_file():
			raise ModuleNotFoundError(f"No file for the driver {package}.{name}")
		cls = getattr(importlib.import_module(f"{package}.{name}"), driver)
		if cls.name != name:
			raise ValueError(f"{package}.{name} names itself {cls.name}")


if __name__ == "__main__":
	load(Path(sys.argv[1]))
