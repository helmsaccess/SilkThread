# SilkThread
# Copyright 2023 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

import contextlib
import os.path
import platform
import subprocess
import sysconfig
import tempfile
import winreg
from enum import StrEnum, unique
from functools import cached_property
from typing import Final

import addonHandler
from logHandler import log
from utils.displayString import DisplayStringIntEnum

from .silkthread_core.messages import CHANNEL_NAMES, DriverType
from .silkthread_core.wire import FORMER_SPEECH_CHANNEL

COM_CLS_CHANNEL_NAMES_VALUE_BRAILLE: Final[str] = CHANNEL_NAMES[DriverType.BRAILLE]
COM_CLS_CHANNEL_NAMES_VALUE_SPEECH: Final[str] = CHANNEL_NAMES[DriverType.SPEECH]
COM_CLASS_FOLDER: Final[str] = r"SOFTWARE\Classes\CLSID\{D1F74DC7-9FDE-45BE-9251-FA72D4064DA3}"
TS_ADD_INS_FOLDER: Final[str] = r"Software\Microsoft\Terminal Server Client\Default\AddIns\RdPipe"


class Architecture(StrEnum):
	AMD64 = "AMD64"
	ARM64 = "ARM64"

	@cached_property
	def dllPath(self) -> str:
		addon = addonHandler.getCodeAddon()
		match self:
			case Architecture.AMD64:
				archPart = "x64"
			case _:
				archPart = self.lower()

		expectedPath = os.path.join(addon.path, "dll", archPart, "rd_pipe.dll")
		if not os.path.isfile(expectedPath):
			raise FileNotFoundError(expectedPath)
		return expectedPath


defaultArchitecture: Final[Architecture] = Architecture(platform.machine())
match sysconfig.get_platform():
	case "win-amd64":
		nvdaArchitecture = Architecture.AMD64
	case "win-arm64":
		nvdaArchitecture = Architecture.ARM64
	case unsupportedPlatform:
		raise RuntimeError(f"Unsupported platform: {unsupportedPlatform}")

SYSTEM32 = os.path.join(os.path.expandvars("%SYSTEMROOT%"), "System32")


def execRegsrv(params: list[str]):
	regsvr32 = os.path.join(SYSTEM32, "regsvr32.exe")
	# Make sure a console window doesn't show when running regsvr32.exe
	startupInfo = subprocess.STARTUPINFO()
	startupInfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
	startupInfo.wShowWindow = subprocess.SW_HIDE
	log.debug(f"Running {regsvr32!r} with params: {params}")
	subprocess.run(
		[regsvr32, *params],
		startupinfo=startupInfo,
		check=True,
		capture_output=True,
		text=True,
	)


class CommandFlags(StrEnum):
	COM_SERVER = "c"
	RDP = "r"


def dllInstall(
	install: bool,
	comServer: bool,
	rdp: bool,
	architecture: Architecture = defaultArchitecture,
):
	path = architecture.dllPath
	command = ""
	if rdp:
		command += CommandFlags.RDP
	if comServer:
		command += CommandFlags.COM_SERVER
		if install:
			names = (
				COM_CLS_CHANNEL_NAMES_VALUE_BRAILLE,
				COM_CLS_CHANNEL_NAMES_VALUE_SPEECH,
				FORMER_SPEECH_CHANNEL,
			)
			command += f" {' '.join(names)}"
	cmdLine = ["/s", f'/i:"{command}"', "/n"]
	if not install:
		cmdLine.append("/u")
	cmdLine.append(f'"{path}"')
	execRegsrv(cmdLine)


@unique
class RdPipeLogLevel(DisplayStringIntEnum):
	DEFAULT = 0
	ERROR = 1
	WARN = 2
	INFO = 3
	DEBUG = 4
	TRACE = 5

	@property
	def _displayStringLabels(self):
		return {i: i._name_.title() for i in RdPipeLogLevel}


LOG_FILE_PATH = os.path.join(tempfile.gettempdir(), "rdPipe.log")


def logFileExists() -> bool:
	return os.path.isfile(LOG_FILE_PATH)


def getRdPipeLogLevel() -> RdPipeLogLevel:
	try:
		with winreg.OpenKey(
			winreg.HKEY_CURRENT_USER,
			COM_CLASS_FOLDER,
			0,
			winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
		) as key:
			value, _reg_type = winreg.QueryValueEx(key, "LogLevel")
			return RdPipeLogLevel(value)
	except OSError:
		return RdPipeLogLevel.DEFAULT


def setRdPipeLogLevel(level: RdPipeLogLevel) -> None:
	with winreg.CreateKeyEx(
		winreg.HKEY_CURRENT_USER,
		COM_CLASS_FOLDER,
		0,
		winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY,
	) as key:
		if level == RdPipeLogLevel.DEFAULT:
			# Remove the value if it exists, ignore if not found
			with contextlib.suppress(FileNotFoundError):
				winreg.DeleteValue(key, "LogLevel")
		else:
			# Set the value as the underlying int value of the enum
			winreg.SetValueEx(key, "LogLevel", 0, winreg.REG_DWORD, level.value)
