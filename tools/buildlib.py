"""What the builds share: version, changelog, the copy of the core and reproducible archives.

docs/development/releasing.md has the rules for versions, file names and the changelog.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core/silkthread_core"
_VERSION = re.compile(r"(?:0|[1-9]\d*)\.(0|[1-9]\d*)\.(?:0|[1-9]\d*)(-dev\.[1-9]\d*)?")
_PLACEHOLDER = 'VERSION = "0.0.0"'
# Language -> changelog and the heading of what is not released yet.
CHANGELOGS = {"en": ("CHANGELOG.md", "Unreleased"), "de": ("CHANGELOG.de.md", "Unveröffentlicht")}


def checked_version(version: str) -> str:
    """``X.Y.Z-dev.N`` with an odd Y, or ``X.Y.Z`` with an even Y for a release."""
    match = _VERSION.fullmatch(version)
    if match is None:
        raise ValueError(f"VERSION is not of the form X.Y.Z or X.Y.Z-dev.N: {version!r}")
    odd = int(match[1]) % 2 == 1
    if match[2] and not odd:
        raise ValueError(f"VERSION {version}: a development version has an odd second number")
    if not match[2] and odd:
        raise ValueError(f"VERSION {version}: a release has an even second number")
    return version


def read_version() -> str:
    """The content of ``VERSION``."""
    return checked_version((ROOT / "VERSION").read_text(encoding="utf-8").strip())


def product_version() -> str:
    """``X.Y.Z``, also of a development build."""
    return read_version().partition("-")[0]


def is_release() -> bool:
    return read_version() == product_version()


def update_channel() -> str:
    """The value of ``updateChannel`` in NVDA's manifest, as NVDA's add-on template defines it."""
    return "None" if is_release() else "dev"


def git(*arguments: str) -> str:
    result = subprocess.run(
        ["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True, timeout=60
    )
    return result.stdout.strip()


def artifact_version() -> str:
    """The version in file names and programs; a development build names its commit."""
    version = read_version()
    if is_release():
        return version
    changed = ".dirty" if git("status", "--porcelain") else ""
    return f"{version}+{git('rev-parse', '--short=8', 'HEAD')}{changed}"


def sections(language: str) -> dict[str, str]:
    """The changelog: heading without its date -> text."""
    text = (ROOT / CHANGELOGS[language][0]).read_text(encoding="utf-8")
    parts = re.split(r"^## (.+)\n", text, flags=re.MULTILINE)[1:]
    return {
        heading.partition(" (")[0]: body.strip()
        for heading, body in zip(parts[::2], parts[1::2], strict=True)
    }


def changes(language: str) -> str:
    """The changelog's section for this build: the version's own, or what is not released yet."""
    heading = product_version() if is_release() else CHANGELOGS[language][1]
    text = sections(language).get(heading)
    if not text:
        raise ValueError(f"{CHANGELOGS[language][0]} has no entries under {heading!r}")
    return text


def copy_core(destination: Path, version: str) -> None:
    """Write a copy of the core package that knows the version."""
    destination.mkdir(parents=True)
    for source in sorted(CORE.glob("*.py")):
        shutil.copyfile(source, destination / source.name)
    product = destination / "product.py"
    text = product.read_text(encoding="utf-8")
    if text.count(_PLACEHOLDER) != 1:
        raise ValueError("The version placeholder of product.py is missing")
    product.write_text(text.replace(_PLACEHOLDER, f'VERSION = "{version}"'), encoding="utf-8")


def fresh(directory: Path) -> Path:
    """An empty staging directory."""
    if directory.is_symlink():
        raise ValueError(f"Refusing a symlinked directory: {directory}")
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    return directory


def archive(stage: Path) -> bytes:
    """A ZIP of the staged tree that depends only on names and contents."""
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as target:
        for path in sorted(stage.rglob("*"), key=lambda p: p.relative_to(stage).as_posix()):
            if "__pycache__" in path.parts or path.is_dir():
                continue
            if path.is_symlink():
                raise ValueError(f"Symlink in package: {path}")
            entry = zipfile.ZipInfo(path.relative_to(stage).as_posix(), (1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            target.writestr(entry, path.read_bytes(), compresslevel=9)
    return output.getvalue()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
