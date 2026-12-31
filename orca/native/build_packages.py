#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build silkthread-freerdp and silkthread-brltty as packages of this distribution.

Needs the build tools named in the recipe under packaging/, no administrator rights and no
network. silkthread-brltty is built for the installed BRLTTY if its version is given; where no
package has BRLTTY's driver headers, its source is needed too.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import tarfile
from collections.abc import Iterable
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
# BRLTTY's driver definition holds the time of the build; 1 January 2026 for all packages.
BUILD_TIME = "1767225600"
PACKAGES = ("silkthread-freerdp", "silkthread-brltty")
# Build profile of the Debian recipe: no package for BRLTTY.
WITHOUT_BRLTTY = "pkg.silkthread-native.nobrltty"


def package_version(version: str) -> str:
    """``-`` separates the package release, so ``0.7.0-dev.1`` is written ``0.7.0~dev.1``."""
    return version.replace("-", "~")


def extract(member: tarfile.TarInfo, path: str) -> tarfile.TarInfo | None:
    """BRLTTY's archive has a link to an absolute path in DOS/, which nothing here needs."""
    if member.issym() and member.linkname.startswith("/"):
        return None
    return tarfile.data_filter(member, path)


def copy_source(target: Path, brltty: Path | None) -> None:
    """This source and, as ``brltty-source/``, the one of BRLTTY: an archive or a directory."""
    shutil.copytree(SOURCE, target)
    if brltty is None:
        return
    if brltty.is_file():
        with tarfile.open(brltty) as archive:
            archive.extractall(target, filter=extract)
        next(target.glob("brltty-*/")).rename(target / "brltty-source")
    else:
        shutil.copytree(brltty, target / "brltty-source", symlinks=True)


def run(command: list[str], directory: Path, **variables: str) -> None:
    environment = {**os.environ, "SOURCE_DATE_EPOCH": BUILD_TIME, **variables}
    subprocess.run(command, cwd=directory, check=True, env=environment, timeout=1800)


def build_rpm(
    version: str, brltty: str | None, source: Path | None, tag: str, work: Path
) -> Iterable[Path]:
    top = f"SilkThread-native-{version}"
    copy_source(work / top, source)
    (work / "SOURCES").mkdir()
    with tarfile.open(work / f"SOURCES/{top}.tar.gz", "w:gz") as archive:
        archive.add(work / top, top)
    macros = {
        "_topdir": str(work),
        "silkthread_version": package_version(version),
        "silkthread_source_version": version,
        "dist": f".{tag}",
    }
    if brltty is not None:
        macros["brltty_version"] = brltty
    if source is not None:
        macros["brltty_source"] = "1"
    defines = [part for key, value in macros.items() for part in ("--define", f"{key} {value}")]
    run(["rpmbuild", "-bb", *defines, str(SOURCE / "packaging/rpm/silkthread-native.spec")], work)
    return (work / "RPMS").rglob("*.rpm")


def build_deb(
    version: str, brltty: str | None, source: Path | None, tag: str, work: Path
) -> Iterable[Path]:
    tree = work / "silkthread-native"
    copy_source(tree, source)
    shutil.copytree(tree / "packaging/debian", tree / "debian")
    # The installer's payload has no executable files.
    (tree / "debian/rules").chmod(0o755)
    (tree / "debian/changelog").write_text(
        f"silkthread-native ({package_version(version)}-1~{tag}) unstable; "
        "urgency=medium\n\n"
        "  * See https://github.com/helmsaccess/SilkThread/releases\n\n"
        " -- Emanuel Helms <emanuel@helmsaccess.de>  Thu, 01 Jan 2026 00:00:00 +0000\n",
        encoding="utf-8",
    )
    variables = {"BRLTTY_VERSION": brltty or ""}
    if brltty is None:
        variables["DEB_BUILD_PROFILES"] = WITHOUT_BRLTTY
    run(["dpkg-buildpackage", "-b", "-uc", "-us"], tree, **variables)
    return work.glob("*.deb")


def build_arch(version: str, brltty: str | None, work: Path) -> Iterable[Path]:
    shutil.copyfile(SOURCE / "packaging/arch/PKGBUILD", work / "PKGBUILD")
    variables = {
        "SILKTHREAD_SOURCE": str(SOURCE),
        "SILKTHREAD_VERSION": package_version(version),
        "BRLTTY_VERSION": brltty or "",
        "PKGDEST": str(work),
    }
    run(["makepkg", "--noprogressbar", "--nocolor"], work, **variables)
    return work.glob("*.pkg.tar*")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=("rpm", "deb", "arch"))
    parser.add_argument("--brltty-version", help="version of the installed BRLTTY")
    parser.add_argument("--brltty-source", type=Path, help="its source: archive or directory")
    parser.add_argument("--tag", default="local", help="name of the distribution in RPMs and debs")
    parser.add_argument("--output", type=Path, required=True, help="directory for the packages")
    parser.add_argument("--work", type=Path, required=True, help="empty directory to build in")
    args = parser.parse_args()
    version = (SOURCE / "VERSION").read_text(encoding="utf-8").strip()
    work = args.work.resolve()
    if args.format == "arch":
        built = build_arch(version, args.brltty_version, work)
    elif args.format == "rpm":
        built = build_rpm(version, args.brltty_version, args.brltty_source, args.tag, work)
    else:
        built = build_deb(version, args.brltty_version, args.brltty_source, args.tag, work)
    args.output.mkdir(parents=True, exist_ok=True)
    # Without the packages of debug symbols.
    pattern = re.compile(rf"({'|'.join(PACKAGES)})[-_]\d")
    for path in sorted(built):
        if pattern.match(path.name):
            print(shutil.copyfile(path, args.output / path.name))


if __name__ == "__main__":
    main()
