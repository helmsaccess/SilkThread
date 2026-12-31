# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""BrlAPI client that keeps BRLTTY's own texts off the display and shows that it answers.

BRLTTY shows its messages and the text of its screen driver as long as no client fills the
display: before Orca connects, while braille is off in Orca and after Orca has ended. This
one fills it with blanks at the lowest priority, so any output of Orca wins.
"""

from __future__ import annotations

import contextlib
import os
import threading
import time
from pathlib import Path

import brlapi

# How often BRLTTY is asked, and how long an answer may take.
ASK_SECONDS = 5
ANSWER_SECONDS = 2
# Above 0, which switches the output of a client off. Orca uses 50 and more.
LOWEST_PRIORITY = 1


class BrailleFiller(threading.Thread):
    """Ends by itself when BRLTTY ends, does not have ``cells`` cells or refuses the connection.

    A call to a BRLTTY that hangs returns when that process ends.
    """

    def __init__(self, port: int, auth: Path, cells: int) -> None:
        super().__init__(name="silkthread-braille-filler", daemon=True)
        self.port = port
        self.auth = auth
        self.cells = cells
        self.answered: float | None = None
        self.stopped = threading.Event()

    def answers(self, now: float) -> bool:
        return (
            self.is_alive()
            and self.answered is not None
            and now - self.answered < ASK_SECONDS + ANSWER_SECONDS
        )

    def run(self) -> None:
        with contextlib.suppress(brlapi.OperationError, OSError):
            # The host and auth parameters of the binding require bytes.
            connection = brlapi.Connection(
                host=f"127.0.0.1:{self.port - 4101}".encode("ascii"), auth=os.fsencode(self.auth)
            )
            try:
                connection.setParameter(brlapi.PARAM_CLIENT_PRIORITY, 0, 0, LOWEST_PRIORITY)
                connection.enterTtyModeWithPath()
                connection.ignoreKeys(brlapi.rangeType_all, [0])
                connection.writeText("")
                while not self.stopped.is_set():
                    # BRLTTY answers in order: the blanks have reached the driver by now. The
                    # property displaySize would only repeat its first answer.
                    columns, rows = connection.getParameter(
                        brlapi.PARAM_DISPLAY_SIZE, 0, brlapi.PARAMF_GLOBAL
                    )
                    if columns * rows != self.cells:
                        break
                    self.answered = time.monotonic()
                    self.stopped.wait(ASK_SECONDS)
            finally:
                connection.closeConnection()
