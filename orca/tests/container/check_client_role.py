#!/usr/bin/env python3
"""Outgoing sessions end to end: a real Orca opens a real RDP session with the extension.

Run as root in a throwaway container without network that has Orca 52, the package
silkthread-freerdp, xrdp with xorgxrdp, FreeRDP, Xvfb, marco, wmctrl, xdotool, Speech
Dispatcher with espeak-ng and dconf.  Nothing here may run on a real host: it creates two
local accounts and starts xrdp.

    python3 orca/tests/container/check_client_role.py dist/SilkThread-Orca-*.run

Client side: Orca with the installed extension on its own X display with a window manager.
The keys are pressed on that display, and what Orca says is read from its debug log.
Server side: an xrdp session with a window that records every key it gets, and the engine
of incoming sessions, which speaks a numbered sentence every few seconds.  With ``--orca``
a second real Orca with the installed extension runs there instead.

``--quality`` sets the extension's picture quality; with ``none`` the key scenarios include
switching the picture on and off, and the screen is compared with the one of the server.
``--problems`` runs only the cases with a missing or unusable FreeRDP add-in.
"""

from __future__ import annotations

import argparse
import ctypes
import ctypes.util
import json
import os
import pwd
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path

SERVER_USER, CLIENT_USER = "rdpserver", "rdpclient"
ADDIN = Path("/usr/lib64/freerdp3/libsilkthread-client.so")
TITLE = "Office"
REMOTE_SPOKEN = "Speech of the connected computer is in use."
SETTINGS = "/org/gnome/orca/"
GLOBAL = "F9"
HIDDEN = ", picture off"

SERVER = r"""
import json, sys, threading, time
sys.path.insert(0, sys.argv[1])
from _backend.silkthread.engine import Engine
from _backend.silkthread.host_speech import request
from _backend.silkthread.runtime import GlobalValues
from _backend.silkthread.transport import XrdpChannel
from _backend.silkthread.utterance import parse
def note(text):
    with open(sys.argv[2], "a") as log:
        log.write(text + "\n")
finished = threading.Event()
engine = Engine(lambda: XrdpChannel("SILKTHREAD-SPEECH"),
                lambda text: finished.set() if text.endswith("702 END") else None,
                connect_timeout=5)
engine.start()
count = 0
while True:
    if not engine.ready.wait(1):
        continue
    count += 1
    finished.clear()
    text = f"<speak>Remote sentence {count}</speak>"
    engine.speak(request("SPEAK", parse(text), {"language": "en"}, engine.output, GlobalValues()))
    note(f"spoken {count}" if finished.wait(10) else f"unfinished {count}")
    time.sleep(3)
"""

# A window with the focus that records the keys and, on request, changes its picture: a
# text page that scrolls a line each second and a new page with a photo-like image each ten.
KEYS = r"""
import os, random, sys
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
window = Gtk.Window(title="remote keys")
window.set_default_size(Gdk.Screen.width(), Gdk.Screen.height())
view = Gtk.TextView()
picture = Gtk.Image()
box = Gtk.Box()
box.pack_start(view, True, True, 0)
box.pack_start(picture, False, False, 0)
window.add(box)
def pressed(_window, event):
    with open(sys.argv[1], "a") as log:
        log.write(Gdk.keyval_name(event.keyval) + "\n")
    return True
window.connect("key-press-event", pressed)
window.connect("map-event", lambda *_: GLib.timeout_add(
    300, lambda: window.get_window().focus(0)))
random.seed(1)
lines, ticks = [], [0]
def photo():
    size = 480
    small = GdkPixbuf.Pixbuf.new_from_bytes(
        GLib.Bytes.new(random.randbytes(24 * 24 * 3)), GdkPixbuf.Colorspace.RGB, False, 8,
        24, 24, 24 * 3)
    picture.set_from_pixbuf(small.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR))
    GLib.timeout_add(400, capture)
def capture():
    # What the client is compared with.
    root = Gdk.get_default_root_window()
    image = Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height())
    image.savev(sys.argv[3] + ".new", "png", [], [])
    os.replace(sys.argv[3] + ".new", sys.argv[3])
def change():
    ticks[0] += 1
    if ticks[0] % 10 == 1:
        photo()
    lines.append(" ".join(random.choice(("remote", "text", "of", "a", "page", "which", "moves"))
                          for _ in range(12)))
    view.get_buffer().set_text("\n".join(lines[-40:]))
    return True
if sys.argv[2] == "moving":
    GLib.timeout_add(1000, change)
window.show_all()
Gtk.main()
"""

LOCAL_WINDOW = r"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
window = Gtk.Window(title="Local window")
window.add(Gtk.Entry())
window.show_all()
Gtk.main()
"""

# A global key as desktops have them.  It works everywhere except under the keyboard grab
# of xfreerdp, so that the session gets it only while that grab is active.
GLOBAL_KEY = r"""
import ctypes, ctypes.util, sys
x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
x.XOpenDisplay.restype = ctypes.c_void_p
x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
x.XDefaultRootWindow.restype = x.XStringToKeysym.restype = ctypes.c_ulong
x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
x.XGrabKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong] + [
    ctypes.c_int] * 3
x.XNextEvent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
display = x.XOpenDisplay(None)
code = x.XKeysymToKeycode(display, x.XStringToKeysym(sys.argv[1].encode())) & 0xFF
x.XGrabKey(display, code, 1 << 15, x.XDefaultRootWindow(display), 0, 1, 1)  # AnyModifier
event = (ctypes.c_long * 24)()
while True:
    x.XNextEvent(display, event)
    if ctypes.cast(event, ctypes.POINTER(ctypes.c_int))[0] == 2:  # KeyPress
        print("pressed", flush=True)
"""

SCREENSHOT = r"""
import sys
import gi
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk
root = Gdk.get_default_root_window()
Gdk.pixbuf_get_from_window(root, 0, 0, root.get_width(), root.get_height()).savev(
    sys.argv[1], "png", [], [])
"""

# Compares the screen with the server's where that shows its photo, and counts the colours
# of the whole screen: a mean difference per colour value, and the number of colours.
COMPARE = r"""
import sys
import gi
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf
here, there = (GdkPixbuf.Pixbuf.new_from_file(path) for path in sys.argv[1:3])
def photo(image):
    x, y = image.get_width() - 440, image.get_height() // 2 - 200
    part = image.new_subpixbuf(x, y, 400, 400).scale_simple(40, 40, GdkPixbuf.InterpType.BILINEAR)
    data, row, channels = part.get_pixels(), part.get_rowstride(), part.get_n_channels()
    return [data[y * row + x * channels + c]
            for y in range(40) for x in range(40) for c in range(3)]
pairs = list(zip(photo(here), photo(there)))
data, row, channels = here.get_pixels(), here.get_rowstride(), here.get_n_channels()
colours = set()
for y in range(here.get_height()):
    line = data[y * row:y * row + here.get_width() * channels]
    colours.update(zip(line[0::channels], line[1::channels], line[2::channels]))
print(round(sum(abs(a - b) for a, b in pairs) / len(pairs)), len(colours))
"""


def wait_for(what: str, condition: Callable[[], object], seconds: float = 20) -> None:
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() >= end:
            raise AssertionError(f"timed out after {seconds:g} s: {what}")
        time.sleep(0.05)


class Keyboard:
    """Presses keys on the display without the start of a process between them."""

    def __init__(self) -> None:
        self.x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        self.test = ctypes.CDLL(ctypes.util.find_library("Xtst") or "libXtst.so.6")
        self.x.XOpenDisplay.restype = ctypes.c_void_p
        self.x.XStringToKeysym.restype = ctypes.c_ulong
        self.x.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        self.x.XFlush.argtypes = [ctypes.c_void_p]
        self.test.XTestFakeKeyEvent.argtypes = [
            ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong
        ]  # fmt: skip
        self.display = ctypes.c_void_p(self.x.XOpenDisplay(None))

    def event(self, name: str, down: bool) -> None:
        code = self.x.XKeysymToKeycode(self.display, self.x.XStringToKeysym(name.encode()))
        self.test.XTestFakeKeyEvent(self.display, code & 0xFF, down, 0)
        self.x.XFlush(self.display)

    def press(self, combination: str) -> float:
        """Presses a combination such as ``Shift_L+Alt_L+s``; the time its last key went down."""
        *modifiers, key = combination.split("+")
        for name in modifiers:
            self.event(name, True)
            time.sleep(0.05)
        pressed = time.time()
        self.event(key, True)
        time.sleep(0.03)
        self.event(key, False)
        for name in reversed(modifiers):
            time.sleep(0.02)
            self.event(name, False)
        return pressed


class Client:
    """The local desktop with Orca, seen from inside its session bus."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.log = Path.home() / "orca-debug.log"
        self.files = Path(os.environ["XDG_RUNTIME_DIR"]) / "silkthread"
        self.keys = Keyboard()
        self.children: list[subprocess.Popen[bytes]] = []
        self.failures: list[str] = []
        # What the state says of the picture.
        self.picture = HIDDEN if args.quality == "none" else ""

    def spawn(self, *command: str, log: str = "") -> subprocess.Popen[bytes]:
        with open(Path.home() / (log or f"{Path(command[0]).name}.log"), "ab") as out:
            process = subprocess.Popen(
                command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT
            )
        self.children.append(process)
        return process

    def output(self, *command: str) -> str:
        return subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=False
        ).stdout.strip()

    # What Orca did, from its debug log.

    def mark(self) -> int:
        return self.log.stat().st_size

    def spoken(self, mark: int) -> list[tuple[str, str]]:
        with open(self.log, encoding="utf-8", errors="replace") as log:
            log.seek(mark)
            found = re.findall(r"^(\S+) - SPEECH OUTPUT: '(.*?)'\{", log.read(), re.MULTILINE)
        return [(when, text.strip()) for when, text in found if text.strip()]

    def texts(self, mark: int) -> list[str]:
        return [text for _when, text in self.spoken(mark)]

    def asleep(self) -> bool:
        states = re.findall(
            r"SLEEP MODE: (Activating|De-activating) script",
            self.log.read_text(encoding="utf-8", errors="replace"),
        )
        return bool(states) and states[-1] == "Activating"

    def orca_works(self) -> list[str]:
        """What Orca says to a command of its own; nothing while it is asleep."""
        mark = self.mark()
        self.keys.press("Insert+t")
        time.sleep(1.5)
        return self.texts(mark)

    # Windows and session

    def state_text(self) -> str:
        return f"Remote session {TITLE}, speech connected, no braille{self.picture}."

    def active_title(self) -> str:
        return self.output("xdotool", "getactivewindow", "getwindowname")

    def state(self) -> dict[str, object]:
        try:
            return dict(json.loads((self.files / "session.json").read_text()))
        except (OSError, ValueError):
            return {}

    def remote_keys(self) -> list[str]:
        try:
            return (self.args.work / "remote-keys").read_text().split()
        except OSError:
            return []

    def fullscreen(self) -> bool:
        window = self.output("xdotool", "search", "--name", f"^{TITLE}$").split()[-1]
        return "FULLSCREEN" in self.output("xprop", "-id", window, "_NET_WM_STATE")

    def activate(self, title: str) -> None:
        subprocess.run(["wmctrl", "-a", title], timeout=10, check=True)
        wait_for(f"{title} active", lambda: self.active_title() == title)

    def check(self, what: str, good: object, seen: object = "") -> None:
        print(
            f"{'ok  ' if good else 'FAIL'} {what}" + (f": {seen}" if seen != "" else ""), flush=True
        )
        if not good:
            self.failures.append(what)

    def note(self, what: str, seen: object) -> None:
        print(f"note {what}: {seen}", flush=True)

    # Steps

    def start_desktop(self) -> None:
        self.spawn("marco", "--composite", "--replace")
        launcher = next(
            path for path in ("/usr/libexec/at-spi-bus-launcher",
                              "/usr/libexec/at-spi2/at-spi-bus-launcher") if Path(path).exists()
        )  # fmt: skip
        self.spawn(launcher, "--launch-immediately")
        time.sleep(1.5)
        settings = {
            "default/typing-echo/key-echo": "false",
            "work/typing-echo/key-echo": "false",
            "work/metadata/display-name": "'Work'",
            "work/metadata/internal-name": "'work'",
            "work/keybindings/entries": "{'session_status': [['d', '0', '9', '1']]}",
        }
        if self.args.quality:
            settings["default/extensions/silkthread/settings"] = (
                f"{{'picture_quality': <'{self.args.quality}'>}}"
            )
        for key, value in settings.items():
            subprocess.run(["dconf", "write", f"{SETTINGS}{key}", value], check=True)
        self.spawn(sys.executable, "-c", GLOBAL_KEY, GLOBAL, log="global.log")
        self.open_local_window()
        print(self.output(sys.executable, str(self.args.installer)))
        print(self.output("orca", "--version"))
        self.spawn("orca", f"--debug-file={self.log}", log="orca.out")
        wait_for(
            "Orca ready",
            lambda: self.log.exists() and "SILKTHREAD:" in self.log.read_text(errors="replace"),
            60,
        )
        time.sleep(2)

    def open_local_window(self) -> None:
        self.local = self.spawn(sys.executable, "-c", LOCAL_WINDOW, log="local.log")
        wait_for("local window", lambda: self.active_title() == "Local window")

    def connect(self, password: str) -> None:
        """Through the connection list, as the user does."""
        mark = self.mark()
        self.keys.press("Insert+Control_L+r")
        wait_for("connection list", lambda: self.active_title() == "Remote connections")
        time.sleep(2)
        self.note("connection list", self.texts(mark))
        mark = self.mark()
        self.keys.press("Return")
        wait_for("password question", lambda: self.active_title() == "Password")
        subprocess.run(["xdotool", "type", password], timeout=20, check=True)
        self.keys.press("Return")
        wait_for("session window", lambda: self.active_title() == TITLE, 30)
        if self.picture:
            self.check_hidden(
                "until the remote speech is connected", lambda: self.state().get("speech") is True
            )
        wait_for("remote speech", lambda: self.state().get("speech") is True, 40)
        time.sleep(2)
        texts = [text for text in self.texts(mark) if "session" in text]
        self.check(
            "entry names the session and its keys",
            texts
            == [
                (
                    f"Remote session {TITLE}{self.picture}. Alt+Shift+page down leaves it. "
                    "Alt+Shift+backspace ends it."
                )
            ],
            texts,
        )

    def silent_key(self, key: str) -> None:
        mark, before = self.mark(), len(self.remote_keys())
        self.keys.press(key)
        time.sleep(1)
        new = self.remote_keys()[before:]
        self.check(
            f"{key} goes to the session and Orca stays asleep",
            new == [key] and self.asleep() and not self.texts(mark),
            (new, self.texts(mark)),
        )

    def global_key_works(self) -> bool:
        log = Path.home() / "global.log"
        before = log.stat().st_size
        self.keys.press(GLOBAL)
        time.sleep(0.5)
        return log.stat().st_size > before

    def status(self, key: str = "Shift_L+Alt_L+s") -> None:
        mark, before = self.mark(), len(self.remote_keys())
        pressed = self.keys.press(key)
        time.sleep(1.5)
        spoken = self.spoken(mark)
        self.check(
            f"{key} says the state once",
            [text for _when, text in spoken] == [self.state_text()],
            spoken,
        )
        self.note("speech started after", f"{_since(pressed, spoken[0][0]) if spoken else '-'} ms")
        self.check(
            "only its modifiers reach the session",
            set(self.remote_keys()[before:]) <= {"Shift_L", "Alt_L", "Meta_L", "ISO_Next_Group"},
            self.remote_keys()[before:],
        )

    def toggle_fullscreen(self) -> None:
        for _ in range(2):
            before = self.fullscreen()
            self.keys.press("Shift_L+Alt_L+Return")
            time.sleep(1)
            self.check(
                "full screen key switches",
                self.fullscreen() != before,
                f"{before} -> {self.fullscreen()}",
            )

    def screen(self, name: str = "screen.png") -> bytes:
        path = self.args.work / name
        self.output(sys.executable, "-c", SCREENSHOT, str(path))
        return path.read_bytes()

    def received(self) -> int:
        """The bytes xfreerdp received, as the kernel counts them for its connection."""
        info = self.output("ss", "-tinH", "dport", "=", ":3389")
        return int(re.findall(r"bytes_received:(\d+)", info)[0])

    def compare(self) -> tuple[int, int]:
        """The difference between this screen and the server's, and the number of colours."""
        self.screen()
        difference, colours = self.output(
            sys.executable, "-c", COMPARE, str(self.args.work / "screen.png"),
            str(self.args.work / "remote.png")).split()  # fmt: skip
        return int(difference), int(colours)

    def check_hidden(self, when: str, done: Callable[[], bool]) -> None:
        """Captures the screen again and again: never anything but the cover and its text."""
        colours, texts = [], {str(self.state().get("picture"))}
        while not colours or not done():
            shot = self.args.work / "screen.png"
            self.screen()
            colours.append(
                int(self.output(sys.executable, "-c", COMPARE, str(shot), str(shot)).split()[1])
            )
            texts.add(str(self.state().get("picture")))
            if len(colours) > 60:
                break
        self.check(
            f"only the cover is seen {when}",
            max(colours) < 1000 and "visible" not in texts,
            f"{len(colours)} captures, at most {max(colours)} colours, state {sorted(texts)}",
        )

    def check_picture(self, when: str) -> None:
        """Whether the changing picture of the remote side arrives and is shown."""
        time.sleep(1)
        before, shown = self.received(), self.screen()
        time.sleep(5)
        came, changed = self.received() - before, self.screen() != shown
        difference, colours = self.compare()
        seen = (
            f"{came} bytes in 5 s, screen {'changes' if changed else 'stands still'}, "
            f"difference to the server's {difference}, {colours} colours"
        )
        if self.picture == HIDDEN:
            self.check(
                f"no picture {when}",
                came <= 6000 and not changed and difference > 30 and colours < 1000,
                seen,
            )
        else:
            self.check(
                f"the picture is there {when}",
                came > 6000 and changed and difference < 15 and colours > 1000,
                seen,
            )

    def toggle_picture(self) -> None:
        """In a session without a picture the full screen key switches the picture."""
        self.check_picture("at the start")
        full = self.fullscreen()
        self.picture = ", picture visible"
        self.status("Shift_L+Alt_L+Return")
        self.check_picture("after the full screen key")
        self.silent_key(GLOBAL)
        self.picture = HIDDEN
        self.status("Shift_L+Alt_L+Return")
        self.check_picture("after the second full screen key")
        self.silent_key(GLOBAL)
        self.check("the window stays as it is", self.fullscreen() == full)

    def leave(self) -> list[str]:
        mark = self.mark()
        self.keys.press("Shift_L+Alt_L+Next")
        time.sleep(2)
        return self.texts(mark)

    def delay(self, presses: int = 40) -> None:
        """From the key press to the request in the session file, which the host writes."""
        path = self.files / "session.json"
        times = []
        for _ in range(presses):
            wanted = int(str(self.state().get("status_requests", 0))) + 1
            self.keys.event("Shift_L", True)
            self.keys.event("Alt_L", True)
            time.sleep(0.05)
            started = time.perf_counter()
            self.keys.event("s", True)
            while f'"status_requests": {wanted}' not in path.read_text():
                if time.perf_counter() - started > 3:
                    raise AssertionError("no reaction to the key")
            times.append((time.perf_counter() - started) * 1000)
            for name in ("s", "Alt_L", "Shift_L"):
                self.keys.event(name, False)
            time.sleep(0.4)
        self.check(
            f"key press to session host, {presses} presses",
            statistics.median(times) < 50,
            f"median {statistics.median(times):.1f} ms, maximum {max(times):.1f} ms",
        )

    def change_profile(self) -> None:
        """A profile with another key for the state; Orca drops its runtime settings with it."""
        self.output(
            "gdbus", "call", "--session", "--dest", "org.gnome.Orca1.Service",
            "--object-path", "/org/gnome/Orca1/Service/ProfileManager",
            "--method", "org.freedesktop.DBus.Properties.Set",
            "org.gnome.Orca1.ProfileManager", "ActiveProfile", "<'work'>",
        )  # fmt: skip
        time.sleep(1.5)
        self.note("bindings file", (self.files / "session-keys").read_text().splitlines())

    def end(self, what: str, action: Callable[[], object], expected: str) -> None:
        mark = self.mark()
        action()
        wait_for("session window closed", lambda: self.active_title() != TITLE, 15)
        wait_for("end said", lambda: any("Remote session" in t for t in self.texts(mark)), 15)
        time.sleep(1)
        texts = self.texts(mark)
        self.check(
            f"{what}: the end is said once",
            [t for t in texts if t.startswith("Remote session")] == [expected],
            texts,
        )

    def problems(self, password: str) -> None:
        """What the user hears without a usable add-in, and the keys while Orca is awake."""
        addin = ADDIN.read_bytes()
        ADDIN.unlink()
        mark = self.mark()
        self.keys.press("Insert+Control_L+r")
        wait_for("connection list", lambda: self.active_title() == "Remote connections")
        time.sleep(2)
        self.check(
            "the list names the missing add-in and stays usable",
            any("silkthread-freerdp" in text for text in self.texts(mark))
            and self.texts(mark)[-1] == SERVER_USER,
            self.texts(mark),
        )
        self.keys.press("Escape")
        time.sleep(1)

        ADDIN.write_text("no library")
        mark = self.mark()
        self.keys.press("Insert+Control_L+r")
        time.sleep(1.5)
        self.keys.press("Return")
        wait_for("password question", lambda: self.active_title() == "Password")
        subprocess.run(["xdotool", "type", password], timeout=20, check=True)
        self.keys.press("Return")
        wait_for(
            "the reason said",
            lambda: any(text.startswith("FreeRDP cannot load") for text in self.texts(mark)),
            30,
        )
        self.note("unusable add-in", self.texts(mark)[-3:])

        ADDIN.write_bytes(addin)
        time.sleep(1)
        self.connect(password)
        mark = self.mark()
        self.keys.press("Shift_L+Control_L+Alt_L+q")
        time.sleep(2)
        self.note("sleep mode ended by key", self.texts(mark))
        self.status()
        self.toggle_fullscreen()

    def scenarios(self, password: str) -> None:
        self.connect(password)
        self.silent_key("a")
        self.silent_key(GLOBAL)
        self.status()
        if self.picture:
            self.toggle_picture()
        else:
            self.toggle_fullscreen()
        self.delay()
        self.note("leave with another window", self.leave())
        self.check("Orca works in the local window", self.orca_works())
        self.check("the global key works outside", self.global_key_works())
        mark = self.mark()
        self.keys.press("Shift_L+Alt_L+s")
        time.sleep(1.5)
        self.check(
            "the state key works outside as well",
            self.texts(mark) == [self.state_text()],
            self.texts(mark),
        )
        mark = self.mark()
        self.activate(TITLE)
        time.sleep(1.5)
        self.check(
            "the entry is said on return",
            self.texts(mark)[-1:] and "leaves it" in self.texts(mark)[-1],
            self.texts(mark),
        )
        self.silent_key("c")
        self.silent_key(GLOBAL)
        if self.picture:
            self.check_picture("after leaving and returning")

        self.leave()
        self.change_profile()
        self.activate(TITLE)
        time.sleep(1)
        self.silent_key("d")
        self.status("Shift_L+Alt_L+d")
        if not self.args.orca:  # which has the same key
            before = len(self.remote_keys())
            self.keys.press("Shift_L+Alt_L+s")
            time.sleep(1)
            self.check(
                "the former key goes to the session",
                "S" in self.remote_keys()[before:],
                self.remote_keys()[before:],
            )

        self.end(
            "end key",
            lambda: self.keys.press("Shift_L+Alt_L+BackSpace"),
            f"Remote session {TITLE} closed.",
        )
        self.check("Orca works after the end", self.orca_works())

        # Nothing else on the desktop takes the focus.
        self.connect(password)
        self.local.kill()
        time.sleep(1)
        self.note("leave without another window", self.leave())
        self.note("asleep then", self.asleep())
        self.note("Orca command then", self.orca_works())
        self.activate(TITLE)
        time.sleep(1)
        self.end(
            "end key without another window",
            lambda: self.keys.press("Shift_L+Alt_L+BackSpace"),
            f"Remote session {TITLE} closed.",
        )
        self.note("asleep then", self.asleep())
        self.note("Orca command then", self.orca_works())
        self.open_local_window()
        self.check("Orca works in the next window", self.orca_works())

    def run(self) -> int:
        password = sys.stdin.readline().strip()
        try:
            self.start_desktop()
            if self.args.problems:
                self.problems(password)
            else:
                self.scenarios(password)
            if self.args.orca:
                self.check_remote_orca()
            else:
                server = (self.args.work / "server.log").read_text().split()
                # The end of the first session may cut one sentence off.
                self.check(
                    "the remote speech is spoken here",
                    "spoken" in server and server.count("unfinished") <= 1,
                    f"{server.count('spoken')} sentences",
                )
        finally:
            for process in reversed(self.children):
                process.terminate()
            state = Path.home() / ".local/state/silkthread"
            for log in (
                *Path.home().glob("*.log"),
                *Path.home().glob("*.out"),
                *Path.home().glob("speech/*.log"),
                *state.glob("*"),
            ):
                shutil.copyfile(log, self.args.work / log.name)
        print("FAILED: " + "; ".join(self.failures) if self.failures else "PASS")
        return 1 if self.failures else 0

    def check_remote_orca(self) -> None:
        """The Orca in the session speaks through the extension, up to the synthesizer here."""
        spoken = (Path.home() / "speech/speech-dispatcher.log").read_text(errors="replace")
        self.check(
            "the synthesizer here speaks for the Orca in the session",
            REMOTE_SPOKEN in re.sub("<[^>]*>", "", spoken),
        )


def _since(pressed: float, stamp: str) -> int:
    """Milliseconds from a time to a time of day of Orca's log."""
    hours, minutes, seconds = stamp.split(":")
    local = time.localtime(pressed)
    of_day = local.tm_hour * 3600 + local.tm_min * 60 + local.tm_sec + pressed % 1
    return round((int(hours) * 3600 + int(minutes) * 60 + float(seconds) - of_day) * 1000)


def as_root(args: argparse.Namespace) -> int:
    if os.geteuid() != 0 or not Path("/run/.containerenv").exists():
        raise SystemExit("run as root inside a disposable container only")
    ADDIN.parent.chmod(0o777)  # for --problems, which takes the add-in away
    ADDIN.chmod(0o666)
    password = secrets.token_hex(12)
    for user in (SERVER_USER, CLIENT_USER):
        subprocess.run(["useradd", "-m", user], check=True)
    subprocess.run(["chpasswd"], input=f"{SERVER_USER}:{password}\n", text=True, check=True)
    args.work.mkdir(parents=True, exist_ok=True)
    args.work.chmod(0o777)

    server = Path(f"/home/{SERVER_USER}")
    installer = args.installer.resolve()
    unpacked = args.work / "unpacked"
    subprocess.run([sys.executable, str(installer), "--extract", str(unpacked)], check=True)
    backend = unpacked / "silkthread"
    subprocess.run(["chmod", "-R", "a+rX", str(unpacked)], check=True)
    (server / "server.py").write_text(SERVER)
    (server / "keys.py").write_text(KEYS)
    picture = "moving" if args.quality == "none" else "still"
    # What logind does on a real computer.
    runtimes = {}
    for user in (SERVER_USER, CLIENT_USER):
        runtimes[user] = Path(f"/run/user/{pwd.getpwnam(user).pw_uid}")
        runtimes[user].mkdir(parents=True, mode=0o700)
        shutil.chown(runtimes[user], user, user)
    runtime = runtimes[CLIENT_USER]
    keys = (
        f"python3 ~/keys.py {args.work}/remote-keys {picture} {args.work}/remote.png "
        f">{args.work}/keys.log 2>&1 &\n"
    )
    if args.orca:
        session = (
            f"python3 {installer}\n"
            + keys
            + f"exec orca --debug-file={args.work}/remote-orca.log >{args.work}/server.err 2>&1\n"
        )
    else:
        session = (
            "export NO_AT_BRIDGE=1\n"
            + keys
            + f"exec python3 ~/server.py {backend} {args.work}/server.log "
            f">{args.work}/server.err 2>&1\n"
        )
    (server / "session.sh").write_text(session)
    (server / "startwm.sh").write_text(
        f"#!/bin/sh\nexport XDG_RUNTIME_DIR={runtimes[SERVER_USER]}\n"
        "exec dbus-run-session -- sh ~/session.sh\n"
    )
    (server / "startwm.sh").chmod(0o755)

    home = Path(f"/home/{CLIENT_USER}")
    for account in (home, server):
        speech = account / ".config/speech-dispatcher"
        speech.mkdir(parents=True)
        (account / "speech").mkdir()
        (speech / "speechd.conf").write_text(
            'AddModule "espeak-ng" "sd_espeak-ng" "espeak-ng.conf"\nDefaultModule "espeak-ng"\n'
            'AudioOutputMethod "alsa"\nAudioALSADevice "null"\nLogLevel 5\n'
            f'LogDir "{account}/speech"\n'
        )
    subprocess.run(["chown", "-R", f"{SERVER_USER}:", str(server)], check=True)

    processes: list[subprocess.Popen[bytes]] = []

    def start(name: str, *command: str) -> None:
        with open(args.work / f"{name}.log", "wb") as log:
            processes.append(subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT))

    # The session type of xrdp's own configuration, not the first one of a distribution.
    config = Path("/etc/xrdp/xrdp.ini")
    settings = config.read_text()
    first = min(settings.index("[Xorg]"), settings.index("[Xvnc]"))
    wanted = settings[settings.index(f"[{args.backend}]") :].split("\n[", 1)[0]
    config.write_text(settings[:first] + wanted + "\n")
    # Without a certificate xrdp refuses TLS, which the connection list requires.
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=test",
         "-keyout", "/etc/xrdp/key.pem", "-out", "/etc/xrdp/cert.pem"],
        capture_output=True, check=True,
    )  # fmt: skip
    try:
        Path("/run/xrdp").mkdir(exist_ok=True)
        start("sesman", "/usr/sbin/xrdp-sesman", "--nodaemon")
        start("xrdp", "/usr/sbin/xrdp", "--nodaemon")
        start("xvfb", "Xvfb", ":5", "-screen", "0", "1920x1080x24", "-nolisten", "tcp")
        time.sleep(3)
        sys.path.insert(0, str(backend))
        from _backend.silkthread.connections import fetch_fingerprint

        connections = home / ".config/silkthread/connections.json"
        connections.parent.mkdir(mode=0o700)
        connections.write_text(json.dumps({"connections": [{
            "name": TITLE, "host": "127.0.0.1", "port": 3389, "user": SERVER_USER, "domain": "",
            "fingerprint": fetch_fingerprint("127.0.0.1", 3389), "windowed": False,
        }]}))  # fmt: skip
        connections.chmod(0o600)
        subprocess.run(["chown", "-R", f"{CLIENT_USER}:", str(home)], check=True)
        environment = {
            "HOME": str(home), "XDG_RUNTIME_DIR": str(runtime), "DISPLAY": ":5",
            "GDK_BACKEND": "x11", "LANG": "C.UTF-8", "PATH": os.environ["PATH"],
            "GSETTINGS_BACKEND": "dconf",
            # On GNOME xfreerdp ignores the mark that stops the picture, see session_host.
            "DESKTOP_SESSION": "gnome",
        }  # fmt: skip
        inner = [sys.executable, __file__, "--inside", *sys.argv[1:]]
        return subprocess.run(
            ["runuser", "-u", CLIENT_USER, "--", "env", "-i",
             *(f"{name}={value}" for name, value in environment.items()),
             "dbus-run-session", "--", *inner],
            cwd=home, input=password + "\n", text=True, timeout=args.limit, check=False,
        ).returncode  # fmt: skip
    finally:
        for process in reversed(processes):
            process.terminate()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installer", type=Path, help="built SilkThread-Orca-<version>.run")
    parser.add_argument("--work", type=Path, default=Path("/var/tmp/client-role"))
    parser.add_argument("--orca", action="store_true", help="a real Orca in the session, too")
    parser.add_argument("--quality", default="", help="picture quality of the extension")
    parser.add_argument("--backend", choices=("Xorg", "Xvnc"), default="Xorg", help="of xrdp")
    parser.add_argument("--problems", action="store_true", help="only the add-in problems")
    parser.add_argument("--limit", type=int, default=400, help="seconds for the whole run")
    parser.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    return Client(args).run() if args.inside else as_root(args)


if __name__ == "__main__":
    sys.exit(main())
