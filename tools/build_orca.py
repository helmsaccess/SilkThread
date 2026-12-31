#!/usr/bin/env python3
"""Build dist/SilkThread-Orca-<version>.run.

It holds the extension, the source of the native parts and the packages of them that
tools/build_native.py has built; see docs/development/installer.md.
"""

from __future__ import annotations

import argparse
import base64
import shutil
import subprocess
import sys
from pathlib import Path

from build_docs import add_documents

from build_native import NATIVE, stage_source
from buildlib import ROOT, archive, artifact_version, copy_core, digest, fresh

sys.path.append(str(NATIVE))
from build_packages import package_version  # noqa: E402

_IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def stage_extension(stage: Path, version: str) -> Path:
    """Put the extension together: its own code, the backend and the core."""
    package = stage / "silkthread"
    shutil.copytree(ROOT / "orca/extension/silkthread", package, ignore=_IGNORE)
    shutil.copytree(ROOT / "orca/src/silkthread", package / "_backend/silkthread", ignore=_IGNORE)
    entry = package / "__init__.py"
    text = entry.read_text(encoding="utf-8")
    entry.write_text(text.replace("@VERSION@", version), encoding="utf-8")
    copy_core(package / "_backend/silkthread_core", version)
    shutil.copyfile(ROOT / "LICENSE", package / "COPYING")
    for source in sorted((ROOT / "orca/po").glob("*.po")):
        catalogue = package / "locale" / source.stem / "LC_MESSAGES/silkthread.mo"
        catalogue.parent.mkdir(parents=True)
        subprocess.run(
            ["msgfmt", "--check-format", "-o", str(catalogue), str(source)],
            check=True,
            timeout=60,
        )
    return package


def copy_packages(source: Path, target: Path, version: str) -> None:
    """Take over the packages built for each distribution, all of this version."""
    for path in sorted(source.glob("*/*.rpm")):
        if f"-{package_version(version)}-" not in path.name:
            raise ValueError(f"{path} is not of version {version}: build it again")
        (target / path.parent.name).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target / path.parent.name / path.name)


def build(dist: Path, work: Path, packages: Path = ROOT / "build/packages") -> Path:
    version = artifact_version()
    stage = fresh(work / "orca")
    add_documents(stage_extension(stage, version) / "doc", version)
    installer = ROOT / "orca/installer/silkthread_installer"
    shutil.copytree(installer, stage / installer.name, ignore=_IGNORE)
    stage_source(stage / "native")
    copy_packages(packages, stage / "packages", version)
    payload = archive(stage)
    bootstrap = (ROOT / "orca/installer/bootstrap.py").read_text(encoding="utf-8")
    for key, value in (
        ("@VERSION@", version),
        ("@SHA256@", digest(payload)),
        ("@PAYLOAD@", base64.b64encode(payload).decode("ascii")),
    ):
        bootstrap = bootstrap.replace(key, value)
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f"SilkThread-Orca-{version}.run"
    target.write_text(bootstrap, encoding="utf-8")
    target.chmod(0o755)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--work", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    print(build(args.dist, args.work))


if __name__ == "__main__":
    main()
