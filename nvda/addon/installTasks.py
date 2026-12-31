# SilkThread
# Copyright 2023 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

import subprocess
import typing
from time import sleep

import addonHandler
from logHandler import log


def onInstall():
	# Not when this module is loaded: for an update NVDA runs onUninstall of the old version, and
	# Python would keep the old catalogue for the new version, which has the same path.
	addonHandler.initTranslation()
	addon: addonHandler.Addon = addonHandler.getCodeAddon()
	conflicting = addon.loadModule("lib.oldAddons").enabled()
	if conflicting:
		import gui
		import wx

		names = ", ".join(conflicting)
		gui.messageBox(
			# Translators: Shown while SilkThread is installed next to an add-on it replaces.
			# {names} is the name of that add-on.
			_(
				"{names} is installed and active. Only one of it and SilkThread may run: "
				"disable or remove {names} in the add-on store before you restart NVDA.",
			).format(names=names),
			"SilkThread",
			wx.OK | wx.ICON_WARNING,
		)


def onUninstall():
	if typing.TYPE_CHECKING:
		from .lib import rdPipe
	else:
		addon: addonHandler.Addon = addonHandler.getCodeAddon()
		rdPipe = addon.loadModule("lib.rdPipe")
	try:
		rdPipe.dllInstall(install=False, comServer=True, rdp=True)
	except subprocess.CalledProcessError:
		log.debugWarning("Failed to uninstall RD Pipe", exc_info=True)
	# Sleep for a second to ensure we can delete the directory.
	sleep(1.0)
