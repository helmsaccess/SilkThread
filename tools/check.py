#!/usr/bin/env python3
"""Run the checks of the pull request workflow: tests, lint and types."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

from build_nvda import stage_sources
from build_orca import stage_extension
from buildlib import ROOT, artifact_version, fresh

COMMANDS = (
    (sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", "."),
    ("ruff", "check", "."),
    ("mypy",),
    (sys.executable, "-B", "tools/check_release.py"),
)
ORCA_COMMAND = (sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".")


# The tests of SilkThread for NVDA use a few real modules from NVDA's source.
NVDA_COMMAND = (sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-t", ".")


def nvda_source() -> Path | None:
    """The source directory of an NVDA checkout, if there is one."""
    source = Path(os.environ.get("NVDA_SOURCE", ROOT.parent / "nvda" / "source")).resolve()
    return source if (source / "baseObject.py").is_file() else None


NO_SOURCE = "no NVDA source; set NVDA_SOURCE to the source directory of a checkout"


def check_nvda_types(source: Path) -> int:
    stage = fresh(ROOT / "build" / "nvda-types")
    stage_sources(stage, artifact_version())
    environment = os.environ | {"NVDA_SOURCE": str(source)}
    command = ["mypy", "--config-file", str(ROOT / "nvda/mypy.ini"), "."]
    print("+ mypy (NVDA add-on)", flush=True)
    return subprocess.run(command, cwd=stage, env=environment, check=False, timeout=600).returncode


def check_orca_types() -> int:
    """Strict types of the backend as it is built, with the core in place."""
    package = stage_extension(fresh(ROOT / "build" / "orca-types"), artifact_version())
    environment = os.environ | {"MYPYPATH": str(ROOT / "orca/stubs")}
    command = ["mypy", "--config-file", str(ROOT / "orca/mypy.ini"), "-p", "_backend"]
    print("+ mypy (backend for Orca)", flush=True)
    return subprocess.run(
        command, cwd=package, env=environment, check=False, timeout=600
    ).returncode


def nvda_tests_missing() -> str | None:
    """Why the NVDA tests cannot run here, or None."""
    if sys.version_info < (3, 13):
        return "Python 3.13, NVDA's version, is needed"
    if nvda_source() is None:
        return NO_SOURCE
    if importlib.util.find_spec("serial") is None:
        return "pyserial is not installed"
    return None


def main() -> int:
    failed = []
    skipped = []
    commands = [(command, ROOT) for command in COMMANDS]
    commands.append((ORCA_COMMAND, ROOT / "orca"))
    missing = nvda_tests_missing()
    if missing is None:
        commands.append((NVDA_COMMAND, ROOT / "nvda"))
    else:
        skipped.append(f"NVDA tests ({missing})")
    for command, directory in commands:
        print("+", " ".join(command), f"(in {directory.name})", flush=True)
        try:
            result = subprocess.run(command, cwd=directory, check=False, timeout=600)
        except FileNotFoundError:
            print(f"not installed: {command[0]}", flush=True)
            failed.append(command[0])
            continue
        if result.returncode:
            failed.append(command[0])
    try:
        if check_orca_types():
            failed.append("mypy (backend for Orca)")
    except FileNotFoundError:
        failed.append("mypy")
    source = nvda_source()
    if source is None:
        skipped.append(f"NVDA types ({NO_SOURCE})")
    else:
        try:
            if check_nvda_types(source):
                failed.append("mypy (NVDA add-on)")
        except FileNotFoundError:
            failed.append("mypy")
    if skipped:
        print("skipped, not passed:", ", ".join(skipped))
    if failed:
        print("failed:", ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
