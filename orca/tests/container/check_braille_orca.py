"""Check braille with a real Orca whose extension switches to the remote display by itself.

Both ends run here. The connected computer: a BRLTTY as the user's own and the client's
connection to it. The session: the extension in Orca, SilkThread's BRLTTY and a text field.
Only the remote desktop channel between them is missing; a list of messages stands for it.

Needs Orca 52, Xvfb, marco, BRLTTY with its AT-SPI2 driver, the Python bindings of BrlAPI, GTK 3
and the installed package silkthread-brltty. Run as an ordinary user, like check_load.py:

    python3 orca/tests/container/check_braille_orca.py <staged extension> <.run>
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

from check_braille import (
    COLUMNS,
    ROWS,
    BrailleEngine,
    BrailleStatus,
    BrlttyService,
    Client,
    NativeEndpoint,
    encode,
    wait,
)
from check_load import SERVICE, Desktop

from _backend.silkthread.client_output import BrlapiDisplay
from _backend.silkthread_core.braille_actions import BrailleAction

BLANK = bytes(COLUMNS)
FIELD = """
import sys, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window, entry = Gtk.Window(title="Field"), Gtk.Entry()
window.add(entry)
entry.connect("changed", lambda entry: print(entry.get_text(), file=sys.stderr, flush=True))
window.show_all()
Gtk.main()
"""


def main() -> None:
    installer = Path(sys.argv[2]).resolve(strict=True)
    with tempfile.TemporaryDirectory() as directory:
        desktop = Desktop(Path(directory))
        closing = [desktop.close]
        try:
            desktop.start()
            # For the BRLTTY and the status file of the session, started from here.
            os.environ.update(desktop.env)
            os.environ.pop("PYTHONPATH", None)
            desktop.spawn(["marco", "--no-composite"])
            desktop.run([sys.executable, str(installer)])

            status = BrailleStatus()
            # Its lock keeps the extension's own bridge, which has no channel here, away.
            endpoint = NativeEndpoint(status.health.directory, status.health.display)
            service = BrlttyService(status, endpoint.path)
            client = Client()
            engine = BrailleEngine(
                lambda: client, endpoint, service.publish, service.tick, peer_timeout=600
            )
            closing[:0] = [engine.close, service.close]

            local = Path(directory) / "local"
            local.mkdir(mode=0o700)
            os.environ["PYTHONPATH"] = sys.argv[1]
            own = BrailleStatus(local, ":98")
            keyboard = NativeEndpoint(local, ":98")
            own_service = BrlttyService(own, keyboard.path)
            closing[:0] = [own_service.close, keyboard.shutdown]
            keyboard.open(COLUMNS, ROWS)

            def own_tick() -> bool:
                keyboard.poll()
                return own_service.tick((COLUMNS, ROWS), keyboard.connected)

            wait("the connected computer's BRLTTY is ready", own_tick)
            address = {
                "BRLAPI_HOST": f"127.0.0.1:{own_service.port - 4101}",
                "BRLAPI_AUTH": str(own.auth),
            }
            os.environ.update(address)
            display = BrlapiDisplay()
            for name in address:
                del os.environ[name]
            closing.insert(0, display.close)

            log = Path(directory) / "orca.log"
            desktop.spawn(["orca", f"--debug-file={log}"])
            wait("Orca is ready", lambda: desktop.owned(SERVICE), 60)
            engine.start()
            wait("the display of the session is ready", engine.ready.is_set)

            def switch(on: bool) -> None:
                desktop.gdbus(
                    SERVICE,
                    "/org/gnome/Orca1/Service/BraillePresenter",
                    "org.freedesktop.DBus.Properties.Set",
                    "org.gnome.Orca1.BraillePresenter",
                    "BrailleIsEnabled",
                    f"<{str(on).lower()}>",
                )

            def orca_shows() -> bool:
                return client.cells[-1] != BLANK

            time.sleep(8)
            print("no window: blank" if not orca_shows() else "no window: Orca's text")
            texts = Path(directory) / "texts"
            with texts.open("wb") as stream:
                desktop.spawn([sys.executable, "-c", FIELD], stderr=stream)
            wait("Orca shows the field", orca_shows)
            time.sleep(3)

            def type_dots(expected: str) -> None:
                for dots in (31, 1, 0, 3, 9):
                    keyboard.send_input(BrailleAction("dots", dots))
                    action = display.read_action(3)
                    if action != ("dots", dots):
                        raise SystemExit(f"FAILED: the client reads dots {dots} as {action}")
                    client.input.put(encode("braille_input", action="dots", argument=dots))
                    time.sleep(0.5)
                wait(
                    f"the field contains {expected!r}",
                    lambda: texts.read_text().splitlines()[-1:] == [expected],
                )

            type_dots("qa bc")
            print("dots: typed")
            shown = client.cells[-1]
            switch(False)
            wait("nothing after braille is turned off in Orca", lambda: client.cells[-1] == BLANK)
            time.sleep(3)
            if orca_shows():
                raise SystemExit("FAILED: braille came back although it is turned off in Orca")
            switch(True)
            wait("the same line after braille is turned on", lambda: client.cells[-1] == shown)
            print("Orca's switch: off and on")
            type_dots("qa bcqa bc")
            print("dots after the switch: typed")
        finally:
            for close in closing:
                close()
    print("PASS")


if __name__ == "__main__":
    main()
