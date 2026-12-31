"""Check the braille driver in a real BRLTTY, without a remote desktop session.

Cells and keys take the way of a session: BRLTTY, the driver, the braille bridge and, in
place of the remote desktop channel, a list of messages. None of BRLTTY's own texts may
appear there.

Needs BRLTTY with its AT-SPI2 driver, the Python bindings of BrlAPI and the installed
package silkthread-brltty. Run as an ordinary user, with the staged extension:

    python3 orca/tests/container/check_braille.py build/orca/silkthread
"""

from __future__ import annotations

import json
import os
import queue
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

PACKAGE = str(Path(sys.argv[1]).resolve(strict=True))
sys.path.insert(0, PACKAGE)
# For the child processes, as the extension sets it for the braille bridge.
os.environ["PYTHONPATH"] = PACKAGE

import brlapi  # noqa: E402

from _backend.silkthread.braille_engine import BrailleEngine  # noqa: E402
from _backend.silkthread.braille_runtime import BrailleStatus  # noqa: E402
from _backend.silkthread.brltty_service import BrlttyService  # noqa: E402
from _backend.silkthread.native_braille import NativeEndpoint  # noqa: E402
from _backend.silkthread_core.wire import BRAILLE_CHANNEL, encode, hello  # noqa: E402

COLUMNS, ROWS = 40, 1
KEY_ENTER = 0xFF0D


def wait(what: str, condition: Callable[[], object], seconds: float = 15) -> object:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if found := condition():
            return found
        time.sleep(0.02)
    raise SystemExit(f"FAILED: {what}")


class Client:
    """The connected computer: gives the size of its display and keeps the cells it gets."""

    def __init__(self) -> None:
        self.input: queue.Queue[bytes] = queue.Queue()
        self.cells: list[bytes] = []
        size = encode("attribute_value", attribute="displayDimensions", value=[COLUMNS, ROWS])
        self.input.put(b"\x11" + hello(BRAILLE_CHANNEL, "check") + size)

    def read(self, timeout: float) -> bytes | None:
        try:
            return self.input.get(timeout=timeout)
        except queue.Empty:
            return None

    def write(self, data: bytes) -> None:
        message = json.loads(data)
        if message["type"] == "display":
            self.cells.append(bytes(message["cells"]))

    def close(self) -> None:
        pass


def main() -> None:
    with tempfile.TemporaryDirectory() as directory:
        status = BrailleStatus(Path(directory), ":99")
        endpoint = NativeEndpoint(status.health.directory, status.health.display)
        service = BrlttyService(status, endpoint.path)
        client = Client()
        # No answers to the heartbeat here.
        engine = BrailleEngine(lambda: client, endpoint, service=service.tick, peer_timeout=60)
        blank = bytes(COLUMNS)
        connection = None
        try:
            engine.start()
            wait("BRLTTY offers the display", engine.ready.is_set)
            print("ready:", COLUMNS, "cells")
            # Time for BRLTTY's messages at its start.
            time.sleep(3)
            if client.cells != [blank]:
                raise SystemExit(f"FAILED: cells before the first client: {client.cells}")
            print("before the first client: blank")
            connection = brlapi.Connection(
                host=f"127.0.0.1:{service.port - 4101}".encode(), auth=bytes(status.auth)
            )
            connection.enterTtyMode(1)
            connection.setFocus(1)
            pattern = bytes(range(1, COLUMNS + 1))
            connection.writeDots(pattern)
            wait("the dot patterns arrive", lambda: client.cells[-1] == pattern)
            print("output: exact")
            for action, argument, command in (
                ("route", 0, brlapi.KEY_CMD_ROUTE),
                ("route", COLUMNS - 1, brlapi.KEY_CMD_ROUTE),
                ("pan_left", 0, brlapi.KEY_CMD_FWINLT),
                ("pan_right", 0, brlapi.KEY_CMD_FWINRT),
                ("focus", 0, brlapi.KEY_CMD_HOME),
                # BRLTTY hands characters over as X key symbols, dots 1, 2 and 3 as "l".
                ("dots", 7, ord("l")),
                ("key", 1, KEY_ENTER),
                ("key", 3, brlapi.KEY_SYM_BACKSPACE),
            ):
                client.input.put(encode("braille_input", action=action, argument=argument))
                code = wait(f"{action} {argument} arrives", lambda: connection.readKey(False))
                key = connection.expandKeyCode(code)
                symbol = action in ("dots", "key")
                got = (
                    key["command"] | key["argument"]
                    if symbol
                    else (key["command"], key["argument"])
                )
                if got != (command if symbol else (command, argument)):
                    raise SystemExit(f"FAILED: {action} {argument} arrived as {key}")
            print("input: every action")
            connection.closeConnection()
            connection = None
            time.sleep(1)
            if client.cells != [blank, pattern, blank]:
                raise SystemExit(f"FAILED: cells after the last client: {client.cells[2:]}")
            print("after the last client: blank")
        finally:
            if connection is not None:
                connection.closeConnection()
            engine.close()
            service.close()


if __name__ == "__main__":
    main()
