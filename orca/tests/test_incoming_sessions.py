# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Incoming sessions: what the extension does with the speech and braille of a session."""

from __future__ import annotations

import os
import sys
import tempfile
import types
from unittest import mock

from _backend.silkthread.braille_routing import BrailleRouting
from _backend.silkthread.routing import RoutingPolicy
from _backend.silkthread.runtime import GlobalValues, GlobalVoiceFile, RuntimeStatus
from tests.orca_double import ExtensionTestCase, SpeechManager

DEFAULTS = {"rate": 50, "pitch": 5.0, "pitch-range": 5.0, "volume": 10.0}


class _Layer:
    """Gio.Settings of one profile's global voice."""

    def __init__(self, values: dict[str, float]) -> None:
        self.values = values

    def get_user_value(self, key: str) -> object:
        return self.values.get(key)

    def get_value(self, key: str) -> object:
        return types.SimpleNamespace(unpack=lambda: self.values.get(key, DEFAULTS[key]))


class _Manager(SpeechManager):
    def __init__(self) -> None:
        super().__init__()
        self.profile = "default"
        self.stored: dict[str, dict[str, float]] = {"default": {}, "work": {}}
        self.now = [50, 5.0, 5.0, 10.0]
        self.registry = types.SimpleNamespace(
            get_active_profile=lambda: self.profile,
            voice_set_sub_path=lambda kind: f"voice-sets/primary/{kind}",
            get_settings=lambda _schema, profile, _path: _Layer(self.stored[profile]),
        )
        for index, name in enumerate(("rate", "pitch", "pitch_range", "volume")):
            setattr(self, "get_" + name, lambda index=index: self.now[index])


class _Controller:
    def __init__(self, manager: _Manager) -> None:
        self.manager = manager
        self.said: list[str] = []
        self.selected: list[object] = []

    def get_value_internal(self, _module: str, _name: str) -> object:
        return self.manager.synthesizer

    def set_value_internal(self, _module: str, _name: str, value: object) -> bool:
        self.selected.append(value)
        return True

    def present_message_internal(self, text: str) -> None:
        self.said.append(text)


class IncomingTestCase(ExtensionTestCase):
    def setUp(self) -> None:
        self.module = self.load().incoming
        self.module.GLib.Error = OSError


class IncomingSpeechTests(IncomingTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.runtime = tempfile.TemporaryDirectory()
        self.addCleanup(self.runtime.cleanup)
        environment = {"XDG_RUNTIME_DIR": self.runtime.name, "DISPLAY": ":200"}
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.manager = _Manager()
        self.manager.synthesizer = "silkthread"
        sys.modules["orca.speech_manager"].manager = self.manager
        self.module.GLib.timeout_add = lambda _milliseconds, _function: 1
        self.module.GLib.source_remove = lambda _source: None
        self.controller = _Controller(self.manager)
        settings = types.SimpleNamespace(
            get=lambda name, default=None: False if name == "remote_braille" else default,
            set=lambda _name, _value: True,
        )
        self.extension = self.module.IncomingSessions(
            types.SimpleNamespace(controller=self.controller, settings=settings)
        )
        self.status = RuntimeStatus()
        self.status.publish(True, 1)
        self.voice = GlobalVoiceFile()
        self.extension.start()
        self.addCleanup(self.extension.shutdown)

    def test_saved_values_are_written_before_the_text_and_removed_at_the_end(self):
        self.manager.stored["default"] = {"rate": 47, "volume": 8.0}
        # A key press changes what Orca speaks with, not what is saved.
        self.manager.now[0] = 57
        self.extension.on_speech_output()
        self.assertEqual(GlobalValues(-6, 0, 0, 60), self.voice.read())
        self.manager.profile = "work"
        self.manager.stored["work"] = {"rate": 60}
        self.extension.on_speech_output()
        self.assertEqual(GlobalValues(20, 0, 0, 60), self.voice.read())
        self.extension.shutdown()
        self.assertIsNone(self.voice.read())

    def test_a_saved_change_is_explained_after_orcas_own_message(self):
        self.extension.on_speech_output()
        self.manager.stored["default"] = {"rate": 60}
        self.extension.on_speech_output()
        self.assertEqual([], self.controller.said)
        self.extension._tick()
        self.extension._tick()
        notice = "The global voice set of this computer is not used in the session."
        self.assertEqual([notice], self.controller.said)
        self.manager.sets = {"en": {}}
        self.manager.stored["default"] = {"rate": 65}
        self.extension.on_speech_output()
        self.extension._tick()
        self.assertEqual(
            notice + " Languages with their own voice set now sound different.",
            self.controller.said[1],
        )

    def test_another_profile_and_local_speech_need_no_explanation(self):
        self.extension.on_speech_output()
        self.manager.stored["work"] = {"rate": 60}
        self.manager.profile = "work"
        self.extension.on_speech_output()
        self.manager.synthesizer = "espeak-ng"
        self.manager.stored["work"] = {"rate": 70}
        self.extension.on_speech_output()
        self.extension._explain_stored_values()
        self.assertEqual([], self.controller.said)

    def test_new_voices_of_the_client_make_orca_ask_for_them(self):
        self.extension._tick()
        self.controller.selected.clear()
        self.extension._tick()
        self.assertEqual([], self.controller.selected)
        self.status.publish(True, 2)
        self.extension._tick()
        self.assertEqual(["silkthread"], self.controller.selected)

    def test_status_names_the_offsets_and_a_set_with_a_voice_of_another_language(self):
        self.manager.stored["default"] = {"rate": 47}
        self.manager.now = [57, 4.5, 5.0, 10.0]
        self.manager.sets = {
            "en": {"family": {"lang": "de"}},
            "fr": {"family": {"lang": "fr"}},
            "it": {},
        }
        self.extension.report_status()
        self.assertEqual(
            [
                (
                    "Speech: connected computer. "
                    "Rate: plus 10 compared with the connected computer. "
                    "Pitch: minus 5 compared with the connected computer. "
                    "The voice set <en> contains a voice for another language. "
                    "The braille display of the connected computer is turned off."
                )
            ],
            self.controller.said,
        )


class SynthesizerSelectionTests(IncomingTestCase):
    def run_case(self, previous, accepted, writable, recovery_writable=True):
        values = {} if previous is None else {"synthesizer": previous}
        stored = {"synthesizer": "espeak-ng"}
        active = ["espeak-ng"]
        recovery = {}
        synced = []

        def save(key, value):
            if writable:
                self.assertEqual("espeak-ng", recovery.get("fallback"))
                self.assertTrue(synced)
                stored[key] = value
            return writable

        profile = types.SimpleNamespace(set_string=save)
        registry = types.SimpleNamespace(
            get_active_profile=lambda: "test-profile",
            get_settings=lambda schema, name: profile if name == "test-profile" else None,
            get_runtime_value=lambda schema, key: (key in values, values.get(key)),
            set_runtime_value=lambda schema, key, value: values.update({key: value}),
            remove_runtime_value=lambda schema, key: values.pop(key, None),
        )
        self.module.gsettings_registry.get_registry = lambda: registry
        self.module.Gio.Settings = types.SimpleNamespace(sync=lambda: synced.append(True))
        method = self.module.IncomingSessions._select

        def select(module, key, value):
            if value == "silkthread":
                self.assertEqual(value, values["synthesizer"])
                if accepted == "error":
                    raise RuntimeError("failed")
                if not accepted:
                    return False
            active[0] = value
            return True

        def save_recovery(key, value):
            if recovery_writable:
                recovery[key] = value
            return recovery_writable

        remote = types.SimpleNamespace(
            settings=types.SimpleNamespace(set=save_recovery),
            controller=types.SimpleNamespace(
                get_value_internal=lambda *args: active[0],
                execute_command_internal=lambda *args: None,
                set_value_internal=select,
            ),
        )
        if accepted == "error" and recovery_writable:
            with self.assertRaises(RuntimeError):
                method(remote, "silkthread")
        else:
            self.assertEqual(
                bool(accepted and writable and recovery_writable),
                method(remote, "silkthread"),
            )
        success = accepted is True and writable and recovery_writable
        self.assertEqual("silkthread" if success else "espeak-ng", active[0])
        self.assertEqual("silkthread" if success else "espeak-ng", stored["synthesizer"])
        self.assertEqual(
            {"synthesizer": "silkthread"}
            if success
            else ({} if previous is None else {"synthesizer": previous}),
            values,
        )

    def test_profile_and_runtime_selection_are_transactional(self):
        for previous in (None, "saved"):
            for accepted, writable in ((True, True), (True, False), (False, True), ("error", True)):
                with self.subTest(previous=previous, accepted=accepted, writable=writable):
                    self.run_case(previous, accepted, writable)

    def test_unwritable_recovery_prevents_remote_selection(self):
        self.run_case(None, True, True, recovery_writable=False)


class ConnectionTimerTests(IncomingTestCase):
    def test_transient_failure_keeps_timer_and_recovers_without_log_flood(self):
        logs = self.module.debug.print_message
        attempts = []

        def update():
            attempts.append(True)
            if len(attempts) < 3:
                raise TypeError("constructor returned NULL")

        extension = types.SimpleNamespace(_tick_error=False, _update_connection=update)
        for _ in range(3):
            self.assertIs(True, self.module.IncomingSessions._tick(extension))
        self.assertEqual(3, len(attempts))
        logs.assert_called_once()
        self.assertFalse(extension._tick_error)
        self.assertNotIn("constructor", logs.call_args.args[1])


class LocalSpeechCommandTests(IncomingTestCase):
    def test_failed_selection_does_not_announce_success(self):
        for accepted in (False, True):
            with self.subTest(accepted=accepted):
                messages = []
                settings = {}
                policy = types.SimpleNamespace(automatic=True, fallback="espeak-ng")
                extension = types.SimpleNamespace(
                    settings=types.SimpleNamespace(
                        set=lambda k, v, values=settings: values.update({k: v})
                    ),
                    _policy=policy,
                    _select=lambda target, result=accepted: result,
                    controller=types.SimpleNamespace(present_message_internal=messages.append),
                )
                self.assertTrue(self.module.IncomingSessions.local(extension))
                self.assertFalse(settings["automatic"])
                self.assertFalse(policy.automatic)
                self.assertEqual(
                    [
                        "Using local speech."
                        if accepted
                        else "Could not switch to local speech. Check Orca speech settings."
                    ],
                    messages,
                )


class ConnectionRecoveryTests(IncomingTestCase):
    def test_speech_property_failure_does_not_block_local_braille_restore(self):
        unavailable = [True]
        restored = []

        def current(module, name):
            if module == "SpeechManager" and unavailable[0]:
                raise RuntimeError("Speech controller temporarily unavailable")
            return "espeak-ng"

        controller = types.SimpleNamespace(
            get_value_internal=current,
            set_value_internal=lambda module, name, value: restored.append(value) or True,
        )
        braille = BrailleRouting(controller, {})
        braille.pending_restore = True
        extension = types.SimpleNamespace(
            settings=types.SimpleNamespace(get=lambda name, **kwargs: name == "automatic"),
            controller=controller,
            _braille=braille,
            _policy=RoutingPolicy(),
            _runtime=types.SimpleNamespace(output=lambda: None),
            _explain_stored_values=lambda: None,
            _publish_stored_values=lambda: None,
            _refresh_voices=lambda _output: None,
            _tick_error=False,
            _stop_backend=lambda: None,
        )
        extension._update_connection = types.MethodType(
            self.module.IncomingSessions._update_connection, extension
        )
        self.assertTrue(self.module.IncomingSessions._tick(extension))
        self.assertTrue(extension._tick_error)
        self.assertEqual([True], restored)
        self.assertIsNone(braille.pending_restore)
        self.module.debug.print_message.assert_called_once()
        unavailable[0] = False
        self.assertTrue(self.module.IncomingSessions._tick(extension))
        self.assertFalse(extension._tick_error)
        self.assertEqual([True], restored)

    def test_unknown_speech_status_preserves_braille_status_without_claiming_local(self):
        for value in (None, "", RuntimeError("Speech controller temporarily unavailable")):
            with self.subTest(value=value):
                messages = []

                def current(*args, result=value):
                    if isinstance(result, Exception):
                        raise result
                    return result

                extension = types.SimpleNamespace(
                    controller=types.SimpleNamespace(
                        get_value_internal=current, present_message_internal=messages.append
                    ),
                    settings=types.SimpleNamespace(get=lambda *args, **kwargs: False),
                    _braille=types.SimpleNamespace(active=None, pending_restore=None),
                )
                self.assertTrue(self.module.IncomingSessions.report_status(extension))
                self.assertEqual(
                    [
                        "Speech status unavailable. "
                        "The braille display of the connected computer is turned off."
                    ],
                    messages,
                )
