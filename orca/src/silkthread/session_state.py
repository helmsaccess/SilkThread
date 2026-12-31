# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The state of a remote session as the session host leaves it for the Orca extension.

The session host writes the file ``session.json`` in the private runtime
directory while it runs and, as its last act, an end record with the reason.
The end record stays until the extension has read it: the host does not wait
for the extension, and the extension does not have to look at a certain
moment.  The record names the host's process, so a host that vanished without
an end record is found as well.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, replace
from pathlib import Path

# The name of the session window's application, which Orca puts to sleep.
APP_ID = "silkthread-session"
MAX_FILE = 16384
MAX_TITLE = 256
# An end record that nobody watched for is announced only this long after it was
# written; after that the session it belongs to is of no interest any more.
END_RECORD_SECONDS = 30.0
# Whether the picture of a session that can be without is covered on this computer.
HIDDEN, VISIBLE = PICTURE_STATES = ("hidden", "visible")


@dataclass(frozen=True)
class SessionState:
    title: str = ""
    pid: int | None = None
    speech: bool = False
    braille: bool = False
    # One of PICTURE_STATES; None in a session that always shows its picture.
    picture: str | None = None
    notices: tuple[str, ...] = ()
    peer: str | None = None
    error: str | None = None
    # The session is over; ``error`` is the reason if one is known.
    ended: bool = False
    # The user closed the session on this computer.
    closed: bool = False
    # How often the user has asked for the state of the session, which Orca then says.
    status_requests: int = 0
    # The connection was lost and is being restored.
    reconnecting: bool = False

    def record(self) -> dict[str, object]:
        return {
            "title": self.title,
            "pid": self.pid,
            "speech": self.speech,
            "braille": self.braille,
            "reconnecting": self.reconnecting,
            "picture": self.picture,
            "notices": list(self.notices),
            "peer": self.peer,
            "error": self.error,
            "ended": self.ended,
            "closed": self.closed,
            "status_requests": self.status_requests,
        }

    def end(self, error: str | None, closed: bool) -> SessionState:
        """The end record of this session."""
        return replace(
            self,
            speech=False,
            braille=False,
            error=error,
            ended=True,
            closed=closed,
            reconnecting=False,
        )


def write(path: Path, state: SessionState) -> None:
    """Replaces the file atomically, so a reader never sees half of it."""
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(state.record(), handle)
    os.replace(temporary, path)


def _text(value: object, limit: int) -> str | None:
    if isinstance(value, str) and len(value) <= limit and value.isprintable():
        return value
    return None


def parse(text: str) -> SessionState:
    """The state in a file's content; an unusable content gives an empty state."""
    try:
        data = json.loads(text)
    except ValueError:
        return SessionState()
    if not isinstance(data, dict):
        return SessionState()
    pid = data.get("pid")
    notices = data.get("notices")
    requests = data.get("status_requests")
    picture = data.get("picture")
    return SessionState(
        title=_text(data.get("title"), MAX_TITLE) or "",
        pid=pid if type(pid) is int and pid > 1 else None,
        speech=data.get("speech") is True,
        braille=data.get("braille") is True,
        reconnecting=data.get("reconnecting") is True,
        picture=picture if picture in PICTURE_STATES else None,
        notices=tuple(
            key for key in (notices if isinstance(notices, list) else []) if _text(key, 64)
        ),
        peer=_text(data.get("peer"), MAX_TITLE),
        error=_text(data.get("error"), 64),
        ended=data.get("ended") is True,
        closed=data.get("closed") is True,
        status_requests=requests if type(requests) is int else 0,
    )


def read(path: Path) -> tuple[SessionState, float] | None:
    """The state and the age of the file in seconds; None if there is no file."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    except OSError:
        return SessionState(), 0.0
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        data = handle.read(MAX_FILE + 1)
    age = max(0.0, time.time() - info.st_mtime)
    if info.st_uid != os.getuid() or len(data) > MAX_FILE:
        return SessionState(), age
    return parse(data.decode("utf-8", "replace")), age


def process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as handle:
            # A process that has ended but was not collected yet does nothing any more.
            return handle.read().rsplit(")", 1)[-1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def settled(state: SessionState, alive: bool) -> SessionState:
    """The state with a vanished session host taken as the end of the session."""
    if state.ended or state.pid is None or alive:
        return state
    return state.end(None, closed=False)


def remove_leftovers(directory: Path, pid: int) -> None:
    """Removes the files a session host of this process number left when it was killed."""
    for name in (
        f"session-{pid}.status",
        f"session-{pid}.action",
        f"session-{pid}.log",
    ):
        try:
            (directory / name).unlink()
        except OSError:
            pass
