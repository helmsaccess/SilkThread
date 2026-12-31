# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session host: one remote session in a window that Orca can identify.

xfreerdp draws into a GTK window of this process (``/parent-window``), so the
accessibility tree has an application (``silkthread-session``) and a frame
named after the connection.  The window is full screen and undecorated by
default.  The Orca extension registers the application for Orca's sleep mode,
so Orca stays out of the way while the session has the focus.  This process
also serves the channel sockets for remote speech and braille.

The session commands reach this process through the control socket: from
xfreerdp's action script (see ``session_keys``) while the session has the
focus, from the Orca extension elsewhere.  The state of the session is said by
Orca, so a request for it is passed on in the session file.
Without the script, the way out is xfreerdp's own: press and release the right
Ctrl key to release the keyboard grab, then switch windows or close the
session window with the window manager.

A session ends when xfreerdp ends, when the user ends it (the end command or its
key, closing the window, a signal), or when this process ends it because the
remote side gives no speech (see ``session_guard``).  Every end goes the same way, also that of a
session which could not be set up: the window closes, the keyboard focus goes
back to the desktop, xfreerdp is ended, and the end record names the reason for
the Orca extension, which announces it.  ``session_log`` keeps a short record
of each session and of these steps.

Usage: silkthread-session [options] -- XFREERDP-CONNECTION-ARGUMENTS
The password, if xfreerdp asks for one (``/from-stdin``), is read from this
process's standard input and passed on unchanged.
"""

from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
from collections.abc import Callable
from pathlib import Path

from ..capabilities import FREERDP_CLIENTS, System, freerdp_client
from ..silkthread_core import product
from ..silkthread_core.wire import VersionMismatch
from . import (
    SIDE,
    session_errors,
    session_guard,
    session_keys,
    session_log,
    session_state,
)
from .client import (
    Listener,
    add_speech_options,
    runtime_dir,
    speech_options,
    start_listeners,
)
from .speech_rules import locale_language

SCRIPT_CHECK_SECONDS = 20
# xfreerdp still tells the session the local lock state after its window lost the focus.
CAPS_LOCK_BACK_MS = 100
RELEASE_CHECK_MS = 20
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)
CHILD_END_SECONDS = 5.0
FORBIDDEN_ARGUMENTS = frozenset(
    (
        "/parent-window",
        "/action-script",
        "/f",
        "/size",
        "/dynamic-resolution",
        "+dynamic-resolution",
    )
)


def parse_args(argv: list[str]) -> tuple[argparse.Namespace, list[str]]:
    if "--" not in argv:
        raise SystemExit("usage: silkthread-session [options] -- XFREERDP-ARGUMENTS")
    split = argv.index("--")
    parser = argparse.ArgumentParser(prog="silkthread-session", description=__doc__)
    parser.add_argument("--title", required=True, help="window title naming the connection")
    parser.add_argument("--windowed", action="store_true", help="start in a window")
    parser.add_argument("--no-picture", metavar="TEXT", help="hide the picture behind this text")
    parser.add_argument("--no-braille", action="store_true")
    parser.add_argument("--language")
    add_speech_options(parser)
    args = parser.parse_args(argv[:split])
    connection = argv[split + 1 :]
    for argument in connection:
        name = argument.split(":", 1)[0].lower()
        if name in FORBIDDEN_ARGUMENTS or "/" + name.lstrip("+-/") in FORBIDDEN_ARGUMENTS:
            parser.error(f"{argument.split(':', 1)[0]} is set by the session host")
    return args, connection


class ControlSocket:
    """Datagrams from the action script and the Orca extension: one command name each."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.unlink(missing_ok=True)
        self.socket = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        old = os.umask(0o177)
        try:
            self.socket.bind(str(path))
        finally:
            os.umask(old)
        self.socket.setblocking(False)

    def receive(self) -> list[str]:
        commands: list[str] = []
        while True:
            try:
                data = self.socket.recv(64)
            except BlockingIOError:
                return commands
            command = data.decode("ascii", "replace").strip()
            if command in session_keys.COMMANDS:
                commands.append(command)

    def close(self) -> None:
        self.socket.close()
        self.path.unlink(missing_ok=True)


def send_command(command: str) -> bool:
    """Sends a command to a running session host; False if there is none."""

    if command not in session_keys.COMMANDS:
        raise ValueError(command)
    path = runtime_dir() / session_keys.CONTROL_SOCKET
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
        try:
            sender.sendto(command.encode("ascii"), str(path))
        except OSError:
            return False
    return True


def refuse(info_path: Path, title: str, key: str) -> int:
    """Leaves the reason for the Orca extension, which announces it, and gives up."""
    print(f"silkthread-session: {key}", file=sys.stderr)
    state = session_state.SessionState(title=title, pid=os.getpid())
    session_state.write(info_path, state.end(key, closed=False))
    return 1


def signal_source() -> Callable[..., int]:
    """GLib's function that adds a Unix signal as a source of the main loop."""
    import gi  # type: ignore[import-untyped]

    add: Callable[..., int]
    try:
        gi.require_version("GLibUnix", "2.0")
        from gi.repository import GLibUnix

        add = GLibUnix.signal_add
    except (ValueError, ImportError, AttributeError):
        # GLib before its Unix functions moved to a namespace of their own, or
        # with a namespace that does not have this function yet.
        from gi.repository import GLib  # type: ignore[import-untyped]

        add = GLib.unix_signal_add
    return add


def stop_on_signals(add: Callable[..., int], stop: Callable[[], object]) -> None:
    """Has the main loop call ``stop`` for a signal that asks this process to end.

    ``add`` is the function of ``signal_source``.  Without this the default action
    ends the process at once and xfreerdp, with the open connection, stays behind.
    """

    def stopped() -> bool:
        stop()
        return False

    for number in STOP_SIGNALS:
        add(0, number, stopped)


def with_parent_death_signal(command: list[str]) -> list[str]:
    """The command started so that it gets SIGTERM when this process is gone.

    A session host that is killed cannot end xfreerdp, which would keep the
    connection and its keyboard grab without a window.  ``setpriv`` of
    util-linux sets the kernel's parent death signal and then runs the command
    in the same process; without it the command runs unchanged.
    """
    setpriv = shutil.which("setpriv")
    if setpriv is None:
        return command
    return [setpriv, "--pdeathsig", "TERM", "--", *command]


def end_child(proc: subprocess.Popen[str], seconds: float = CHILD_END_SECONDS) -> None:
    """Ends xfreerdp: asks it to, and kills it if it has not ended in time."""
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(seconds)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def run(argv: list[str]) -> int:
    args, connection = parse_args(argv)
    directory = runtime_dir()
    control_path = directory / session_keys.CONTROL_SOCKET
    info_path = directory / session_keys.SESSION_INFO
    problem = session_errors.missing_requirement(control_path)
    if problem is not None:
        if problem == "already_running":
            # The running session owns the info file.
            print(f"silkthread-session: {problem}", file=sys.stderr)
            return 1
        return refuse(info_path, args.title, problem)
    false_path = shutil.which("false")
    if false_path is None:
        raise SystemExit("false not found")

    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkX11", "3.0")
    from gi.repository import Gdk, GdkX11, GLib, Gtk

    from .x11 import Display

    GLib.set_prgname(session_state.APP_ID)
    GLib.set_application_name(args.title)
    pid = os.getpid()
    bindings_file = directory / session_keys.BINDINGS_FILE
    status_file = directory / f"session-{pid}.status"
    script_path = directory / f"session-{pid}.action"
    log_path = directory / f"session-{pid}.log"
    status_file.unlink(missing_ok=True)
    listed = session_keys.listing(session_keys.read_bindings(str(bindings_file)))
    fd = os.open(script_path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o700)
    with os.fdopen(fd, "w") as handle:
        handle.write(
            session_keys.script(
                listed,
                str(bindings_file),
                str(status_file),
                false_path,
                sys.executable,
                str(control_path),
            )
        )
    control = ControlSocket(control_path)
    log = session_log.SessionLog()
    log.event("start", version=product.VERSION, windowed=args.windowed, braille=not args.no_braille)
    # What the session has acquired so far; the teardown releases what is there.
    displays: list[Display] = []
    listeners: list[Listener] = []
    windows: list[tuple[Gtk.Window, int]] = []
    processes: list[subprocess.Popen[str]] = []
    pumps: list[threading.Thread] = []
    saved_caps: list[bool] = []
    remote_caps: list[bool] = []
    switching: list[bool] = []
    child: list[int] = []
    running: list[bool] = []
    last_info: list[session_state.SessionState] = []
    logged: set[tuple[object, ...]] = set()
    status_requests: list[bool] = []
    # Empty in a session that always shows its picture.
    picture: list[str] = [session_state.HIDDEN] if args.no_picture else []
    asked_for: list[str] = []
    closed_by_user = threading.Event()
    error = session_errors.ErrorRecord()
    guard = session_guard.SpeechGuard(time.monotonic())

    def log_once(event: str, /, **values: object) -> None:
        entry = (event, *values.items())
        if entry not in logged:
            logged.add(entry)
            log.event(event, **values)

    def restore_caps_lock() -> None:
        if saved_caps and displays[0].caps_lock() != saved_caps[0]:
            displays[0].set_caps_lock(saved_caps[0])
        saved_caps.clear()

    def note_caps_lock(on: bool) -> None:
        remote_caps[:] = [on]

    def follow_caps_lock() -> None:
        """Gives this computer the lock state of the session while its window is active.

        Orca sleeps there, so every press of Caps Lock switches the local lock, also
        when it is the Orca key of the session and switches nothing there.  xfreerdp
        gives the session the local state whenever its window gets or loses the focus
        and when the size of the session changes.
        """
        if remote_caps and displays[0].caps_lock() != remote_caps[0]:
            displays[0].set_caps_lock(remote_caps[0])

    def current_info() -> session_state.SessionState:
        return session_state.SessionState(
            title=args.title,
            pid=pid,
            speech=bool(listeners) and listeners[0].connected,
            braille=len(listeners) > 1 and listeners[1].connected,
            reconnecting=guard.reconnecting,
            picture=picture[0] if picture else None,
            notices=tuple(error.notices),
            peer=error.peer,
            status_requests=len(status_requests),
        )

    def update_info() -> None:
        info = current_info()
        if last_info != [info]:
            session_state.write(info_path, info)
            last_info[:] = [info]

    def session() -> None:
        """Sets the session up and runs it until it is over."""
        x = Display()
        displays.append(x)

        def refused(mismatch: VersionMismatch) -> None:
            guard.refused(mismatch.peer_is_newer, mismatch.peer, time.monotonic())

        listeners.extend(
            start_listeners(
                args.language or locale_language(),
                speech_options(args),
                follow_screen_reader=not args.own_speech_settings,
                braille=not args.no_braille,
                braille_window=lambda: child[0] if child else None,
                on_refused=refused,
                on_caps_lock=note_caps_lock,
            )
        )

        window = Gtk.Window(title=args.title)
        window.set_default_size(1024, 768)
        area = Gtk.DrawingArea()
        area.set_can_focus(True)
        window.add(area)
        gdk_display = Gdk.Display.get_default()
        monitor = gdk_display.get_primary_monitor() or gdk_display.get_monitor(0)
        geometry = monitor.get_geometry()
        scale = monitor.get_scale_factor()
        if not args.windowed:
            window.fullscreen()
        area.show()
        window.realize()
        area.realize()
        gdk_window = area.get_window()
        assert isinstance(gdk_window, GdkX11.X11Window)
        gdk_window.ensure_native()
        parent = gdk_window.get_xid()
        windows.append((window, gdk_window.get_toplevel().get_xid()))
        # Hides the picture.  It lies over the window xfreerdp draws in and changes nothing
        # about that: the keyboard focus, the grab and the pointer stay with xfreerdp.  GTK
        # is not told that it lies inside the session window, as it would cut the covered
        # part out of the window of the picture.
        cover = Gtk.Window(type=Gtk.WindowType.POPUP)
        if args.no_picture:
            label = Gtk.Label(label=args.no_picture)
            label.show()
            cover.add(label)
            # Realizes the cover, too.  Not left to show(): GTK then resets which part of the
            # cover takes the pointer, and xfreerdp grabs the keyboard only under the pointer.
            label.realize()
            cover_window = cover.get_window()
            assert isinstance(cover_window, GdkX11.X11Window)
            # The X server paints it as soon as the cover is shown, before GTK draws.
            cover_window.set_background_rgba(Gdk.RGBA(0, 0, 0, 1))
            gdk_display.sync()  # the window has to exist for the other connection
            x.move_into(cover_window.get_xid(), windows[0][1])
            x.let_pointer_through(cover_window.get_xid())

            def fit_cover(_window: object, size: Gdk.EventConfigure) -> bool:
                # Comes before GTK resizes the window of the picture.
                x.resize(cover_window.get_xid(), size.width * scale, size.height * scale)
                return False

            def raise_cover(*_args: object) -> bool:
                # GTK puts the window of the picture on top when it shows the session window.
                x.put_on_top(cover_window.get_xid())
                return False

            window.connect("map-event", raise_cover)
            window.connect("configure-event", fit_cover)
            window.connect("unrealize", lambda *_args: cover.destroy())
            x.resize(cover_window.get_xid(), geometry.width * scale, geometry.height * scale)
            cover.show()
        update_info()  # for what Orca says when the window appears
        # Last: Orca misses a window that is active before the program runs its main loop.
        window.show()

        command = [
            freerdp_client(System()) or FREERDP_CLIENTS[-1],
            f"/parent-window:{parent}",
            f"/size:{geometry.width * scale}x{geometry.height * scale}",
            "/dynamic-resolution",
            f"/action-script:{script_path}",
            "/dvc:silkthread",
            *connection,
        ]

        def close_session(*_args: object) -> bool:
            """The user ends the session; nothing here waits for xfreerdp or the remote side."""
            closed_by_user.set()
            if Gtk.main_level():
                Gtk.main_quit()
            return True

        # Before xfreerdp starts, so that no signal can end this process without it.
        stop_on_signals(signal_source(), close_session)
        proc = subprocess.Popen(
            with_parent_death_signal(command),
            # Told that it runs on GNOME, xfreerdp ignores that its window is minimized,
            # see ask_for_picture.
            env={name: value for name, value in os.environ.items() if name != "DESKTOP_SESSION"},
            stdin=sys.stdin,
            stderr=subprocess.PIPE,
            text=True,
        )
        processes.append(proc)
        log.event("xfreerdp-started")

        def warn_script(reason: str) -> None:
            if "keys_not_kept" not in error.notices:
                print(f"silkthread-session: action script unavailable: {reason}", file=sys.stderr)
                error.notice("keys_not_kept")

        def connection_lost() -> bool:
            if not guard.reconnecting:
                log.event("connection-lost")
            guard.connection_lost(time.monotonic())
            return False

        def connected_again() -> bool:
            log.event("connected-again")
            # Until the speech channel of the new connection is there.
            listeners[0].established.clear()
            guard.desktop_appeared(time.monotonic())
            return False

        def pump_log() -> None:
            assert proc.stderr is not None
            fd = os.open(log_path, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as xfreerdp_log:
                for line in proc.stderr:
                    xfreerdp_log.write(line)
                    xfreerdp_log.flush()
                    error.note(line)
                    if session_errors.RECONNECTING.search(line):
                        GLib.idle_add(connection_lost)
                    elif session_errors.CONNECTED_AGAIN.search(line):
                        GLib.idle_add(connected_again)
                    if session_keys.SCRIPT_FAILURE.search(line):
                        warn_script(line.strip()[-160:])

        pump = threading.Thread(target=pump_log, daemon=True)
        pump.start()
        pumps.append(pump)

        def focus_child() -> bool:
            if child and window.is_active():
                x.focus(child[0])
            return False

        def fit_child(*_args: object) -> None:
            if child:
                allocation = area.get_allocation()
                x.resize(child[0], allocation.width * scale, allocation.height * scale)

        def on_left() -> bool:
            if not window.is_active():
                restore_caps_lock()
            return False

        def on_active(*_args: object) -> None:
            if window.is_active():
                # The local lock state from before entering comes back on leaving.
                if not saved_caps:
                    saved_caps.append(x.caps_lock())
                follow_caps_lock()
                GLib.timeout_add(50, focus_child)
            else:
                GLib.timeout_add(CAPS_LOCK_BACK_MS, on_left)

        def ask_for_picture() -> None:
            """Asks a remote Linux computer to send its picture only while it is visible.

            xfreerdp asks for no picture while its window is marked as minimized.
            The window manager does not manage that window, so nothing else marks
            it, and the session window around it stays the active one.
            """
            if asked_for != picture:
                asked_for[:] = picture
                x.mark_minimized(child[0], picture == [session_state.HIDDEN])

        def toggle_fullscreen() -> None:
            if picture:
                # Without a picture, full screen or a window makes no difference.
                cover.set_visible(not cover.get_visible())
                gdk_display.sync()  # Orca says it only when it is so
                picture[:] = [
                    session_state.HIDDEN if cover.get_visible() else session_state.VISIBLE
                ]
                request_status()
                return
            if not switching:
                switching.append(True)
                GLib.timeout_add(RELEASE_CHECK_MS, switch_when_released)

        def switch_when_released() -> bool:
            """Switches full screen once the keys of the command are released.

            The session gets another size.  xfreerdp then reads which modifiers are
            down and takes Shift and Alt for both keys of the kind, so the release of
            one leaves the other down for its action script: the next letters would
            be session commands.
            """
            if x.modifiers_held():
                return True
            switching.clear()
            toplevel = gdk_window.get_toplevel()
            if toplevel.get_state() & Gdk.WindowState.FULLSCREEN:
                window.unfullscreen()
            else:
                window.fullscreen()
            return False

        def request_status() -> None:
            status_requests.append(True)
            update_info()

        actions: dict[str, Callable[[], object]] = {
            "leave": window.iconify,
            "fullscreen": toggle_fullscreen,
            "status": request_status,
            "end": close_session,
        }

        def on_command(*_args: object) -> bool:
            for name in control.receive():
                log_once("command", name=name)
                actions[name]()
            return True

        def poll() -> bool:
            try:
                return check()
            except Exception as problem:  # noqa: BLE001 - a session nothing watches cannot end
                traceback.print_exc()
                log.event("failed", error=type(problem).__name__, running=True)
                Gtk.main_quit()
                return False

        def check() -> bool:
            if not child:
                children = x.children(parent)
                if children:
                    child.append(children[0])
                    guard.desktop_appeared(time.monotonic())
                    log_once("desktop")
                    fit_child()
                    focus_child()
            if window.is_active():
                follow_caps_lock()
            established = listeners[0].established.is_set()
            if established:
                log_once("peer", software=listeners[0].peer)
                if child and picture and product.isSide(listeners[0].peer, SIDE):
                    # Not before: xrdp forgets a request that comes before the user's
                    # desktop runs.  Not to Windows: it stops the user interface of the
                    # session, and with it speech and keys.
                    ask_for_picture()
            reconnecting = guard.reconnecting
            decision = guard.check(time.monotonic(), established)
            if reconnecting and not guard.reconnecting:
                error.forget()
                if asked_for:
                    # The server knows nothing of the request any more, but xfreerdp passes on
                    # changes only, and it has to see this one before the next.
                    x.mark_minimized(child[0], False)
                    GLib.timeout_add_seconds(1, asked_for.clear)
            if decision is not None and decision.notice is not None:
                error.notice(decision.notice)
            for notice in error.notices:
                log_once("notice", key=notice)
            update_info()
            if proc.poll() is not None or closed_by_user.is_set():
                if Gtk.main_level():
                    Gtk.main_quit()
                return False
            if decision is not None and decision.end is not None:
                print(f"silkthread-session: ending the session: {decision.end}", file=sys.stderr)
                error.decide(decision.end, decision.peer)
                Gtk.main_quit()
                return False
            return True

        def check_script() -> bool:
            if proc.poll() is None and not status_file.exists():
                warn_script("xfreerdp never asked the action script for its keys")
            return False

        window.connect("notify::is-active", on_active)
        area.connect("size-allocate", fit_child)

        def on_destroy(*_args: object) -> None:
            # Not expected while the session runs; without its window the session is over.
            if Gtk.main_level():
                close_session()

        # Closing the window ends the session at once, whatever xfreerdp does.
        window.connect("delete-event", close_session)
        window.connect("destroy", on_destroy)
        GLib.io_add_watch(control.socket.fileno(), GLib.PRIORITY_DEFAULT, GLib.IO_IN, on_command)
        GLib.timeout_add(100, poll)
        GLib.timeout_add_seconds(SCRIPT_CHECK_SECONDS, check_script)
        running.append(True)
        Gtk.main()

    def step(name: str, action: Callable[[], object]) -> None:
        """One step of the teardown; a step that fails does not keep the others from running."""
        try:
            result = action()
        except Exception as problem:  # noqa: BLE001 - whatever fails, the next steps release the rest
            print(f"silkthread-session: teardown, {name}: {problem!r}", file=sys.stderr)
            log.event("teardown", step=name, failed=type(problem).__name__)
        else:
            log.event("teardown", step=name, result=result if isinstance(result, str) else "done")

    def close_window() -> None:
        windows[0][0].destroy()
        while Gtk.events_pending():
            Gtk.main_iteration()
        Gdk.Display.get_default().sync()

    def close_channels() -> None:
        for listener in listeners:
            listener.close()

    def remove_files() -> None:
        for path in (script_path, status_file, log_path):
            path.unlink(missing_ok=True)

    def teardown() -> None:
        """Releases what the session acquired; every way a session ends comes through here.

        The window goes first and nothing waits while it exists: Orca asks this
        process about its window, and stays blocked while the main loop does not
        run.  Without the window the application leaves the desktop at once, and
        Orca stops treating it as the active application.  The keyboard focus
        goes back to the desktop right after, before xfreerdp is waited for, and
        is looked at once more when xfreerdp, which held the keyboard, is gone.
        """
        if windows:
            step("window", close_window)
        if displays:
            # After the last pass of the main loop: a poll in it gives this computer the
            # lock state of the session, for GTK calls the closed window still active.
            step("caps-lock", restore_caps_lock)
        if windows:
            step("focus", lambda: displays[0].hand_over_focus(windows[0][1]))
        if processes:
            # While xfreerdp reconnects there is no connection to end, and it takes seconds to
            # notice the signal.  Orca, which may still ask this process, would wait as long.
            seconds = 0.0 if guard.reconnecting else CHILD_END_SECONDS
            step("xfreerdp", lambda: end_child(processes[0], seconds))
            step("focus-after-xfreerdp", lambda: displays[0].hand_over_focus(windows[0][1]))
        # The log thread may still hold the last lines, which carry the reason.
        for pump in pumps:
            pump.join(1)
        code = processes[0].returncode if processes else None
        if closed_by_user.is_set() and guard.reconnecting:
            error.forget()  # the user ended it, not the interruption
        if processes and not closed_by_user.is_set():
            error.finish(connected=bool(child), failed=code != 0)
        log.event("end", reason=error.key, closed=closed_by_user.is_set(), xfreerdp=code)
        step("channels", close_channels)
        step("control-socket", control.close)
        step("files", remove_files)
        if displays:
            step("display", displays[0].close)
        # The end record stays for the Orca extension, which announces the end.
        step(
            "end-record",
            lambda: session_state.write(
                info_path, current_info().end(error.key, closed=closed_by_user.is_set())
            ),
        )

    try:
        session()
    except Exception as problem:  # noqa: BLE001 - whatever fails, the teardown has to run and name it
        traceback.print_exc()
        log.event("failed", error=type(problem).__name__, running=bool(running))
        if not running:
            error.set("start_failed")
    finally:
        teardown()
    if error.key == "start_failed":
        return 1
    return (processes[0].returncode or 0) if processes else 1


def main() -> int:
    return run(sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
