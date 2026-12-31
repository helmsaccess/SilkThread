# SilkThread
# Copyright 2023 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

import os
from collections.abc import Callable, Iterator
from ctypes import (
	WINFUNCTYPE,
	WinError,
	byref,
	c_ulong,
	sizeof,
	windll,
)
from ctypes.wintypes import DWORD, HANDLE, HWND
from enum import IntFlag
from glob import iglob

import winKernel
import winUser
from hwIo.ioThread import IoThread
from serial.win32 import (
	FILE_FLAG_OVERLAPPED,
	INVALID_HANDLE_VALUE,
	CreateFile,
)
from winBindings.kernel32 import PROCESSENTRY32W

from .ioBase import OverlappedIoBase
from .nvdaCompat import GENERIC_READ, GENERIC_WRITE
from .silkthread_core import wire

PIPE_DIRECTORY = "\\\\.\\pipe\\"
# RD Pipe names each pipe "RdPipe_" followed by the channel name.
RD_PIPE_GLOB_PATTERN = os.path.join(PIPE_DIRECTORY, f"RdPipe_{wire.CHANNEL_PREFIX}*")
# A former product on the remote computer; its first message is refused and announced.
FORMER_PIPE_GLOB_PATTERN = os.path.join(PIPE_DIRECTORY, f"RdPipe_{wire.FORMER_SPEECH_CHANNEL}*")
TH32CS_SNAPPROCESS = 0x00000002
# Microsoft's remote desktop clients show the session in windows of the process that has the pipe.
_CLIENTS_WITH_OWN_WINDOWS = frozenset({"mstsc.exe", "msrdc.exe"})

GetShellWindow = WINFUNCTYPE(None)(("GetShellWindow", windll.user32))
"""
Retrieves a handle to the Shell's desktop window.

.. seealso::
	https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getshellwindow
"""
GetShellWindow.restype = HWND
GetShellWindow.argtypes = ()


def getShellProcessId() -> int | None:
	"""The id of the process owning the shell's desktop window."""
	shellWindow = GetShellWindow()
	if not shellWindow:
		return None
	return winUser.getWindowThreadProcessID(shellWindow)[0] or None


def getSessionParentProcessId(processId: int) -> int | None:
	"""The parent of a pipe's process if the windows of the session could belong to it.

	None if the process has these windows itself or was started by the shell. The parent is then
	whatever program the user started the connection from; its windows are local ones.
	"""
	snapshotHandle = windll.kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
	try:
		processEntry = PROCESSENTRY32W()
		processEntry.dwSize = sizeof(PROCESSENTRY32W)
		hasEntry = windll.kernel32.Process32FirstW(snapshotHandle, byref(processEntry))
		while hasEntry:
			if processEntry.th32ProcessID == processId:
				if processEntry.szExeFile.lower() in _CLIENTS_WITH_OWN_WINDOWS:
					return None
				parentProcessId = processEntry.th32ParentProcessID
				return parentProcessId if parentProcessId != getShellProcessId() else None
			hasEntry = windll.kernel32.Process32NextW(snapshotHandle, byref(processEntry))
		return None
	finally:
		windll.kernel32.CloseHandle(snapshotHandle)


def getNamedPipes() -> Iterator[str]:
	return iglob(os.path.join(PIPE_DIRECTORY, "*"))


def getRdPipeNamedPipes() -> Iterator[str]:
	yield from iglob(RD_PIPE_GLOB_PATTERN)
	yield from iglob(FORMER_PIPE_GLOB_PATTERN)


class PipeMode(IntFlag):
	READMODE_BYTE = 0x00000000
	REJECT_REMOTE_CLIENTS = 0x00000008


class PipeOpenMode(IntFlag):
	ACCESS_DUPLEX = 0x00000003
	ACCESS_INBOUND = 0x00000001
	ACCESS_OUTBOUND = 0x00000002
	FIRST_PIPE_INSTANCE = 0x00080000
	WRITE_THROUGH = 0x80000000
	OVERLAPPED = FILE_FLAG_OVERLAPPED
	WRITE_DAC = 0x00040000
	WRITE_OWNER = 0x00080000
	ACCESS_SYSTEM_SECURITY = 0x01000000


MAX_PIPE_MESSAGE_SIZE = 1024 * 64


class NamedPipeClient(OverlappedIoBase):
	pipeProcessId: int | None = None
	pipeParentProcessId: int | None = None
	"""See L{getSessionParentProcessId}."""
	pipeMode: PipeMode
	pipeName: str

	def __init__(
		self,
		pipeName: str,
		onReceive: Callable[[bytes], None],
		onReceiveSize: int = MAX_PIPE_MESSAGE_SIZE,
		onReadError: Callable[[int], bool] | None = None,
		ioThread: IoThread | None = None,
		pipeMode: PipeMode = PipeMode.READMODE_BYTE,
	):
		fileHandle = CreateFile(
			pipeName,
			GENERIC_READ | GENERIC_WRITE,
			0,
			None,
			winKernel.OPEN_EXISTING,
			FILE_FLAG_OVERLAPPED,
			None,
		)
		if fileHandle == INVALID_HANDLE_VALUE:
			raise WinError()
		try:
			if pipeMode:
				dwPipeMode = DWORD(pipeMode)
				if not windll.kernel32.SetNamedPipeHandleState(fileHandle, byref(dwPipeMode), 0, 0):
					raise WinError()
			serverProcessId = c_ulong()
			if not windll.kernel32.GetNamedPipeServerProcessId(HANDLE(fileHandle), byref(serverProcessId)):
				raise WinError()
			self.pipeProcessId = serverProcessId.value
			self.pipeParentProcessId = getSessionParentProcessId(self.pipeProcessId)
		except Exception:
			winKernel.closeHandle(fileHandle)
			raise
		self.pipeName = pipeName
		self.pipeMode = pipeMode
		super().__init__(
			fileHandle,
			onReceive,
			onReceiveSize=onReceiveSize,
			onReadError=onReadError,
			ioThread=ioThread,
		)

	def _get_isAlive(self) -> bool:
		return self.pipeName in getNamedPipes()

	def close(self):
		super().close()
		if hasattr(self, "_file") and self._file is not INVALID_HANDLE_VALUE:
			winKernel.closeHandle(self._file)
			self._file = INVALID_HANDLE_VALUE
