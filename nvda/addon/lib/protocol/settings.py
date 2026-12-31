# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later
"""Attribute values that describe driver settings and gestures.

The lines carry them as ``[className, fields]`` pairs. Decoding checks every
field of the plain value and then builds the object with its constructor;
a value that does not fit raises ``ValueError``.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable, Mapping
from typing import Any

import inputCore
from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting, NumericDriverSetting
from autoSettingsUtils.utils import StringParameterInfo
from logHandler import log
from synthDriverHandler import VoiceInfo

from ..silkthread_core.attributes import NUMBERS, checkGestureMap, checkSetting, checkSettings, isText, pair

_SETTING_CLASSES: dict[str, type[DriverSetting]] = {
	cls.__name__: cls for cls in (DriverSetting, NumericDriverSetting, BooleanDriverSetting)
}


def availableValuesName(settingId: str) -> str:
	"""The driver attribute and protocol attribute with the values a list setting can take."""
	return f"available{settingId.capitalize()}s"


def isListSetting(setting: DriverSetting) -> bool:
	return not isinstance(setting, (BooleanDriverSetting, NumericDriverSetting))


def encodeSettings(settings: Iterable[DriverSetting]) -> list:
	encoded = []
	for setting in settings:
		fields: dict[str, Any] = {
			"id": setting.id,
			"displayNameWithAccelerator": setting.displayNameWithAccelerator,
			"displayName": setting.displayName,
			"availableInSettingsRing": setting.availableInSettingsRing,
			"defaultVal": setting.defaultVal,
		}
		if isinstance(setting, NumericDriverSetting):
			fields.update((name, getattr(setting, name)) for name in NUMBERS[1:])
		elif isListSetting(setting) and not isinstance(setting.defaultVal, str):
			fields["defaultVal"] = None
		entry = [type(setting).__name__, fields]
		try:
			checkSetting(entry)
		except ValueError:
			# The other side would end the connection for it.
			log.debugWarning(f"Setting {setting.id!r} has no form the protocol allows and is not offered")
			continue
		encoded.append(entry)
	return encoded


def decodeSettings(value: object) -> list[DriverSetting]:
	# Nothing of NVDA is built before the whole value has been checked.
	return [_buildSetting(name, fields) for name, fields in checkSettings(value)]


def _buildSetting(name: str, fields: dict[str, Any]) -> DriverSetting:
	kwargs = {key: value for key, value in fields.items() if key not in ("id", "displayNameWithAccelerator")}
	# The values live on the other computer, not in the configuration of this one.
	kwargs["useConfig"] = False
	return _SETTING_CLASSES[name](fields["id"], fields["displayNameWithAccelerator"], **kwargs)


def encodeAvailableValues(values: Mapping[str, StringParameterInfo]) -> dict:
	encoded = {}
	for key, info in values.items():
		fields = {"id": info.id, "displayName": info.displayName}
		if isinstance(info, VoiceInfo):
			fields["language"] = info.language or None  # type: ignore[assignment]
		entry = [type(info).__name__, fields]
		try:
			_checkAvailableValue(key, entry)
		except ValueError:
			# The other side would end the connection for it.
			log.debugWarning("A value of a setting has no form the protocol allows and is not offered")
			continue
		encoded[key] = entry
	return encoded


def _checkAvailableValue(key: object, item: object) -> tuple[type[StringParameterInfo], tuple]:
	"""Class and arguments of a possible value of a setting, from plain values that were all checked."""
	name, fields = pair(item)
	voice = name == VoiceInfo.__name__
	if not voice and name != StringParameterInfo.__name__:
		raise ValueError("Unknown class of a value")
	if set(fields) != ({"id", "displayName", "language"} if voice else {"id", "displayName"}):
		raise ValueError("Missing or unknown field of a value")
	if not isText(key) or fields["id"] != key or not isText(fields["displayName"]):
		raise ValueError("Invalid field of a value")
	if not voice:
		return StringParameterInfo, (key, fields["displayName"])
	language = fields["language"]
	if language is not None and not isText(language, 64):
		raise ValueError("Invalid language of a voice")
	return VoiceInfo, (key, fields["displayName"], language)


def decodeAvailableValues(value: object) -> OrderedDict[str, StringParameterInfo]:
	if not isinstance(value, dict):
		raise ValueError("Expected a mapping of values")
	checked = [_checkAvailableValue(key, item) for key, item in value.items()]
	# Nothing of NVDA is built before the whole value has been checked.
	return OrderedDict((arguments[0], cls(*arguments)) for cls, arguments in checked)


def checkValue(setting: DriverSetting, value: object) -> None:
	"""Refuse a value whose type or range does not fit the setting."""
	if isinstance(setting, NumericDriverSetting):
		valid = type(value) is int and setting.minVal <= value <= setting.maxVal
	elif isinstance(setting, BooleanDriverSetting):
		valid = type(value) is bool
	else:
		valid = isText(value)
	if not valid:
		raise ValueError("Value does not fit the setting")


def encodeGestureMap(gestureMap: inputCore.GlobalGestureMap | None) -> list | None:
	if gestureMap is None:
		return None
	return [type(gestureMap).__name__, gestureMap.export()]


def decodeGestureMap(value: object) -> inputCore.GlobalGestureMap | None:
	classes = checkGestureMap(value)
	if classes is None:
		return None
	gestureMap = inputCore.GlobalGestureMap()
	gestureMap.update(classes)
	return gestureMap
