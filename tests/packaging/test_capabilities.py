"""The installer's view of a computer, for the layouts of several distributions."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from buildlib import ROOT

sys.path.append(str(ROOT / "orca/extension/silkthread/_backend"))
from capabilities import DRIVER_PART, System, incoming_braille, incoming_speech, outgoing_sessions

# Where each distribution puts libraries.
LAYOUTS = {
    "openSUSE, Fedora": "usr/lib64",
    "Arch": "usr/lib",
    "Debian, Ubuntu": "usr/lib/x86_64-linux-gnu",
    "Debian on arm64": "usr/lib/aarch64-linux-gnu",
}


class Computer(System):
    def __init__(self, root: Path, programs: set[str], version: tuple[int, int] = (0, 12)) -> None:
        super().__init__(root, {}, lambda name: name if name in programs else None)
        self.speech_version = version

    def version(self, program: str) -> tuple[int, ...] | None:
        return self.speech_version if self.which(program) else None

    def python_module(self, name: str) -> bool:
        return True


class CapabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def add(self, path: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_bytes(b"")

    def test_libraries_are_found_in_every_layout(self) -> None:
        for distribution, directory in LAYOUTS.items():
            with self.subTest(distribution), tempfile.TemporaryDirectory() as name:
                self.root = Path(name)
                for library in (
                    "xrdp/libxrdpapi.so.0",
                    "brltty/libbrlttybst.so",
                    "brltty/libbrlttyxa2.so",
                    "freerdp3/libsilkthread-client.so",
                ):
                    self.add(f"{directory}/{library}")
                computer = Computer(self.root, {"speech-dispatcher", "brltty", "xfreerdp3"})
                for check in (incoming_speech, incoming_braille, outgoing_sessions):
                    feature = check(computer)
                    self.assertEqual((), feature.missing)

    def test_old_speech_dispatcher(self) -> None:
        self.add("usr/lib64/xrdp/libxrdpapi.so")
        feature = incoming_speech(Computer(self.root, {"speech-dispatcher"}, (0, 11)))
        self.assertEqual(("Speech Dispatcher 0.12 or later",), feature.missing)

    def test_brltty_without_silkthreads_driver(self) -> None:
        self.add("usr/lib64/brltty/libbrlttyxa2.so")
        self.add("usr/lib64/xrdp/libxrdpapi.so")
        feature = incoming_braille(Computer(self.root, {"brltty"}))
        self.assertEqual((DRIVER_PART,), feature.missing)


if __name__ == "__main__":
    unittest.main()
