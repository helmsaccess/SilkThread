#!/usr/bin/env python3
"""Check VERSION and the changelogs against the rules in docs/development/releasing.md.

With a tag, also whether that tag may be released from this commit.
"""

from __future__ import annotations

import re
import sys

from buildlib import CHANGELOGS, ROOT, changes, is_release, read_version, sections


def changelog_problems() -> list[str]:
    found = []
    released = {}
    for language, (name, unreleased) in CHANGELOGS.items():
        headings = re.findall(r"^## (.+)$", (ROOT / name).read_text(encoding="utf-8"), re.MULTILINE)
        if headings[:1] != [unreleased]:
            found.append(f"{name}: the first section has to be {unreleased!r}")
        for heading in headings[1:]:
            if not re.fullmatch(r"\d+\.\d+\.\d+ \(\d{4}-\d{2}-\d{2}\)", heading):
                found.append(f"{name}: {heading!r} is not of the form 'X.Y.Z (YYYY-MM-DD)'")
        released[language] = headings[1:]
        try:
            changes(language)
        except ValueError as error:
            found.append(str(error))
        if is_release() and sections(language).get(unreleased):
            found.append(f"{name}: a release leaves nothing under {unreleased!r}")
    if released["en"] != released["de"]:
        found.append("the changelogs do not have the same versions")
    return found


def tag_problem(tag: str, version: str) -> str | None:
    if tag != f"v{version}":
        return f"tag {tag} does not match VERSION {version}"
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        return f"VERSION {version} is not a release version"
    return None


def main(arguments: list[str]) -> int:
    if len(arguments) > 1:
        print("usage: check_release.py [TAG]", file=sys.stderr)
        return 2
    try:
        version = read_version()
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    found = changelog_problems()
    problem = tag_problem(arguments[0], version) if arguments else None
    if problem:
        found.append(problem)
    for text in found:
        print(text, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
