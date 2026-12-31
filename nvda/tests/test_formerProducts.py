# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""RDAccess, RD Access Orca Mod or Orca Remote at the other end.

They use their own speech channel. SilkThread exchanges its first message there, so that the
client's side can refuse and announce it. The refusal itself is in test_protocolVersion.
"""

from __future__ import annotations

import ast
import types
import unittest
from collections import namedtuple
from fnmatch import fnmatch
from types import SimpleNamespace

from lib import protocol
from lib.namedPipe import FORMER_PIPE_GLOB_PATTERN, RD_PIPE_GLOB_PATTERN
from lib.protocol import DriverType
from lib.silkthread_core.messages import CHANNEL_NAMES
from lib.silkthread_core.wire import FORMER_SPEECH_CHANNEL

from ._fakes import ROOT, helloLine
from ._speechPeers import _ADDON, _classFromFile


class ServerTests(unittest.TestCase):
	def ports(self, **kwargs) -> list[str]:
		tree = ast.parse((_ADDON / "lib/detection.py").read_text(encoding="utf-8"))
		function = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
		function.body = [node for node in function.body if not isinstance(node, ast.ImportFrom)]
		match = namedtuple("DeviceMatch", "type id port deviceInfo")
		namespace = {
			"DriverType": DriverType,
			"CHANNEL_NAMES": CHANNEL_NAMES,
			"FORMER_SPEECH_CHANNEL": FORMER_SPEECH_CHANNEL,
			"RemoteDriver": SimpleNamespace(name="silkThreadRemote"),
			"oldAddons": SimpleNamespace(running=list),
			"configuration": SimpleNamespace(
				getOperatingMode=lambda: 1,
				OperatingMode=SimpleNamespace(SERVER=1),
			),
			"isRunningOnSecureDesktop": lambda: False,
			"getRemoteSessionMetrics": lambda: 1,
			"isRefused": lambda _driverType: False,
			"bdDetect": SimpleNamespace(DeviceMatch=match, ProtocolType=SimpleNamespace(CUSTOM=0)),
		}
		exec(compile(ast.Module([function], []), "detection.py", "exec"), namespace)  # noqa: S102
		return [found.port for _name, found in namespace["bgScanRD"](**kwargs)]

	def test_the_scan_for_speech_tries_the_former_channel_last(self):
		self.assertEqual(
			self.ports(driverType=DriverType.SPEECH, formerProducts=True),
			["SILKTHREAD-SPEECH", "NVDA-SPEECH"],
		)
		self.assertEqual(self.ports(driverType=DriverType.SPEECH), ["SILKTHREAD-SPEECH"])
		self.assertEqual(self.ports(), ["SILKTHREAD-BRAILLE"])

	def test_a_synthesizer_refused_while_it_is_tried_leaves_the_current_one(self):
		changed, scans = [], []
		namespace = {
			"synthDriverHandler": SimpleNamespace(findAndSetNextSynth=changed.append),
			"remoteSynthDriver": SimpleNamespace(name="silkThreadRemote", _configSection="speech"),
			"config": SimpleNamespace(conf={"speech": {}}),
			"AUTOMATIC_PORT": ("auto", "Automatic"),
		}
		detector = _classFromFile(
			_ADDON / "globalPlugins/silkThread/synthDetect.py",
			object,
			namespace,
			skip=frozenset({"__init__"}),
		)()
		tried, detector.currentSynthesizer = object(), object()
		detector.isRemoteSynthActive = detector.isRemoteSynthConfigured = False
		detector._queuedFuture = None
		detector._executor = SimpleNamespace(submit=scans.append)
		detector._fallback(tried)
		self.assertEqual(changed, [])
		detector._queueBgScan()
		self.assertEqual(scans, [])
		detector._fallback(detector.currentSynthesizer)
		self.assertEqual(changed, ["silkThreadRemote"])
		# Its client may come back: the next change of the focus looks for it.
		detector._queueBgScan()
		self.assertEqual(len(scans), 1)


class ClientTests(unittest.TestCase):
	def test_the_pipe_of_the_former_speech_channel_is_recognised(self):
		# The directory before the name is joined differently where the tests run.
		pipe = RD_PIPE_GLOB_PATTERN.replace("SILKTHREAD-*", "NVDA-SPEECH_1")
		self.assertTrue(fnmatch(pipe, FORMER_PIPE_GLOB_PATTERN))
		self.assertFalse(fnmatch(pipe, RD_PIPE_GLOB_PATTERN))
		self.assertFalse(fnmatch(pipe.replace("SPEECH", "BRAILLE"), FORMER_PIPE_GLOB_PATTERN))

	def test_connections_after_a_refusal_are_not_announced(self):
		protocol.forgetRefusals()
		self.addCleanup(protocol.forgetRefusals)
		said = []
		tree = ast.parse(
			(ROOT / "addon/globalPlugins/silkThread/handlers/_remoteHandler.py").read_text(encoding="utf-8"),
		)
		function = next(
			node
			for node in ast.walk(tree)
			if isinstance(node, ast.FunctionDef) and node.name == "_handleNotifications"
		)
		notifications = types.SimpleNamespace(MESSAGES=1, SOUNDS=2)
		namespace = {
			"protocol": protocol,
			"configuration": SimpleNamespace(
				getConnectionNotifications=lambda: 1,
				ConnectionNotifications=notifications,
			),
			"pgettext": lambda _context, text: text,
			"_": lambda text: text,
			"ui": SimpleNamespace(message=lambda text, **_kwargs: said.append(text)),
			"speech": SimpleNamespace(speech=SimpleNamespace(Spri=SimpleNamespace(NEXT=1))),
		}
		exec(compile(ast.Module([function], []), "_remoteHandler.py", "exec"), namespace)  # noqa: S102
		from .test_protocolVersion import Recorder

		handler = Recorder()
		self.addCleanup(handler.terminate)
		notify = namespace["_handleNotifications"]
		notify(handler, True)
		handler._onReceive(helloLine(version=4, channel="NVDA-SPEECH", software="Orca Remote 0.6.3"))
		notify(handler, False)
		notify(handler, True)
		self.assertEqual(said, ["Remote speech connected"])


if __name__ == "__main__":
	unittest.main()
