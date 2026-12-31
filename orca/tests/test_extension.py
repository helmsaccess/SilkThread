# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""The extension as a whole: both roles behind one settings page."""

from __future__ import annotations

import types
import unittest

from tests.orca_double import ExtensionTestCase


class ExtensionTests(ExtensionTestCase):
    def test_one_settings_page_has_a_section_for_each_direction(self):
        preferences = self.load().SilkThread().get_preferences()
        sections = [text.split(":")[0] for text in preferences if isinstance(text, str)]
        self.assertEqual(["Incoming sessions", "Outgoing sessions"], sections[:2])
        keys = [entry[0] for entry in preferences if not isinstance(entry, str)]
        self.assertEqual(
            [
                "automatic",
                "remote_braille",
                "announce_connections",
                "picture_quality",
                "reconnect",
            ],
            keys,
        )

    def test_the_commands_of_both_directions_have_names_of_their_own(self):
        names = [command.name for command in self.load().SilkThread()._get_commands()]
        self.assertEqual(
            [
                "remote_speech",
                "local_speech",
                "toggle_remote_braille",
                "remote_status",
                "session_leave",
                "session_fullscreen",
                "session_status",
                "session_end",
                "remote_connections",
            ],
            names,
        )

    def test_each_text_reaches_both_directions(self):
        extension = self.load().SilkThread()
        published = []
        extension.incoming.on_speech_output = lambda: published.append(True)
        output = types.SimpleNamespace(text="Sleep mode enabled for silkthread-session")
        self.assertEqual("Remote session.", extension.on_speech_output(output).text)
        self.assertEqual([True], published)


if __name__ == "__main__":
    unittest.main()
