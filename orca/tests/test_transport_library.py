"""Which xrdp library is loaded, and by whom."""

from __future__ import annotations

import os
import tempfile
import unittest
from unittest.mock import patch

from _backend.silkthread.transport import XrdpChannel
from _backend.silkthread_core.wire import BRAILLE_CHANNEL, SPEECH_CHANNEL

CDLL = "_backend.silkthread.transport.c.CDLL"


class LibrarySelectionTests(unittest.TestCase):
    def test_selected_library_is_used_for_both_channels(self) -> None:
        with tempfile.NamedTemporaryFile() as library:
            for channel in (SPEECH_CHANNEL, BRAILLE_CHANNEL):
                with (
                    self.subTest(channel=channel),
                    patch.dict(os.environ, {"SILKTHREAD_XRDP_LIBRARY": library.name}, clear=True),
                    patch("os.geteuid", return_value=1001),
                    patch(CDLL, side_effect=OSError("test loader")) as loader,
                ):
                    with self.assertRaisesRegex(OSError, "test loader"):
                        XrdpChannel(channel)
                    loader.assert_called_once_with(library.name)

    def test_invalid_selection_never_loads_a_library(self) -> None:
        for value in ("", "libxrdpapi.so", "/nonexistent/libxrdpapi.so"):
            with (
                self.subTest(value=value),
                patch.dict(os.environ, {"SILKTHREAD_XRDP_LIBRARY": value}, clear=True),
                patch("os.geteuid", return_value=1001),
                patch(CDLL) as loader,
            ):
                with self.assertRaises(OSError):
                    XrdpChannel()
                loader.assert_not_called()

    def test_root_is_rejected_before_loading(self) -> None:
        with (
            patch("os.geteuid", return_value=0),
            patch(CDLL) as loader,
        ):
            with self.assertRaises(PermissionError):
                XrdpChannel()
            loader.assert_not_called()
