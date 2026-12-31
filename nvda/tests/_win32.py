# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""Lets the add-on's tests run where there is no Windows.

NVDA's ``hwIo``, ``winKernel`` and ``winBindings`` and pyserial's Windows backend
look up functions in Windows libraries when they are imported.  The tests call
none of them, so a placeholder that accepts every declaration is enough.  On
Windows nothing is changed.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import sys


class _Function:
	def __init__(self, name: str = "") -> None:
		self.__name__ = name

	def __call__(self, *args: object, **kwargs: object) -> int:
		return 1  # success for BOOL results, a valid handle for HANDLE results


class _Library:
	def __init__(self, *args: object, **kwargs: object) -> None:
		self._functions: dict[str, _Function] = {}

	def __getattr__(self, name: str) -> _Function:
		if name.startswith("__"):
			raise AttributeError(name)
		return self._functions.setdefault(name, _Function(name))

	def __getitem__(self, name: str) -> _Function:
		return getattr(self, str(name))


class _Loader:
	def __getattr__(self, name: str) -> _Library:
		if name.startswith("__"):
			raise AttributeError(name)
		library = _Library()
		setattr(self, name, library)
		return library


def _winfunctype(restype: object, *argtypes: object, **kwargs: object) -> type:
	"""``WINFUNCTYPE`` whose prototypes also accept the ``(name, library)`` form."""
	real = ctypes.CFUNCTYPE(restype, *argtypes, **kwargs)

	class Prototype(real):  # type: ignore[misc, valid-type]
		_flags_ = real._flags_
		_restype_ = restype
		_argtypes_ = argtypes

		def __new__(cls, *args: object):
			if args and isinstance(args[0], tuple):
				return _Function(args[0][0])
			return super().__new__(cls, *args)

	return Prototype


def install() -> None:
	if sys.platform == "win32":
		return
	ctypes.WinDLL = ctypes.OleDLL = _Library
	ctypes.windll = ctypes.oledll = _Loader()
	ctypes.WINFUNCTYPE = _winfunctype
	ctypes.HRESULT = ctypes.c_long
	ctypes.WinError = lambda code=None, descr=None: OSError(code, descr)
	ctypes.GetLastError = lambda: 0
	ctypes.get_last_error = lambda: 0
	ctypes.set_last_error = lambda value: 0
	ctypes.FormatError = lambda code=None: "error"
