#!/usr/bin/env python3
"""Build dist/SilkThread-NVDA-<version>.nvda-addon.

Laid out as NVDA's developer guide describes it: manifest.ini, locale/, doc/<language>/.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from build_docs import add_documents

from buildlib import (
    ROOT,
    archive,
    artifact_version,
    changes,
    copy_core,
    digest,
    fresh,
    product_version,
    update_channel,
)

RD_PIPE = ROOT / "nvda/third_party/rd_pipe"


def compile_catalogs(locale: Path) -> None:
    """Replaces each catalogue's source by the compiled form NVDA reads."""
    for source in sorted(locale.glob("*/LC_MESSAGES/*.po")):
        subprocess.run(
            ["msgfmt", "--check-format", "-o", str(source.with_suffix(".mo")), str(source)],
            check=True,
            timeout=60,
        )
        source.unlink()


def stage_sources(stage: Path, version: str) -> None:
    """The add-on's Python sources as the package holds them: with the copy of the core."""
    shutil.copytree(
        ROOT / "nvda/addon",
        stage,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    copy_core(stage / "lib/silkthread_core", version)


def add_rd_pipe(destination: Path) -> None:
    """RD Pipe with its licence and origin; refuses binaries other than the recorded ones."""
    for line in (RD_PIPE / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split()
        data = (RD_PIPE / name).read_bytes()
        if digest(data) != expected:
            raise ValueError(f"RD Pipe file does not match SHA256SUMS: {name}")
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    shutil.copyfile(RD_PIPE / "README.md", destination / "README.md")
    shutil.copyfile(ROOT / "LICENSES/AGPL-3.0.txt", destination / "AGPL-3.0.txt")


def build(dist: Path, work: Path) -> Path:
    version = artifact_version()
    stage = fresh(work / "nvda")
    stage_sources(stage, version)
    add_rd_pipe(stage / "dll")
    compile_catalogs(stage / "locale")
    # NVDA's rules want X.Y.Z in the manifest; the build is named in the core's product.py.
    manifest = (ROOT / "nvda/manifest.ini.in").read_text(encoding="utf-8")
    manifest = manifest.replace("@VERSION@", product_version())
    manifest = manifest.replace("@CHANNEL@", update_channel())
    (stage / "manifest.ini").write_text(
        manifest.replace("@CHANGELOG@", changes("en")), encoding="utf-8"
    )
    with (stage / "locale/de/manifest.ini").open("a", encoding="utf-8") as translated:
        translated.write(f'changelog = """{changes("de")}"""\n')
    add_documents(stage / "doc", version)
    shutil.copyfile(ROOT / "LICENSE", stage / "COPYING.txt")
    shutil.copyfile(ROOT / "NOTICE.md", stage / "NOTICE.md")
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f"SilkThread-NVDA-{version}.nvda-addon"
    target.write_bytes(archive(stage))
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "dist")
    parser.add_argument("--work", type=Path, default=ROOT / "build")
    args = parser.parse_args()
    print(build(args.dist, args.work))


if __name__ == "__main__":
    main()
