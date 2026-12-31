#!/usr/bin/env python3
"""Build the native parts (orca/native): the source archive, and packages in a container."""

from __future__ import annotations

import argparse
import gzip
import io
import shutil
import subprocess
import tarfile
from pathlib import Path

from buildlib import ROOT, artifact_version, fresh

NATIVE = ROOT / "orca/native"
# Tag in the package names -> image. The installer has the packages of the released ones.
IMAGES = {
    "leap16.1": "registry.opensuse.org/opensuse/leap:16.1",
    "tumbleweed": "registry.opensuse.org/opensuse/tumbleweed:latest",
    "fc44": "registry.fedoraproject.org/fedora:44",
    "deb13": "docker.io/library/debian:trixie",
    "arch": "docker.io/library/archlinux:latest",
}
RELEASED = ("leap16.1", "tumbleweed")


def stage_source(target: Path) -> None:
    """The source as it is released: the directory, the licence and the version."""
    shutil.copytree(NATIVE, target, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copyfile(ROOT / "LICENSE", target / "LICENSE")
    (target / "VERSION").write_text(artifact_version() + "\n", encoding="utf-8")


def build_source(dist: Path, work: Path) -> Path:
    """The source archive; it depends only on names and contents."""
    top = f"SilkThread-native-{artifact_version()}"
    stage = fresh(work / "native") / top
    stage_source(stage)
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for path in sorted(p for p in stage.rglob("*") if p.is_file()):
            entry = tarfile.TarInfo(path.relative_to(stage.parent).as_posix())
            entry.size = path.stat().st_size
            entry.mode = 0o755 if path.name in ("rules", "build_packages.py") else 0o644
            with path.open("rb") as source:
                archive.addfile(entry, source)
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f"{top}.tar.gz"
    target.write_bytes(gzip.compress(data.getvalue(), mtime=0))
    return target


def build_packages(source: Path, tag: str, output: Path) -> None:
    """Build the packages from the source archive in a fresh container of the distribution."""
    engine = shutil.which("podman") or shutil.which("docker")
    if engine is None:
        raise SystemExit("podman or docker is needed to build the native packages")
    fresh(output)
    command = [engine, "run", "--rm"]
    command += ["-v", f"{ROOT / 'tools/native_package.sh'}:/native_package.sh:ro,z"]
    command += ["-v", f"{source.resolve()}:/source.tar.gz:ro,z", "-v", f"{output.resolve()}:/out:z"]
    subprocess.run([*command, IMAGES[tag], "sh", "/native_package.sh", tag], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tags", nargs="*", metavar="TAG", help=", ".join(IMAGES))
    parser.add_argument("--output", type=Path, default=ROOT / "build/packages")
    args = parser.parse_args()
    source = build_source(ROOT / "build/source", ROOT / "build")
    print(source)
    for tag in args.tags:
        build_packages(source, tag, args.output / tag)


if __name__ == "__main__":
    main()
