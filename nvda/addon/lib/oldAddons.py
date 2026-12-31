# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later

"""The add-ons SilkThread replaces.  They register the same connection component in
Windows, so only one of them and SilkThread may run."""

import addonHandler

NAMES = frozenset({"rdAccess", "rdAccessOrcaMod"})


def running() -> list[str]:
	"""The titles of those that run in this NVDA."""
	found = (addon for addon in addonHandler.getRunningAddons() if addon.name in NAMES)
	return sorted(addon.manifest["summary"] for addon in found)


def enabled() -> list[str]:
	"""The titles of those that are installed and will run after a restart."""
	return sorted(
		addon.manifest["summary"]
		for addon in addonHandler.getAvailableAddons()
		if addon.name in NAMES and not addon.isDisabled and not addon.isPendingRemove
	)
