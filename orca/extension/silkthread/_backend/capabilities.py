"""What this computer offers SilkThread for Orca, found by looking for it.

Programs, versions, libraries and drivers are searched where distributions put
them; the name of the distribution is not asked here.  Stdlib only: the installer
loads this file from its payload before anything is installed.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import re
import shutil
import subprocess
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

SPEECH_DISPATCHER = (0, 12)
# libdir variants: openSUSE and Fedora, Arch, Debian and Ubuntu.
LIBRARY_DIRECTORIES = ("usr/lib64", "usr/lib", "usr/lib/*-linux-gnu")
# FreeRDP 3's client; Debian and Ubuntu add the major version.
FREERDP_CLIENTS = ("xfreerdp3", "xfreerdp")
ADDIN = "freerdp3/libsilkthread-client.so"
# BRLTTY's drivers: SilkThread's for the display, and BRLTTY's own for dot input on the desktop.
BRAILLE_DRIVER = "brltty/libbrlttybst.so"
SCREEN_DRIVER = "brltty/libbrlttyxa2.so"


def N_(text: str) -> str:
    """Marks a text for translation; the installer translates it when it prints it."""
    return text


# What can be missing.  The installer knows the packages for it.
SPEECH_DISPATCHER_PART = N_("Speech Dispatcher 0.12 or later")
XRDP_PART = N_("xrdp (libxrdpapi)")
BRLTTY_PART = N_("BRLTTY")
BRLAPI_PART = N_("the Python bindings of BrlAPI")
SCREEN_DRIVER_PART = N_("BRLTTY's AT-SPI2 driver")
DRIVER_PART = N_("SilkThread's braille driver (package silkthread-brltty)")
FREERDP_PART = N_("FreeRDP 3 (xfreerdp)")
ADDIN_PART = N_("SilkThread's add-in for FreeRDP (package silkthread-freerdp)")


@dataclass(frozen=True)
class Feature:
    name: str
    # What this computer lacks for it.
    missing: tuple[str, ...]


class System:
    """The computer to look at; tests give it another root and programs."""

    def __init__(
        self,
        root: Path = Path("/"),
        environ: Mapping[str, str] | None = None,
        which: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self.root = root
        self.environ = os.environ if environ is None else environ
        self.which = which

    def library(self, relative: str) -> Path | None:
        for directory in LIBRARY_DIRECTORIES:
            for found in sorted(self.root.glob(f"{directory}/{relative}")):
                if found.is_file():
                    return found
        return None

    def version(self, program: str) -> tuple[int, ...] | None:
        """The first version number in ``program --version``."""
        path = self.which(program)
        if path is None:
            return None
        try:
            result = subprocess.run(
                [path, "--version"], capture_output=True, text=True, timeout=15, check=False
            )
        except (OSError, subprocess.SubprocessError):
            return None
        match = re.search(r"(\d+)\.(\d+)", result.stdout + result.stderr)
        return (int(match[1]), int(match[2])) if match else None

    def python_module(self, name: str) -> bool:
        # The installer asks again after it was installed.
        importlib.invalidate_caches()
        return importlib.util.find_spec(name) is not None


def xrdp_library(system: System) -> Path | None:
    """The xrdp library of this computer, or the one the environment names."""
    configured = system.environ.get("SILKTHREAD_XRDP_LIBRARY")
    if configured is not None:
        path = Path(configured)
        return path if path.is_absolute() and path.is_file() else None
    return system.library("xrdp/libxrdpapi.so") or system.library("xrdp/libxrdpapi.so.0")


def freerdp_client(system: System) -> str | None:
    """The first installed FreeRDP client, as an absolute path."""
    return next(filter(None, map(system.which, FREERDP_CLIENTS)), None)


def incoming_speech(system: System) -> Feature:
    missing = []
    version = system.version("speech-dispatcher")
    if version is None or version < SPEECH_DISPATCHER:
        missing.append(SPEECH_DISPATCHER_PART)
    if xrdp_library(system) is None:
        missing.append(XRDP_PART)
    return Feature(
        N_("Speech in incoming sessions (from another computer to this one)"), tuple(missing)
    )


def incoming_braille(system: System) -> Feature:
    missing = []
    if system.which("brltty") is None:
        missing.append(BRLTTY_PART)
    if not system.python_module("brlapi"):
        missing.append(BRLAPI_PART)
    if system.library(SCREEN_DRIVER) is None:
        missing.append(SCREEN_DRIVER_PART)
    if system.library(BRAILLE_DRIVER) is None:
        missing.append(DRIVER_PART)
    if xrdp_library(system) is None:
        missing.append(XRDP_PART)
    return Feature(
        N_("Braille in incoming sessions (from another computer to this one)"), tuple(missing)
    )


def outgoing_sessions(system: System) -> Feature:
    missing = []
    if freerdp_client(system) is None:
        missing.append(FREERDP_PART)
    if system.library(ADDIN) is None:
        missing.append(ADDIN_PART)
    return Feature(N_("Outgoing sessions (from this computer to another)"), tuple(missing))


def features(system: System) -> list[Feature]:
    return [incoming_speech(system), incoming_braille(system), outgoing_sessions(system)]
