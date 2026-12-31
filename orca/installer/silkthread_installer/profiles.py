# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Give Orca profiles that still speak through SilkThread their local speech back.

Run with the interpreter of an Orca build, which has the GObject bindings:

    python3 profiles.py APPLICATION_ID [SCHEMA_DIRECTORY]
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable, Iterable
from typing import Any

MODULE = "silkthread"


def restore(profiles: Iterable[str], root: str, settings: Callable[[str, str], Any]) -> None:
    """``settings`` opens the schema of a name, such as "Speech", at a path."""
    for profile in profiles:
        speech = settings("Speech", f"{root}{profile}/speech/")
        if speech.get_string("synthesizer") != MODULE:
            continue
        extension = settings("Extensions", f"{root}{profile}/extensions/silkthread/")
        stored = extension.get_user_value("settings")
        fallback = stored.unpack().get("fallback") if stored is not None else None
        if fallback:
            speech.set_string("synthesizer", fallback)
        else:
            speech.reset("synthesizer")


def main(application_id: str, schema_directory: str | None = None) -> None:
    from gi.repository import Gio  # type: ignore[import-untyped]

    source = Gio.SettingsSchemaSource.get_default()
    if schema_directory is not None:
        source = Gio.SettingsSchemaSource.new_from_directory(schema_directory, source, False)

    def settings(name: str, path: str) -> Any:
        return Gio.Settings.new_full(source.lookup(f"{application_id}.{name}", True), None, path)

    # Orca derives the path from its application id and lists it with the same program.
    root = f"/{application_id.lower().replace('.', '/')}/"
    listed = subprocess.run(
        ["dconf", "list", root], check=True, capture_output=True, text=True, timeout=10
    ).stdout.splitlines()
    restore([entry[:-1] for entry in listed if entry.endswith("/")], root, settings)
    Gio.Settings.sync()


if __name__ == "__main__":
    main(*sys.argv[1:])
