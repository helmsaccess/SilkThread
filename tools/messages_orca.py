#!/usr/bin/env python3
"""Collect the texts of SilkThread for Orca in orca/po and update its catalogues.

Needs xgettext and msgmerge. Run it after a text changed, then translate what is new.
"""

from __future__ import annotations

import subprocess

from buildlib import ROOT

PO = ROOT / "orca/po"
SOURCES = (
    "orca/extension/silkthread",
    "orca/src/silkthread",
    "orca/installer/silkthread_installer",
)


def main() -> None:
    template = PO / "silkthread.pot"
    files = [
        path.relative_to(ROOT).as_posix()
        for source in SOURCES
        for path in sorted((ROOT / source).rglob("*.py"))
    ]
    subprocess.run(
        ["xgettext", "--language=Python", "--keyword=N_", "--from-code=UTF-8", "--no-wrap",
         "--add-location=file", "--package-name=silkthread", "-o", str(template), *files],
        check=True, cwd=ROOT, timeout=60,
    )  # fmt: skip
    for catalogue in sorted(PO.glob("*.po")):
        subprocess.run(
            ["msgmerge", "--update", "--backup=none", "--no-wrap", "--no-fuzzy-matching",
             str(catalogue), str(template)],
            check=True, timeout=60,
        )  # fmt: skip


if __name__ == "__main__":
    main()
