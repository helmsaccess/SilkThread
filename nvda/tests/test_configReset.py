# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""NVDA+Ctrl+R in a remote session: NVDA ends the remote synthesizer and loads the saved one."""

from __future__ import annotations

import enum
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import extensionPoints
import queueHandler

from ._speechPeers import _ADDON, _classFromFile


class OperatingMode(enum.IntFlag):
	SERVER = 0x1
	CLIENT = 0x2


class TestConfigReset(unittest.TestCase):
	def test_remote_speech_is_looked_for_once_nvda_has_loaded_the_saved_synthesizer(self):
		queueHandler.queuedFunctions.clear()
		events: list[str] = []
		config = SimpleNamespace(
			post_configProfileSwitch=extensionPoints.Action(),
			post_configReset=extensionPoints.Action(),
		)
		pluginType = _classFromFile(
			_ADDON / "globalPlugins/silkThread/__init__.py",
			object,
			{
				"addonHandler": MagicMock(),
				"braille": SimpleNamespace(handler=SimpleNamespace(_detector=None)),
				"config": config,
				"configuration": MagicMock(
					OperatingMode=OperatingMode,
					getOperatingMode=lambda _fromCache=False: OperatingMode.SERVER,
				),
				"gui": MagicMock(),
				"isRunningOnSecureDesktop": lambda: False,
				"log": MagicMock(),
				"oldAddons": SimpleNamespace(running=list),
				"product": SimpleNamespace(VERSION="0"),
				"queueHandler": queueHandler,
				"settingsPanel": MagicMock(),
				"typing": MagicMock(),
			},
		)
		pluginType.initializeOperatingModeServer = lambda _self: None
		plugin = pluginType()
		plugin._synthDetector = MagicMock()
		plugin._synthDetector.rescan = lambda force: events.append(f"rescan, force={force}")

		# As core.resetConfiguration does.
		config.post_configReset.notify(factoryDefaults=False)
		events.append("saved synthesizer loaded")
		queueHandler.pumpAll()

		self.assertEqual(events, ["saved synthesizer loaded", "rescan, force=True"])


if __name__ == "__main__":
	unittest.main()
