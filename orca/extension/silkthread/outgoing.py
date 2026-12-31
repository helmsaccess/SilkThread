# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Outgoing sessions: Orca as the client of a remote desktop session.

The session host (``_backend.silkthread.session_host``, a process of its own) shows the
remote desktop in its own window. This extension registers that application for Orca's
sleep mode, names the session and its keys where Orca says that the window put it to
sleep, and provides the session commands. Orca suspends its commands in sleep mode, so
in the session window xfreerdp's action script runs them: the extension writes their
current key bindings to a file for it (see ``session_keys``). It also writes Orca's
current speech settings to a file, so that the session host speaks the remote computer's
text with the voice Orca uses here. Orca does not tell an extension that it has reloaded
its settings, for example for another profile, which may change the bindings and drops
the entry for the sleep mode. So the extension looks after both and after the speech
settings while a session host runs, and announces the notices the session host reports
in its session file.

The end of a session is always announced, with the reason the session host
left in its end record: Orca was silent in the session window, so the user
must hear that the session is over and that Orca speaks again.  A session
host that vanished without an end record counts as an ended session too.

The command that ends the session asks the session host to end; a session
host that does not is ended by a signal, and killed if that does not help
either, so the command works whatever state the session is in.
"""

from __future__ import annotations

import os
import signal
import socket
from dataclasses import replace
from pathlib import Path

from gi.repository import Gio, GLib
from orca.ax_object import AXObject
from orca.command import KeyboardCommand

from orca import (
    gsettings_registry,
    keybindings,
    keynames,
    messages,
    script_manager,
    speech_manager,
)
from orca.extension import Extension, ExtensionPreference, SpeechOutput, SpeechOutputResult

from ._backend.silkthread import PACKAGE
from ._backend.silkthread.connections import DEFAULT_QUALITY, NO_PICTURE
from ._backend.silkthread.orca_support import supports_sessions
from ._backend.silkthread.session_errors import (
    CONNECTION_FAILURES,
    MESSAGES,
    N_,
    UNKNOWN_PEER,
    missing_client,
)
from ._backend.silkthread.session_guard import END_SECONDS, WARN_SECONDS
from ._backend.silkthread.session_keys import (
    BINDINGS_FILE,
    CONTROL_SOCKET,
    SESSION_INFO,
    from_binding,
    write_bindings,
)
from ._backend.silkthread.session_log import SessionLog
from ._backend.silkthread.session_state import (
    APP_ID,
    END_RECORD_SECONDS,
    SessionState,
    process_alive,
    remove_leftovers,
    settled,
)
from ._backend.silkthread.session_state import read as read_state
from ._backend.silkthread.speech_settings import (
    SPEECH_FILE,
    SpeechSettings,
    VoiceSet,
    module_from_orca,
    voice_from_orca,
    write_settings,
)
from ._backend.silkthread.x11 import Display
from ._backend.silkthread_core import product
from .role import Role, _

QUALITY_SETTING = "picture_quality"
RECONNECT_SETTING = "reconnect"
# The modifiers of the session keys.  They are keys Orca does not use itself: Orca
# gives a key that is taken to no second command, as with Shift+Ctrl+Alt+Q, its key for
# the sleep mode.  Never Ctrl and Alt together, which release the keyboard from the
# window of a virtual machine.  The Orca modifier is no choice: xfreerdp's action
# script cannot name it.
_SHIFT_ALT = keybindings.SHIFT_MODIFIER_MASK | keybindings.ALT_MODIFIER_MASK
WATCH_MILLISECONDS = 500
START_WAIT_TICKS = 60  # a session host that has just been started needs time to write its file
SPEECH_TICKS = 4  # Orca asks Speech Dispatcher for some of its speech settings
# The end of a session is announced once Orca has left the sleep mode of the session
# window, which it does when the window is gone; after this many ticks in any case.
END_MESSAGE_TICKS = 10
# After the command that ends the session: the session host gets this many ticks to end
# before it is sent SIGTERM, and this many before it is killed.  Ending normally, the
# host gives xfreerdp five seconds.
END_SIGNAL_TICKS = 6
END_KILL_TICKS = 20
# The picture of a session that can be without, by its state in the session file.
PICTURE_TEXTS = {
    "visible": N_("picture visible"),
    "hidden": N_("picture off"),
}
HOST_MODULE = f"{PACKAGE}.session_host".encode()
CLIENT_ROLE_SUPPORTED = supports_sessions()
UNSUPPORTED_ORCA = N_(
    "Outgoing sessions need a newer development state of Orca 52: this one leaves the sleep "
    "mode in the session window. Incoming sessions are not affected."
)


def _runtime_dir() -> Path | None:
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if not base.startswith("/"):
        return None
    path = Path(base) / "silkthread"
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        return None
    return path


def _sleeping() -> bool:
    """Whether Orca is in sleep mode now, in which it may drop what it is asked to say."""
    return bool(script_manager.get_manager().is_sleep_mode_active())


def _in_session_window() -> bool:
    """Whether Orca is awake in the session window, after its key for the sleep mode.

    The action script sends the commands of that window; Orca's own run as well then.
    """
    script = script_manager.get_manager().get_active_script()
    return script is not None and AXObject.get_name(script.app) == APP_ID


def _is_session_host(pid: int) -> bool:
    """Whether the process is a session host; its number may belong to another one by now."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            return HOST_MODULE in handle.read(4096).split(b"\0")
    except OSError:
        return False


def _focus_to_desktop(pid: int) -> None:
    """Gives the keyboard focus back for a session host that ended without doing so.

    A session host that was killed or crashed leaves the focus on no window,
    and then the keys of the window manager and of the panel do nothing.
    """
    try:
        display = Display()
    except OSError:
        return
    try:
        result = display.hand_over_focus(0)
    finally:
        display.close()
    SessionLog(pid=pid).event("vanished", focus=result)


def _key_name(binding: keybindings.KeyBinding | None) -> str | None:
    if binding is None:
        return None
    key = keynames.get_key_name(binding.keysymstring) or binding.keysymstring
    return keybindings.get_modifier_names(binding.modifiers) + key


def _orca_speech() -> SpeechSettings:
    """The voice sets of the active profile as Orca speaks with them now."""
    manager = speech_manager.get_manager()
    registry = gsettings_registry.get_registry()
    module = module_from_orca(manager.get_current_server(), manager.get_current_synthesizer())
    primary = voice_from_orca(
        manager.get_voice_properties("default"), VoiceSet(), module is not None
    )
    sets = {}
    for name in manager.get_voice_set_names():
        voice = dict(manager.get_voice_set_voice("default", name))
        if not voice:
            continue  # Orca does not use a set without an established voice.
        # Values changed by key while the set is selected by hand.
        for key, orca_key in (
            ("rate", "rate"),
            ("pitch", "average-pitch"),
            ("pitch-range", "pitch-range"),
            ("volume", "gain"),
        ):
            found, value = registry.get_runtime_value("voice", key, voice_set=name)
            if found:
                voice[orca_key] = value
        sets[name] = voice_from_orca(voice, replace(primary, language=name), module is not None)
    chosen = manager.get_active_voice_set()
    return SpeechSettings(module, primary, sets, chosen if chosen in sets else None)


class OutgoingSessions(Role):
    def __init__(self, extension: Extension) -> None:
        super().__init__(extension)
        self._session_commands: list[KeyboardCommand] = []
        self._added_sleep_app = False
        self._watch_id = 0
        self._monitor: Gio.FileMonitor | None = None
        self._announced: set[str] = set()
        self._seen = False
        self._reconnecting = False
        self._waiting = 0
        self._title: str | None = None
        self._status_requests = 0
        self._bindings: dict[str, str] | None = None
        self._speech: SpeechSettings | None = None
        self._speech_wait = 0
        self._end_id = 0
        self._end_text = ""
        self._end_wait = 0
        # Ticks since the command that ends the session; None without such a command.
        self._ending: int | None = None

    def get_commands(self) -> list[KeyboardCommand]:
        def binding(key: str, mask: int) -> keybindings.KeyBinding:
            return keybindings.KeyBinding(key, mask)

        connections = KeyboardCommand(
            "remote_connections",
            self.open_connections,
            product.PRODUCT,
            _("Open the list of remote connections"),
            desktop_keybinding=binding("r", keybindings.ORCA_CTRL_MODIFIER_MASK),
            laptop_keybinding=binding("r", keybindings.ORCA_CTRL_MODIFIER_MASK),
        )
        if not CLIENT_ROLE_SUPPORTED:
            # Only the key that opens the list, so that it explains why there is none.
            return [connections]
        session = [
            KeyboardCommand(
                "session_leave",
                self.leave,
                product.PRODUCT,
                _("Leave the remote session"),
                desktop_keybinding=binding("Page_Down", _SHIFT_ALT),
                laptop_keybinding=binding("Page_Down", _SHIFT_ALT),
            ),
            KeyboardCommand(
                "session_fullscreen",
                self.toggle_fullscreen,
                product.PRODUCT,
                _(
                    "Switch the remote session between full screen and a window, "
                    "or its picture on and off"
                ),
                desktop_keybinding=binding("Return", _SHIFT_ALT),
                laptop_keybinding=binding("Return", _SHIFT_ALT),
            ),
            KeyboardCommand(
                "session_status",
                self.say_status,
                product.PRODUCT,
                _("Report the state of the remote session"),
                desktop_keybinding=binding("s", _SHIFT_ALT),
                laptop_keybinding=binding("s", _SHIFT_ALT),
            ),
            KeyboardCommand(
                "session_end",
                self.end,
                product.PRODUCT,
                _("End the remote session"),
                desktop_keybinding=binding("BackSpace", _SHIFT_ALT),
                laptop_keybinding=binding("BackSpace", _SHIFT_ALT),
            ),
        ]
        self._session_commands = session
        return [*session, connections]

    def get_preferences(self) -> list[ExtensionPreference]:
        if not CLIENT_ROLE_SUPPORTED:
            return [ExtensionPreference.info(_(UNSUPPORTED_ORCA))]
        missing = missing_client()
        return [
            ExtensionPreference.info(
                _(
                    "Outgoing sessions: open the list of remote connections with Orca+Control+R, "
                    "or the key set for it in the SilkThread group of the key bindings. The "
                    "remote computer needs SilkThread {version}, for NVDA or for Orca."
                ).format(version=product.VERSION),
            ),
            ExtensionPreference.info(
                _(MESSAGES[missing])
                if missing
                else _("FreeRDP and SilkThread's add-in for FreeRDP are installed.")
            ),
            ExtensionPreference.enum(
                QUALITY_SETTING,
                _("_Picture quality of remote sessions"),
                options=(
                    ("full", _("Full")),
                    ("lowest", _("Lowest")),
                    (NO_PICTURE, _("No picture (Linux only)")),
                ),
                default=DEFAULT_QUALITY,
            ),
            ExtensionPreference.boolean(RECONNECT_SETTING, _("_Reconnect automatically"), False),
        ]

    def _picture_quality(self) -> str:
        return str(self.settings.get(QUALITY_SETTING, default=DEFAULT_QUALITY))

    def _reconnects(self) -> bool:
        return self.settings.get(RECONNECT_SETTING, default=False) is True

    def start(self) -> None:
        if not CLIENT_ROLE_SUPPORTED:
            return
        self._keep_registered()
        self._update_speech()
        self.watch_session()
        directory = _runtime_dir()
        if self._monitor is None and directory is not None:
            # A session host started outside the connection list is found by its file.
            self._monitor = Gio.File.new_for_path(str(directory)).monitor_directory(
                Gio.FileMonitorFlags.NONE, None
            )
            self._monitor.connect("changed", self._on_runtime_changed)

    def _keep_registered(self) -> None:
        """Has Orca sleep in the session window and publishes the keys of its commands."""
        apps = list(self.controller.get_value_internal("SleepModeManager", "SleepModeApps") or [])
        if APP_ID not in apps:
            self.controller.set_value_internal("SleepModeManager", "SleepModeApps", [*apps, APP_ID])
            self._added_sleep_app = True
        self._update_bindings()

    def _on_runtime_changed(
        self, _monitor: Gio.FileMonitor, file: Gio.File, _other: object, event: object
    ) -> None:
        if file.get_basename() == SESSION_INFO and event in (
            Gio.FileMonitorEvent.CREATED,
            Gio.FileMonitorEvent.CHANGES_DONE_HINT,
        ):
            self.watch_session()
            self._answer_status_request()

    def stop(self) -> None:
        if not CLIENT_ROLE_SUPPORTED:
            return
        if self._monitor is not None:
            self._monitor.cancel()
            self._monitor = None
        self._unwatch()
        self._drop_end_message()
        if self._added_sleep_app:
            apps = self.controller.get_value_internal("SleepModeManager", "SleepModeApps") or []
            remaining = [app for app in apps if app != APP_ID]
            self.controller.set_value_internal("SleepModeManager", "SleepModeApps", remaining)
            self._added_sleep_app = False
        directory = _runtime_dir()
        if directory is not None:
            (directory / BINDINGS_FILE).unlink(missing_ok=True)
            (directory / SPEECH_FILE).unlink(missing_ok=True)
        self._speech = None

    def _update_speech(self) -> None:
        """Publishes Orca's current speech settings for the speech of a remote session."""
        settings = _orca_speech()
        directory = _runtime_dir()
        if directory is None:
            return
        path = directory / SPEECH_FILE
        if settings == self._speech and path.exists():
            return
        try:
            write_settings(path, settings)
        except OSError:
            return
        self._speech = settings

    def _update_bindings(self) -> None:
        bindings = {}
        for command in self._session_commands:
            kb = command.get_keybinding()
            if kb is None:
                continue
            combination = from_binding(kb.keysymstring, kb.modifiers)
            if combination is not None:
                bindings[combination] = command.get_name().removeprefix("session_")
        directory = _runtime_dir()
        if directory is None:
            return
        path = directory / BINDINGS_FILE
        if bindings != self._bindings or not path.exists():
            write_bindings(str(path), bindings)
            self._bindings = bindings

    def _command_key(self, name: str) -> str | None:
        for command in self._session_commands:
            if command.get_name() == name:
                return _key_name(command.get_keybinding())
        return None

    def _end_key_hint(self) -> str:
        """The sentence that names the key which ends the session; empty without a key."""
        key = self._command_key("session_end")
        return _("{key} ends it.").format(key=key) if key else ""

    def on_speech_output(self, output: SpeechOutput) -> SpeechOutputResult | None:
        """Names the session where Orca says that the session window put it to sleep."""
        if output.text != str(messages.SLEEP_MODE_ENABLED_FOR % APP_ID):
            return None
        return SpeechOutputResult.replace(self._entry_message())

    def _entry_message(self) -> str:
        found = self._read_state()
        picture = found[0].picture if found is not None else None
        if self._title and picture is not None:
            # Whether others can see the session belongs to what is said on entering it.
            name = _("Remote session {title}").format(title=self._title)
            head = f"{name}, {_(PICTURE_TEXTS[picture])}."
        elif self._title:
            head = _("Remote session {title}.").format(title=self._title)
        else:
            head = _("Remote session.")
        leave = self._command_key("session_leave")
        parts = [
            head,
            _("{key} leaves it.").format(key=leave) if leave else "",
            self._end_key_hint(),
        ]
        return " ".join(part for part in parts if part)

    def session_starting(self, title: str) -> None:
        """Called by the connection list just before it starts a session host."""
        self._unwatch()
        self._drop_end_message()
        self._clear_old_record()
        self._ending = None
        self._title = title
        self.watch_session(starting=True)

    def watch_session(self, starting: bool = False) -> None:
        """Announces session errors while a session host runs; starts the poll if needed."""
        if self._watch_id == 0:
            self._announced = set()
            self._seen = False
            self._reconnecting = False
            self._waiting = START_WAIT_TICKS if starting else 0
            self._speech_wait = SPEECH_TICKS
            found = self._read_state()
            if found is None and not starting:
                return
            self._status_requests = found[0].status_requests if found is not None else 0
            # The session uses the keys and the voice Orca has now.
            self._keep_registered()
            self._update_speech()
            self._watch_id = GLib.timeout_add(WATCH_MILLISECONDS, self._watch)

    def _unwatch(self) -> None:
        if self._watch_id:
            GLib.source_remove(self._watch_id)
            self._watch_id = 0

    def _drop_end_message(self) -> None:
        if self._end_id:
            GLib.source_remove(self._end_id)
            self._end_id = 0
        self._end_text = ""

    def _info_path(self) -> Path | None:
        directory = _runtime_dir()
        return None if directory is None else directory / SESSION_INFO

    def _read_state(self) -> tuple[SessionState, float] | None:
        """The session host's state and the age of its file; None without a file."""
        path = self._info_path()
        return None if path is None else read_state(path)

    def _clear_old_record(self) -> None:
        """Removes what an earlier session left, so it is not taken for the next one."""
        path = self._info_path()
        found = self._read_state()
        if path is None or found is None:
            return
        state = found[0]
        if state.ended or state.pid is None or not process_alive(state.pid):
            path.unlink(missing_ok=True)

    def _watch(self) -> bool:
        found = self._read_state()
        if found is None:
            if not self._seen and self._waiting > 0:
                self._waiting -= 1
                if self._waiting > 0:
                    return True
                # The session host that was started never reported.
                failed = SessionState(title=self._title or "", error="start_failed", ended=True)
                self._session_over(failed)
                return False
            # A session that was seen and left no end record is over all the same.
            self._session_over(SessionState(title=self._title or "", ended=True))
            return False
        state, age = found
        alive = state.pid is None or process_alive(state.pid)
        if not alive and not state.ended and state.pid is not None:
            # No end record: the session host did not get to its teardown.
            _focus_to_desktop(state.pid)
        state = settled(state, alive)
        if state.ended:
            path = self._info_path()
            if path is not None:
                path.unlink(missing_ok=True)
                if not alive and state.pid is not None:
                    remove_leftovers(path.parent, state.pid)
            if self._seen or self._waiting > 0 or age <= END_RECORD_SECONDS:
                self._session_over(state)
            else:
                # Left behind by a session nobody waited for, for example before Orca started.
                self._session_over(None)
            return False
        self._seen = True
        self._keep_registered()
        if self._ending is not None:
            self._ending += 1
            self._force_end(state.pid, self._ending)
        self._speech_wait -= 1
        if self._speech_wait <= 0:
            # The voice may change while a session is open, for example its rate by a key.
            self._speech_wait = SPEECH_TICKS
            self._update_speech()
        self._title = state.title or self._title
        if state.reconnecting != self._reconnecting:
            self._reconnecting = state.reconnecting
            self.controller.present_message_internal(
                _("Connection to the remote computer interrupted, reconnecting.")
                if state.reconnecting
                else _("Connected to the remote computer again.")
            )
        for key in state.notices:
            if key not in self._announced and key in MESSAGES:
                self._announced.add(key)
                text = self._message(key, state.peer)
                if key == "no_remote_speech":
                    text = " ".join(part for part in (text, self._end_key_hint()) if part)
                self.controller.present_message_internal(text)
        return True

    @staticmethod
    def _force_end(pid: int | None, ticks: int) -> None:
        """Ends a session host that did not follow the command to end the session."""
        if pid is None or ticks not in (END_SIGNAL_TICKS, END_KILL_TICKS):
            return
        if not _is_session_host(pid):
            return
        try:
            os.kill(pid, signal.SIGTERM if ticks == END_SIGNAL_TICKS else signal.SIGKILL)
        except OSError:
            pass

    def _session_over(self, state: SessionState | None) -> None:
        """Ends the watch; with a state, announces the end of that session."""
        self._watch_id = 0
        title = (state.title if state is not None else "") or self._title or ""
        seen = self._seen
        self._seen = False
        self._waiting = 0
        if self._ending is not None:
            self._ending = None
            if state is not None and state.error is None:
                # The session host could not say so itself any more.
                state = replace(state, closed=True)
        self._title = None
        if state is None or (not seen and state.error is None and not state.closed):
            # Nothing was opened and nothing is known: there is nothing to tell.
            return
        self._end_text = self._end_message(state, title)
        self._end_wait = END_MESSAGE_TICKS
        if self._end_id == 0:
            self._end_id = GLib.timeout_add(WATCH_MILLISECONDS, self._announce_end)

    def _end_message(self, state: SessionState, title: str) -> str:
        if state.error == "start_failed":
            return _("The remote session could not be started.")
        reason = ""
        if state.error in MESSAGES and state.error != "session_ended":
            reason = self._message(state.error, state.peer)
        if state.error in CONNECTION_FAILURES and reason:
            # The session never opened; the reason says so.
            return reason
        if state.closed:
            text = _("Remote session {title} closed.") if title else _("Remote session closed.")
            return text.format(title=title)
        if title:
            text = _("Remote session {title} has ended.").format(title=title)
        else:
            text = _("The remote session has ended.")
        return " ".join(part for part in (text, reason) if part)

    def _announce_end(self) -> bool:
        """Says the pending end message as soon as Orca speaks again."""
        self._end_wait -= 1
        if self._end_wait > 0 and _sleeping():
            return True
        self._end_id = 0
        text, self._end_text = self._end_text, ""
        if text:
            self.controller.present_message_internal(text)
        return False

    def _message(self, key: str, peer: object) -> str:
        text = _(MESSAGES[key])
        if "{own}" in text:
            shown = peer if isinstance(peer, str) and peer.isprintable() else _(UNKNOWN_PEER)
            text = text.format(peer=shown, own=f"{product.PRODUCT} {product.VERSION}")
        elif key == "no_remote_speech":
            text = text.format(seconds=round(END_SECONDS - WARN_SECONDS))
        return text

    def _send(self, command: str) -> bool:
        directory = _runtime_dir()
        if directory is None:
            return False
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sender:
            try:
                sender.sendto(command.encode("ascii"), str(directory / CONTROL_SOCKET))
            except OSError:
                return False
        return True

    def _no_session(self) -> bool:
        self.controller.present_message_internal(_("No remote session is open."))
        return True

    def open_connections(self) -> bool:
        if not CLIENT_ROLE_SUPPORTED:
            self.controller.present_message_internal(_(UNSUPPORTED_ORCA))
            return True
        from ._backend.silkthread import connection_dialog

        connection_dialog.show(_, self.session_starting, self._picture_quality, self._reconnects)
        return True

    def leave(self) -> bool:
        return self._send("leave") or self._no_session()

    def end(self) -> bool:
        """Ends the session: asks the session host, and makes sure that it ends."""
        found = self._read_state()
        state = found[0] if found is not None else SessionState()
        running = not state.ended and state.pid is not None and process_alive(state.pid)
        if not self._send("end") and not running:
            return self._no_session()
        if running and self._ending is None:
            self._ending = 0
            self.watch_session()
        return True

    def toggle_fullscreen(self) -> bool:
        return _in_session_window() or self._send("fullscreen") or self._no_session()

    def say_status(self) -> bool:
        return _in_session_window() or self.report_status()

    def _answer_status_request(self) -> None:
        """Says the state for the key pressed in the session window."""
        found = self._read_state()
        if found is not None and found[0].status_requests > self._status_requests:
            self._status_requests = found[0].status_requests
            self.report_status()

    def report_status(self) -> bool:
        found = self._read_state()
        if found is None:
            return self._no_session()
        state = found[0]
        if state.ended or not state.title or state.pid is None:
            return self._no_session()
        if not process_alive(state.pid):
            return self._no_session()
        parts = [_("Remote session {title}").format(title=state.title)]
        if state.reconnecting:
            parts.append(_("connection interrupted, reconnecting"))
        else:
            parts.append(
                _("speech connected") if state.speech else _("no speech from the remote computer")
            )
            parts.append(_("braille connected") if state.braille else _("no braille"))
        if state.picture is not None:
            parts.append(_(PICTURE_TEXTS[state.picture]))
        self.controller.present_message_internal(", ".join(parts) + ".")
        return True
