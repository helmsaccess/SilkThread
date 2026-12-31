#!/usr/bin/env python3
"""Print the text of the GitHub release: the changelog's section and what each file is for."""

from __future__ import annotations

from buildlib import changes, product_version

FILES = """\
## Files

- `SilkThread-NVDA-{version}.nvda-addon`: SilkThread for NVDA; open it on Windows with NVDA.
- `SilkThread-Orca-{version}.run`: SilkThread for Orca; run it on Linux as the user of Orca.
- `SilkThread-documentation-{version}.zip`: user guide and changelog as web pages, English and \
German. Both products contain them.
- `SilkThread-native-{version}.tar.gz`: source of the native parts for own packages. The \
installer contains it.
- `SHA256SUMS`: checksums.

Requirements, installation and tested systems: \
[README]({tree}/README.md), user guide: [English]({tree}/docs/user/en/guide.md), \
[Deutsch]({tree}/docs/user/de/guide.md)."""


def notes() -> str:
    version = product_version()
    tree = f"https://github.com/helmsaccess/SilkThread/blob/v{version}"
    return f"{changes('en')}\n\n{FILES.format(version=version, tree=tree)}"


if __name__ == "__main__":
    print(notes())
