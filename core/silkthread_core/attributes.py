# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# License: GNU General Public License version 2.0 or later
"""Checks of the attribute values that describe NVDA's driver settings and gestures.

The lines carry them as ``[class name, fields]`` pairs. The checks work on the plain
values; NVDA builds its objects from what has passed them, Orca only needs the check.
"""

from __future__ import annotations

from typing import Any

from .wire import ProtocolError

MAX_SETTINGS = 64
MAX_NAME = 512
_SETTING = frozenset(
    ("id", "displayNameWithAccelerator", "displayName", "availableInSettingsRing", "defaultVal")
)
NUMBERS = ("defaultVal", "minVal", "maxVal", "minStep", "normalStep", "largeStep")


def isText(value: object, limit: int = MAX_NAME) -> bool:
    return isinstance(value, str) and 0 < len(value) <= limit


def pair(value: object) -> tuple[object, dict[str, object]]:
    """The class name and the fields of an object."""
    if not isinstance(value, list) or len(value) != 2 or not isinstance(value[1], dict):
        raise ProtocolError("Expected a pair of class name and fields")
    return value[0], value[1]


def checkSetting(value: object) -> tuple[str, dict[str, object]]:
    """The class name and the checked fields of one setting."""
    name, fields = pair(value)
    numeric = name == "NumericDriverSetting"
    if set(fields) != (_SETTING.union(NUMBERS) if numeric else _SETTING):
        raise ProtocolError("Missing or unknown field of a setting")
    identifier, default = fields["id"], fields["defaultVal"]
    if (
        not isinstance(identifier, str)
        or not isText(identifier, 64)
        or not identifier.isidentifier()
        or identifier.startswith("_")
        or not isText(fields["displayNameWithAccelerator"])
        or not isText(fields["displayName"])
        or type(fields["availableInSettingsRing"]) is not bool
    ):
        raise ProtocolError("Invalid field of a setting")
    if numeric:
        numbers = {key: number for key in NUMBERS if type(number := fields[key]) is int}
        valid = len(numbers) == len(NUMBERS) and (
            numbers["minVal"] <= numbers["defaultVal"] <= numbers["maxVal"]
        )
    elif name == "BooleanDriverSetting":
        valid = type(default) is bool
    else:
        valid = name == "DriverSetting" and (default in (None, "") or isText(default))
    if not valid:
        raise ProtocolError("Invalid class or default of a setting")
    return str(name), fields


def checkSettings(value: object) -> list[tuple[str, dict[str, object]]]:
    """The settings of ``supportedSettings``."""
    if not isinstance(value, list) or len(value) > MAX_SETTINGS:
        raise ProtocolError("Expected a list of settings")
    settings = [checkSetting(item) for item in value]
    if len({fields["id"] for _name, fields in settings}) != len(settings):
        raise ProtocolError("Ambiguous setting")
    return settings


def checkGestureMap(value: object) -> dict[str, Any] | None:
    """The classes with their scripts and gestures of ``gestureMap``; None without a map."""
    if value is None:
        return None
    name, classes = pair(value)
    if name != "GlobalGestureMap":
        raise ProtocolError("Expected a gesture map")
    for scripts in classes.values():
        if not isinstance(scripts, dict):
            raise ProtocolError("Expected the scripts of a class")
        for gestures in scripts.values():
            names = gestures if isinstance(gestures, list) else [gestures]
            if not all(isinstance(gesture, str) for gesture in names):
                raise ProtocolError("Expected gesture identifiers")
    return classes
