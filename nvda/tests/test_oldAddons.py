# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""Which add-ons count as running or enabled next to SilkThread."""

from __future__ import annotations

import types
import unittest
import unittest.mock

import addonHandler
from lib import oldAddons


def _addon(name: str, disabled: bool = False, removing: bool = False) -> types.SimpleNamespace:
	return types.SimpleNamespace(
		name=name, manifest={"summary": name.title()}, isDisabled=disabled, isPendingRemove=removing
	)


class TestOldAddons(unittest.TestCase):
	def test_only_the_replaced_add_ons_count(self):
		installed = [_addon("rdAccess"), _addon("silkThread"), _addon("rdAccessOrcaMod")]
		with unittest.mock.patch.object(addonHandler, "getRunningAddons", lambda: iter(installed)):
			self.assertEqual(["Rdaccess", "Rdaccessorcamod"], oldAddons.running())

	def test_a_disabled_or_removed_one_is_no_conflict(self):
		installed = [_addon("rdAccess", disabled=True), _addon("rdAccessOrcaMod", removing=True)]
		with unittest.mock.patch.object(addonHandler, "getAvailableAddons", lambda: iter(installed)):
			self.assertEqual([], oldAddons.enabled())
