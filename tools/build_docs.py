#!/usr/bin/env python3
"""Build dist/SilkThread-documentation-<version>.zip: the user guide and changelog as HTML.

The packages for NVDA and Orca get the same pages, made from docs/user and the changelogs.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from buildlib import CHANGELOGS, ROOT, archive, artifact_version, fresh, is_release

_PAGE = """\
<!DOCTYPE html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>{title} ({version})</title>
<style>
body {{ max-width: 60em; margin: auto; padding: 1em; font-family: sans-serif; line-height: 1.5 }}
table {{ border-collapse: collapse }}
th, td {{ border: 1px solid; padding: 0.3em; text-align: left; vertical-align: top }}
</style>
</head>
<body>
<h1>{title}</h1>
<p>SilkThread {version}</p>
{body}
</body>
</html>
"""


def _changelog(language: str) -> str:
    """The changelog without its note for contributors and, in a release, the empty section."""
    name, unreleased = CHANGELOGS[language]
    title, _, rest = (ROOT / name).read_text(encoding="utf-8").partition("\n")
    text = rest[rest.index("\n## ") :]
    if is_release():
        text = text.replace(f"\n## {unreleased}\n", "", 1)
    return f"{title}\n{text}"


def add_documents(target: Path, version: str) -> None:
    """Write <language>/guide.html and <language>/changelog.html."""
    import markdown  # type: ignore[import-untyped]  # only the packages need it

    for language in CHANGELOGS:
        guide = (ROOT / "docs/user" / language / "guide.md").read_text(encoding="utf-8")
        directory = target / language
        directory.mkdir(parents=True)
        for name, text in (("guide", guide), ("changelog", _changelog(language))):
            heading, _, rest = text.partition("\n")
            body = markdown.markdown(rest, extensions=["tables", "fenced_code"], tab_length=3)
            page = _PAGE.format(
                language=language,
                title=heading.removeprefix("# "),
                version=version,
                body=re.sub(r"<th\b", '<th scope="col"', body),
            )
            (directory / f"{name}.html").write_text(page, encoding="utf-8")


def build(dist: Path, work: Path) -> Path:
    version = artifact_version()
    stage = fresh(work / "documentation")
    name = f"SilkThread-documentation-{version}"
    add_documents(stage / name, version)
    dist.mkdir(parents=True, exist_ok=True)
    target = dist / f"{name}.zip"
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
