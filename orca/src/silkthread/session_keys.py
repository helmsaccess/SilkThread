# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keys of a remote session that Orca handles: keeping them from the remote side.

Orca sleeps while the session window has the focus, and its commands with it.
The keys of the session commands work there all the same, because xfreerdp,
which holds the keyboard, asks its action script about them:

- ``<script> key`` runs once per connection and lists the combinations xfreerdp
  hands to the script.  The list is a fixed superset of likely bindings plus
  the bindings current at connection start, so a binding changed in Orca during
  the connection still takes effect when it stays inside the superset.
- ``<script> key <combination>`` runs on each press of a listed combination.
  For the key of a session command it sends the command to the control socket
  of the session host.  ``key-local`` keeps the press from the remote side (the
  release still goes there); the absolute path of ``false`` makes xfreerdp send
  the key on.
- ``<script> xevent`` must answer with a line, or xfreerdp disables the script.

Any empty or unusable answer disables the script for the rest of the
connection, so the generated script always answers and never waits.  It reads
the current bindings from a file the Orca extension rewrites, and it appends
``listed`` to a status file so the session host can tell that xfreerdp uses it.
"""

from __future__ import annotations

import os
import re
import shlex
import string
from collections.abc import Iterable, Mapping

# xfreerdp's order of modifiers in a combination; see xf_keyboard_execute_action_script.
MODIFIERS = ("shift", "ctrl", "alt", "super")
# Orca KeyBinding modifier bits (Atspi.ModifierType SHIFT, CONTROL, ALT, META3).
MODIFIER_BITS = {"shift": 1 << 0, "ctrl": 1 << 2, "alt": 1 << 3, "super": 1 << 6}
# Caps Lock and Num Lock states, which xfreerdp ignores in combinations.
_LOCK_BITS = 1 << 1 | 1 << 14
NO_EVENT = "SilkThreadNoEvent"
# One line for each session command that has a key: combination, space, command.
BINDINGS_FILE = "session-keys"
CONTROL_SOCKET = "session-control.sock"
SESSION_INFO = "session.json"
COMMANDS = ("leave", "fullscreen", "status", "end")
_KEY = re.compile(r"[a-z0-9_]{1,32}\Z")

# Modifier sets and keys listed for every connection.
_SUPERSET_MODIFIERS = (
    ("shift", "alt"),
    ("ctrl", "alt"),
    ("shift", "ctrl", "alt"),
    ("ctrl", "super"),
    ("alt", "super"),
    ("shift", "super"),
    ("ctrl", "alt", "super"),
)
_SUPERSET_KEYS = (
    tuple(string.ascii_lowercase)
    + tuple(string.digits)
    + (
        "home", "end", "prior", "next", "insert", "delete", "up", "down", "left", "right",
        "return", "space", "backspace", "tab", "escape", "pause", "break", "print",
        "comma", "period", "minus", "plus", "slash", "backslash", "semicolon",
    )
)  # fmt: skip


class KeyComboError(ValueError):
    """An invalid key combination."""


def normalize(combination: str) -> str:
    """Returns the combination in xfreerdp's spelling: ``Alt+Ctrl+Home`` -> ``ctrl+alt+home``."""

    parts = combination.strip().lower().split("+")
    if len(parts) < 2 or any(not part for part in parts):
        raise KeyComboError(f"not a key combination: {combination!r}")
    *modifiers, key = parts
    if key in MODIFIERS or not _KEY.match(key):
        raise KeyComboError(f"invalid key in {combination!r}")
    if set(modifiers) - set(MODIFIERS) or len(set(modifiers)) != len(modifiers):
        raise KeyComboError(f"invalid modifiers in {combination!r}")
    if not {"ctrl", "alt", "super"} & set(modifiers):
        raise KeyComboError(f"{combination!r} needs Ctrl, Alt or Super")
    return "+".join([m for m in MODIFIERS if m in modifiers] + [key])


def x11_keysym_name(name: str) -> str:
    """The name xfreerdp reports for a keysym, e.g. ``Page_Up`` -> ``Prior``."""

    import ctypes
    import ctypes.util

    try:
        lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    except OSError:
        return name
    lib.XStringToKeysym.restype = ctypes.c_ulong
    lib.XStringToKeysym.argtypes = [ctypes.c_char_p]
    lib.XKeysymToString.restype = ctypes.c_char_p
    lib.XKeysymToString.argtypes = [ctypes.c_ulong]
    keysym = lib.XStringToKeysym(name.encode("ascii", "replace"))
    if not keysym:
        return name
    canonical = lib.XKeysymToString(keysym)
    return canonical.decode("ascii") if canonical else name


def from_binding(keysym_name: str, modifiers: int) -> str | None:
    """The combination for an Orca key binding, or None if xfreerdp cannot match it."""

    names = [name for name in MODIFIERS if modifiers & MODIFIER_BITS[name]]
    known = 0
    for name in names:
        known |= MODIFIER_BITS[name]
    if modifiers & ~known & ~_LOCK_BITS:
        # Other modifier bits (such as the Orca modifier) have no xfreerdp spelling.
        return None
    try:
        return normalize("+".join([*names, x11_keysym_name(keysym_name)]))
    except KeyComboError:
        return None


def superset() -> list[str]:
    return [
        "+".join([*modifiers, key]) for modifiers in _SUPERSET_MODIFIERS for key in _SUPERSET_KEYS
    ]


def listing(current: Iterable[str]) -> list[str]:
    result = superset()
    seen = set(result)
    for combination in current:
        if combination not in seen:
            seen.add(combination)
            result.append(combination)
    return result


def read_bindings(path: str) -> dict[str, str]:
    """The commands of BINDINGS_FILE by their combination."""
    try:
        with open(path, encoding="ascii") as handle:
            lines = handle.read(65536).splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    result = {}
    for line in lines:
        combination, _, command = line.partition(" ")
        try:
            if command in COMMANDS:
                result[normalize(combination)] = command
        except KeyComboError:
            continue
    return result


def write_bindings(path: str, bindings: Mapping[str, str]) -> None:
    """Replaces the bindings file atomically, so the script never reads half of it."""

    text = "".join(f"{normalize(c)} {command}\n" for c, command in bindings.items())
    temporary = f"{path}.{os.getpid()}.tmp"
    fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(text)
    os.replace(temporary, path)


# The shell cannot send to a socket.  Without site packages Python does it in milliseconds.
_SEND = (
    "import socket, sys; "
    "socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(sys.argv[2].encode(), sys.argv[1])"
)


def script(
    listed: Iterable[str],
    bindings_file: str,
    status_file: str,
    false_path: str,
    python: str,
    control_socket: str,
) -> str:
    """The action script; it answers every call and never blocks."""

    bindings = shlex.quote(bindings_file)
    status = shlex.quote(status_file)
    send = shlex.join([python, "-ISc", _SEND, control_socket])
    passing = shlex.quote(false_path)
    combos = "\n".join(listed)
    return f"""#!/bin/sh
# Generated by silkthread-session; see session_keys.py.
case "$1" in
key)
    if [ -z "${{2-}}" ]; then
        cat <<'EOF'
{combos}
EOF
        printf 'listed\\n' >>{status} 2>/dev/null
        exit 0
    fi
    if [ -r {bindings} ]; then
        while read -r bound command; do
            if [ "$bound" = "$2" ]; then
                {send} "$command" >/dev/null 2>&1 &
                printf 'key-local\\n'
                exit 0
            fi
        done <{bindings}
    fi
    printf '%s\\n' {passing}
    ;;
*)
    printf '{NO_EVENT}\\n'
    ;;
esac
exit 0
"""


# FreeRDP log lines meaning that the action script failed or was disabled.
SCRIPT_FAILURE = re.compile(r"ActionScript|action_script_run")
