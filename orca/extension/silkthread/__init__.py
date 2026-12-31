# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""SilkThread for Orca: speech and braille of a remote computer on the local one."""

from __future__ import annotations

from orca.command import KeyboardCommand

from orca import debug
from orca.extension import Extension, ExtensionPreference, SpeechOutput, SpeechOutputResult

from ._backend.silkthread import SOFTWARE
from ._backend.silkthread_core import wire
from .incoming import IncomingSessions
from .outgoing import OutgoingSessions
from .role import _


class SilkThread(Extension):
    # Orca reads these from the source before it loads the extension: literals only.
    GROUP_LABEL = "SilkThread"
    DESCRIPTION = _("Speech and braille of a remote computer on the local one, in both directions.")
    VERSION = "@VERSION@"
    AUTHOR = "Emanuel Helms"

    def __init__(self) -> None:
        super().__init__()
        self.incoming = IncomingSessions(self)
        self.outgoing = OutgoingSessions(self)

    def get_preferences(self) -> list[ExtensionPreference]:
        # Orca's dialog has no buttons for extensions; the list of connections has them.
        documents = _(
            "User guide and changelog: open the list of remote connections with "
            "Orca+Control+R. It has a button for each."
        )
        return [
            *self.incoming.get_preferences(),
            *self.outgoing.get_preferences(),
            ExtensionPreference.info(documents),
        ]

    def _get_commands(self) -> list[KeyboardCommand]:
        return [*self.incoming.get_commands(), *self.outgoing.get_commands()]

    def on_ready(self) -> None:
        debug.print_message(
            debug.LEVEL_INFO, f"SILKTHREAD: {SOFTWARE} ready, protocol {wire.PROTOCOL_VERSION}"
        )
        self.on_enabled()

    def on_enabled(self) -> None:
        self.incoming.start()
        self.outgoing.start()

    def on_disabled(self) -> None:
        self.incoming.disable()
        self.outgoing.stop()

    def on_shutdown(self) -> None:
        self.incoming.shutdown()
        self.outgoing.stop()

    def on_speech_output(self, output: SpeechOutput) -> SpeechOutputResult | None:
        self.incoming.on_speech_output()
        return self.outgoing.on_speech_output(output)
