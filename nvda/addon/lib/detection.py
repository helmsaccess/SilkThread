# SilkThread
# Copyright 2023 Leonard de Ruijter <alderuijter@gmail.com>
# License: GNU General Public License version 2.0 or later

import bdDetect
from utils.security import isRunningOnSecureDesktop

from . import configuration, oldAddons
from .protocol import DriverType, isRefused
from .silkthread_core.messages import CHANNEL_NAMES
from .silkthread_core.wire import FORMER_SPEECH_CHANNEL
from .wtsVirtualChannel import getRemoteSessionMetrics


def bgScanRD(
	driverType: DriverType = DriverType.BRAILLE,
	limitToDevices: list[str] | None = None,
	formerProducts: bool = False,
):
	"""``formerProducts``: also try the speech channel of the products SilkThread replaces.

	They never answer on SilkThread's channels. On their own one they get its hello, refuse
	it and tell their user.
	"""
	from .driver import RemoteDriver

	if oldAddons.running():
		return

	operatingMode = configuration.getOperatingMode()
	if limitToDevices and RemoteDriver.name not in limitToDevices:
		return
	isSecureDesktop: bool = isRunningOnSecureDesktop()
	if (
		operatingMode & configuration.OperatingMode.SERVER
		and not isSecureDesktop
		and getRemoteSessionMetrics() == 1
		and not isRefused(driverType)
	):
		ports = [CHANNEL_NAMES[driverType]]
		if formerProducts:
			ports.append(FORMER_SPEECH_CHANNEL)
		for port in ports:
			yield (
				RemoteDriver.name,
				bdDetect.DeviceMatch(type=bdDetect.ProtocolType.CUSTOM, id=port, port=port, deviceInfo={}),
			)
