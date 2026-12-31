# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stand-ins for the parts of Orca and GLib that the extension uses."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
from unittest import mock

from tests import PACKAGE

EXTENSION = "orca_user_extension_test"


class Extension:
    def __init__(self) -> None:
        self.controller = mock.Mock()
        self.settings = mock.Mock()


class Preference:
    @staticmethod
    def info(message: str) -> str:
        return message

    @staticmethod
    def boolean(key: str, label: str, default: bool) -> tuple[object, ...]:
        return key, label, default

    @staticmethod
    def enum(key: str, label: str, **values: object) -> tuple[object, ...]:
        return key, label, values


class SpeechManager:
    """Orca's speech manager and settings registry as far as the extension reads them."""

    def __init__(self) -> None:
        self.server = "Speech Dispatcher"
        self.synthesizer = "espeak-ng"
        self.voice: dict[str, object] = {"rate": 50}
        self.sets: dict[str, dict[str, object]] = {}
        self.active = "primary"
        self.runtime: dict[tuple[str, str], object] = {}
        self.registry = types.SimpleNamespace(
            get_runtime_value=lambda _schema, key, *, voice_set: (
                (voice_set, key) in self.runtime,
                self.runtime.get((voice_set, key)),
            )
        )

    def get_current_server(self) -> str:
        return self.server

    def get_current_synthesizer(self) -> str:
        return self.synthesizer

    def get_voice_properties(self, _voice_type: str) -> dict[str, object]:
        return self.voice

    def get_voice_set_names(self) -> list[str]:
        return list(self.sets)

    def get_voice_set_voice(self, _voice_type: str, name: str) -> dict[str, object]:
        return self.sets[name]

    def get_active_voice_set(self) -> str:
        return self.active


class Result:
    def __init__(self, text: str) -> None:
        self.text = text

    @classmethod
    def replace(cls, text: str) -> Result:
        return cls(text)


class Script:
    """The script of Orca's sleep mode since it keeps the window it is activated for."""

    def _on_window_activated(self, event: object) -> bool:
        focus_manager.set_active_window(event)  # type: ignore[name-defined]  # noqa: F821
        return True


class OldScript:
    def _on_window_activated(self, _event: object) -> bool:
        return True


def orca_modules(
    version: str = "52.alpha", script_class: type = Script
) -> dict[str, types.ModuleType]:
    orca = types.ModuleType("orca")
    extension = types.ModuleType("orca.extension")
    extension.Extension = Extension
    extension.ExtensionPreference = Preference
    extension.SpeechOutput = types.SimpleNamespace
    extension.SpeechOutputResult = Result
    extension.get_translation = lambda _file: types.SimpleNamespace(gettext=lambda text: text)
    keybindings = types.ModuleType("orca.keybindings")
    keybindings.CTRL_MODIFIER_MASK = 4
    keybindings.ALT_MODIFIER_MASK = 8
    keybindings.SHIFT_MODIFIER_MASK = 1
    keybindings.ORCA_CTRL_MODIFIER_MASK = 260
    keybindings.ORCA_SHIFT_MODIFIER_MASK = 257
    keybindings.KeyBinding = Binding
    keybindings.get_modifier_names = lambda mask: "".join(
        name for bit, name in ((8, "Alt+"), (4, "Ctrl+"), (1, "Shift+")) if mask & bit
    )
    keynames = types.ModuleType("orca.keynames")
    keynames.get_key_name = lambda key: key.upper() if len(key) == 1 else key
    command = types.ModuleType("orca.command")
    command.KeyboardCommand = Command
    speech_manager = types.ModuleType("orca.speech_manager")
    speech_manager.manager = SpeechManager()
    speech_manager.get_manager = lambda: speech_manager.manager
    registry = types.ModuleType("orca.gsettings_registry")
    registry.get_registry = lambda: speech_manager.manager.registry
    messages = types.ModuleType("orca.messages")
    messages.SLEEP_MODE_ENABLED_FOR = "Sleep mode enabled for %s"
    orca_platform = types.ModuleType("orca.orca_platform")
    orca_platform.version = version
    script = types.ModuleType("orca.scripts.sleepmode.script")
    script.Script = script_class
    script_manager = types.ModuleType("orca.script_manager")
    script_manager.manager = mock.Mock(get_active_script=lambda: None)
    script_manager.get_manager = lambda: script_manager.manager
    ax_object = types.ModuleType("orca.ax_object")
    ax_object.AXObject = types.SimpleNamespace(get_name=str)
    debug = types.ModuleType("orca.debug")
    debug.LEVEL_INFO = 0
    debug.LEVEL_WARNING = 1
    debug.print_message = mock.Mock()
    language_utilities = types.ModuleType("orca.language_utilities")
    language_utilities.get_language_display_name = lambda name, in_own_language: f"<{name}>"
    gi = types.ModuleType("gi")
    repository = types.ModuleType("gi.repository")
    repository.Gio = types.SimpleNamespace()
    repository.GLib = types.SimpleNamespace()
    gi.repository = repository
    for name, module in (
        ("extension", extension),
        ("keybindings", keybindings),
        ("keynames", keynames),
        ("command", command),
        ("speech_manager", speech_manager),
        ("gsettings_registry", registry),
        ("debug", debug),
        ("messages", messages),
        ("script_manager", script_manager),
        ("ax_object", ax_object),
        ("orca_platform", orca_platform),
        ("language_utilities", language_utilities),
    ):
        setattr(orca, name, module)
    return {
        "orca.speech_manager": speech_manager,
        "orca.gsettings_registry": registry,
        "orca.debug": debug,
        "orca.messages": messages,
        "orca.script_manager": script_manager,
        "orca.ax_object": ax_object,
        "orca.orca_platform": orca_platform,
        "orca.scripts": types.ModuleType("orca.scripts"),
        "orca.scripts.sleepmode": types.ModuleType("orca.scripts.sleepmode"),
        "orca.scripts.sleepmode.script": script,
        "orca.language_utilities": language_utilities,
        "orca": orca,
        "orca.extension": extension,
        "orca.keybindings": keybindings,
        "orca.keynames": keynames,
        "orca.command": command,
        "gi": gi,
        "gi.repository": repository,
    }


class Binding:
    def __init__(self, key: str, mask: int) -> None:
        self.keysymstring = key
        self.modifiers = mask


class Command:
    def __init__(
        self,
        name: str,
        function: object,
        group_label: str,
        description: str,
        desktop_keybinding: object = None,
        laptop_keybinding: object = None,
    ):
        self.name = name
        self.function = function
        self.binding = desktop_keybinding

    def get_name(self) -> str:
        return self.name

    def get_keybinding(self) -> object:
        return self.binding


class ExtensionTestCase(unittest.TestCase):
    def load(self, version: str = "52.alpha", script: type = Script) -> types.ModuleType:
        """The built extension, imported like Orca does it, with the stand-ins."""
        for name in [name for name in sys.modules if name.startswith(EXTENSION)]:
            del sys.modules[name]
        patcher = mock.patch.dict(sys.modules, orca_modules(version, script))
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location(
            EXTENSION, PACKAGE / "__init__.py", submodule_search_locations=[str(PACKAGE)]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[EXTENSION] = module
        spec.loader.exec_module(module)
        return module
