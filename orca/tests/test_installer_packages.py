# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Which packages the installer chooses, and what it runs for them."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

import capabilities
from capabilities import Feature
from silkthread_installer import packages
from silkthread_installer.packages import ADDIN, DRIVER, Distribution, Packages, SetupError

RELEASES = {
    "leap": 'ID="opensuse-leap"\nID_LIKE="suse opensuse"\nVERSION_ID="16.1"\nPRETTY_NAME="Leap"',
    "tumbleweed": 'ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\nVERSION_ID="20261223"',
    "fedora": "ID=fedora\nVERSION_ID=44\nPRETTY_NAME='Fedora Linux 44'",
    "rocky": 'ID="rocky"\nID_LIKE="rhel centos fedora"\nVERSION_ID="10.1"',
    "debian": "ID=debian\nVERSION_ID=13\n\n# comment",
    "mint": "ID=linuxmint\nID_LIKE='ubuntu debian'",
    "arch": "ID=arch\nPRETTY_NAME='Arch Linux'",
    "other": "ID=void\nPRETTY_NAME='Void'",
}
OUTGOING = Feature("outgoing", (capabilities.FREERDP_PART, capabilities.ADDIN_PART))
BRAILLE = Feature("braille", (capabilities.DRIVER_PART,))


class DistributionTests(unittest.TestCase):
    def test_families(self) -> None:
        expected = {
            "leap": (packages.SUSE, "leap16.1"),
            "tumbleweed": (packages.SUSE, "tumbleweed"),
            "fedora": (packages.FEDORA, ""),
            "rocky": (packages.RHEL, ""),
            "debian": (packages.DEBIAN, ""),
            "mint": (packages.DEBIAN, ""),
            "arch": (packages.ARCH, ""),
            "other": (None, ""),
        }
        for name, text in RELEASES.items():
            with self.subTest(name), tempfile.NamedTemporaryFile("w") as release:
                release.write(text)
                release.flush()
                found = Distribution.read(Path(release.name))
                self.assertEqual(expected[name], (found.family, found.tag))


class Computer(Packages):
    """A computer whose package manager does what it is told."""

    def __init__(self, payload: Path, work: Path, tag: str, database: dict[str, str]) -> None:
        super().__init__(
            payload, work, "0.7.0", str, Distribution("Leap", packages.SUSE, tag), packages.SUSE
        )
        self.database = database
        self.ran: list[list[str]] = []
        # Packages the package manager cannot install.
        self.refuse: set[str] = set()
        self.no_source: set[str | None] = set()
        self.built_for: list[str | None] = []

    def installed(self, package: str) -> str | None:
        return self.database.get(package)

    def brltty_version(self) -> str | None:
        return self.database.get("brltty")

    def build(self, work: Path, brltty: str | None) -> None:
        self.built_for.append(brltty)
        if brltty in self.no_source:
            raise SetupError("no source")
        files = work / "packages"
        for name in (ADDIN, *([DRIVER] if brltty else [])):
            (files / f"{name}-0.7.0-1.local.x86_64.rpm").touch()

    def run(self, command: Sequence[str], _translate: object, _done: object = ()) -> None:
        self.ran.append([part.rpartition("/")[2] for part in command])
        if any(part.rpartition("/")[2].startswith(tuple(self.refuse)) for part in command):
            raise SetupError("failed")
        for name in (Path(part).name for part in command[command.index("install") + 1 :]):
            if name.startswith("--"):
                continue
            own = next((own for own in (ADDIN, DRIVER) if name.startswith(own)), None)
            self.database[own or name] = "0.7.0" if own else "6.9.1"


class PackagesTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.payload = Path(temporary.name) / "payload"
        self.work = Path(temporary.name) / "cache"
        for name in (ADDIN, DRIVER):
            path = self.payload / f"packages/leap16.1/{name}-0.7.0-1.leap16.1.x86_64.rpm"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        for patcher in (
            mock.patch.object(packages.platform, "machine", return_value="x86_64"),
            mock.patch.object(packages, "output", return_value="libc.so.6\nbrltty = 6.9.1\n"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def add(self, computer: Computer, *features: Feature) -> bool:
        def look() -> list[Feature]:
            return [
                Feature(
                    feature.name,
                    tuple(
                        part
                        for part in feature.missing
                        if packages.SUSE.parts.get(part, packages.OWN_PACKAGES.get(part))
                        not in computer.database
                    ),
                )
                for feature in features
            ]

        with (
            mock.patch.object(packages, "as_administrator", computer.run),
            mock.patch.object(packages, "authorize"),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return computer.add(features, look)

    def computer(self, tag: str = "leap16.1", **database: str) -> Computer:
        return Computer(self.payload, self.work, tag, database)

    def test_ready_made_packages(self) -> None:
        computer = self.computer(brltty="6.9.1")
        self.assertTrue(self.add(computer, OUTGOING, BRAILLE))
        zypper = ["zypper", "-q", "--no-color", "install"]
        own = [*zypper, "--allow-unsigned-rpm"]
        self.assertEqual(
            [
                [*zypper, "freerdp"],
                [*own, "silkthread-freerdp-0.7.0-1.leap16.1.x86_64.rpm"],
                [*own, "silkthread-brltty-0.7.0-1.leap16.1.x86_64.rpm"],
            ],
            computer.ran,
        )
        self.assertFalse(self.work.exists())

    def test_another_brltty_gets_a_driver_built_for_it(self) -> None:
        computer = self.computer(brltty="7.0")
        self.add(computer, BRAILLE)
        self.assertEqual(["7.0"], computer.built_for)
        self.assertEqual(["silkthread-brltty-0.7.0-1.local.x86_64.rpm"], computer.ran[0][-1:])

    def test_another_release_builds_the_add_in_without_brltty(self) -> None:
        computer = self.computer("leap16.2", brltty="6.9.1", freerdp="3.34.1")
        self.add(computer, Feature("outgoing", (capabilities.ADDIN_PART,)))
        self.assertEqual([None], computer.built_for)

    def test_a_failed_step_ends_only_its_function(self) -> None:
        computer = self.computer(brltty="6.9.1")
        computer.refuse = {"freerdp"}
        self.assertFalse(self.add(computer, OUTGOING, BRAILLE))
        self.assertEqual({"brltty": "6.9.1", DRIVER: "0.7.0"}, computer.database)

    def test_the_add_in_does_not_need_the_source_of_brltty(self) -> None:
        computer = self.computer("leap16.2", brltty="7.0", freerdp="3.34.1")
        computer.no_source = {"7.0"}
        self.assertFalse(self.add(computer, BRAILLE, OUTGOING))
        self.assertEqual("0.7.0", computer.database[ADDIN])
        self.assertNotIn(DRIVER, computer.database)

    def test_a_refused_package_stays_for_the_shown_command(self) -> None:
        computer = self.computer(freerdp="3.34.1")
        computer.refuse = {ADDIN}
        self.assertFalse(self.add(computer, OUTGOING))
        self.assertEqual(1, len(list(self.work.glob(f"{ADDIN}/packages/*.rpm"))))

    def test_the_packages_are_named_before_the_password(self) -> None:
        computer = self.computer("leap16.2", brltty="7.0")
        self.assertEqual(
            ["freerdp", *computer.missing_tools(), ADDIN, DRIVER],
            computer.names([OUTGOING], [DRIVER]),
        )

    def test_the_status_of_a_step_counts(self) -> None:
        with (
            mock.patch.object(packages.subprocess, "run") as run,
            mock.patch.object(packages.shutil, "which", return_value="/usr/bin/sudo"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.return_value.returncode = 1
            with self.assertRaisesRegex(SetupError, "sudo dnf install xrdp"):
                packages.as_administrator(["dnf", "install", "xrdp"], str)
            with self.assertRaisesRegex(SetupError, "administrator rights"):
                packages.authorize(["xrdp"], str)
            run.return_value.returncode = 102
            packages.as_administrator(["zypper", "install", "xrdp"], str, packages.SUSE.done)

    def test_functions_the_system_cannot_have(self) -> None:
        speech = Feature("speech", (capabilities.SPEECH_DISPATCHER_PART, capabilities.XRDP_PART))
        computer = self.computer(**{"speech-dispatcher": "0.11.5"})
        computer.family = packages.RHEL
        self.assertEqual(2, len(computer.obstacles(speech)))
        self.assertEqual([], computer.obstacles(OUTGOING))
        computer = self.computer()
        computer.family = packages.DEBIAN
        with mock.patch.object(packages, "output", return_value=None):
            [reason] = computer.obstacles(OUTGOING)
        self.assertIn("freerdp3-x11", reason)
        self.assertIn("sudo apt update", reason)

    def test_an_update_takes_the_own_packages_along(self) -> None:
        computer = self.computer(**{ADDIN: "0.6.9", "freerdp": "3.34.1"})
        self.add(computer)
        self.assertEqual({ADDIN: "0.7.0", "freerdp": "3.34.1"}, computer.database)
        self.add(computer)
        self.assertEqual(1, len(computer.ran))

    def fetch(self, version: str, *answers: tuple[bytes, int]) -> str:
        """The refusal after a server gave these contents and lengths."""
        self.work.mkdir(exist_ok=True)
        sources = []
        for content, length in answers:
            source = mock.MagicMock()
            source.__enter__.return_value = source
            source.read.side_effect = [content, b""]
            source.headers = {"Content-Length": str(length)}
            sources.append(source)
        computer = self.computer()
        computer.family = packages.DEBIAN
        with (
            mock.patch.object(packages.urllib.request, "urlopen", side_effect=sources),
            contextlib.redirect_stdout(io.StringIO()),
            self.assertRaises(SetupError) as refusal,
        ):
            computer.fetch_brltty(self.work, version)
        self.assertEqual([], list(self.work.iterdir()))
        return str(refusal.exception)

    def test_brltty_source(self) -> None:
        self.assertIn("no checksum", self.fetch("99.0"))
        self.assertIn("not the file", self.fetch("6.9.1", (b"other", 5)))
        # The first download stops early; the second one is complete.
        self.assertIn("not the file", self.fetch("6.9.1", (b"oth", 5), (b"other", 5)))
        incomplete = self.fetch("6.9.1", *[(b"oth", 5)] * packages.DOWNLOAD_ATTEMPTS)
        self.assertIn("incomplete", incomplete)
        self.assertIn("\n  sudo apt update", incomplete)


if __name__ == "__main__":
    unittest.main()
