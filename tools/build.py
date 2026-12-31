#!/usr/bin/env python3
"""Build all files of a release into dist/, with checksums, from a clean checkout.

The packages of the native parts are built in containers of the tested distributions, with
podman or docker. --without-packages leaves them out of the installer, which then builds them
on the user's computer; such an installer is for trying things out and is not released.
"""

from __future__ import annotations

import argparse
import importlib.util

from build_docs import build as build_docs

from build_native import RELEASED, build_packages, build_source
from build_nvda import build as build_nvda
from build_orca import build as build_orca
from buildlib import ROOT, digest, fresh, git


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--without-packages", action="store_true")
    args = parser.parse_args()
    if importlib.util.find_spec("markdown") is None:
        raise SystemExit("The Python package markdown is needed.")
    changed = git("status", "--porcelain")
    if changed:
        raise SystemExit(f"Commit or remove these changes first:\n{changed}")
    work = ROOT / "build"
    # The former files stay until all new ones are there.
    dist = fresh(work / "dist")
    source = build_source(dist, work)
    packages = fresh(work / "packages")
    if not args.without_packages:
        for tag in RELEASED:
            build_packages(source, tag, packages / tag)
    built = [
        build_nvda(dist, work),
        build_orca(dist, work, packages),
        build_docs(dist, work),
        source,
    ]
    sums = "".join(f"{digest(path.read_bytes())}  {path.name}\n" for path in built)
    (dist / "SHA256SUMS").write_text(sums, encoding="utf-8")
    target = fresh(ROOT / "dist")
    target.rmdir()
    dist.rename(target)
    print(sums, end="")


if __name__ == "__main__":
    main()
