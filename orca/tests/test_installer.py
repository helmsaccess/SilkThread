# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Installation, update and removal in a home directory of its own, with stand-ins for Orca."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from silkthread_installer import install, packages, profiles
from tests import PACKAGE

# Like Orca's own start script; it writes down what it is asked for.
LAUNCHER = """#!{python}
import os
import sys
sys.path.insert(1, "{modules}")
from orca import orca_platform
if sys.argv[1] == "--version":
    print(f"Orca version {{orca_platform.version}} (rev 1234), AT-SPI2 version: 2.60.0")
else:
    with open("{log}", "a") as log:
        print("{name}", *sys.argv[1:], file=log)
        bus = os.environ.get("DBUS_SESSION_BUS_ADDRESS")
        if bus:
            print(bus, os.environ.get("XDG_RUNTIME_DIR"), file=log)
    if {saves}:
        open("{modules}/approved", "w").close()
    sys.exit({status})
"""

LOADER = """
import os
from pathlib import Path
from types import SimpleNamespace
from orca import orca_platform

def get_loader():
    return SimpleNamespace(discover_user_extensions=discover)

def discover(directory):
    # An Orca with settings of its own finds them only with its schemas.
    datadir = getattr(orca_platform, "datadir", None)
    schemas = os.environ.get("GSETTINGS_SCHEMA_DIR")
    readable = schemas == (datadir and f"{datadir}/glib-2.0/schemas")
    approved = Path(__file__).parents[1] / "approved"
    return [
        SimpleNamespace(
            filename=path.name,
            file_hash="1",
            approved_hash="1" if readable and approved.exists() else None,
        )
        for path in Path(directory).iterdir()
    ]
"""


class InstallerTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.home = self.root / "home"
        self.log = self.root / "log"
        self.log.touch()
        self.installer = self.root / "SilkThread-Orca-0.7.0.run"
        self.installer.write_text("# the installer\n")
        self.system = self.root / "etc"
        self.system.mkdir()
        self.system_configuration = self.system / "speechd.conf"
        self.system_configuration.write_text("# AddModule is not used\n")
        # The computer the tests run on does not matter.
        unknown = install.Distribution("Example Linux", None, "")
        environment = {"HOME": str(self.home), "PATH": str(self.root / "bin")}
        for patcher in (
            mock.patch.dict(os.environ, environment, clear=True),
            mock.patch.object(install, "PAYLOAD", PACKAGE.parent),
            mock.patch.object(install, "SYSTEM_CONFIGURATION", self.system),
            mock.patch.object(install, "RUNTIME_DIRECTORIES", self.root / "run"),
            mock.patch.object(install, "restore_profiles", return_value=True),
            mock.patch.object(install.Distribution, "read", return_value=unknown),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.add_orca("orca")
        self.extension = self.home / ".local/share/orca/extensions/silkthread"
        self.starter = self.home / ".local/libexec/speech-dispatcher-modules/sd_silkthread"
        self.configuration = self.home / ".config/speech-dispatcher/speechd.conf"

    def add_orca(
        self, name: str, version: str = "52.alpha", status: int = 0, saves: bool = True
    ) -> None:
        modules = self.root / f"modules-{name}/orca"
        modules.mkdir(parents=True, exist_ok=True)
        (modules / "__init__.py").touch()
        platform = f"version = {version!r}\npackage = {name!r}\n"
        if name != "orca":
            platform += f"application_id = 'org.example.{name}'\ndatadir = '/opt/{name}/share'\n"
        (modules / "orca_platform.py").write_text(platform)
        (modules / "extension_loader.py").write_text(LOADER)
        (modules.parent / "approved").unlink(missing_ok=True)
        launcher = self.root / "bin" / name
        launcher.parent.mkdir(exist_ok=True)
        launcher.write_text(
            LAUNCHER.format(
                python=sys.executable,
                modules=modules.parent,
                log=self.log,
                name=name,
                status=status,
                saves=saves,
            )
        )
        launcher.chmod(0o755)

    def run_installer(self, *arguments: str) -> tuple[int, str]:
        output = io.StringIO()
        with (
            mock.patch.object(sys, "argv", ["installer", *arguments]),
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(output),
        ):
            return install.main("0.7.0", self.installer), output.getvalue()

    def installed(self) -> set[Path]:
        return {path for path in self.home.rglob("*") if not path.is_dir()}

    def test_install_update_and_removal(self) -> None:
        code, said = self.run_installer()
        self.assertEqual(0, code, said)
        self.assertIn("Outgoing sessions (from this computer to another): ", said)
        setup = self.home / ".local/bin/silkthread-setup"
        self.assertEqual("# the installer\n", setup.read_text())
        self.assertTrue((self.extension / "_backend/silkthread_core/wire.py").is_file())
        # The system finds modules on its own: no configuration is needed.
        self.assertFalse(self.configuration.exists())
        first = self.installed()
        (self.extension / "removed_in_the_update.py").touch()
        self.assertEqual(0, self.run_installer()[0])
        self.assertEqual(first, self.installed())
        self.assertEqual(0, self.run_installer("--uninstall")[0])
        self.assertEqual(set(), self.installed())
        self.assertEqual(
            ["orca --approve-extension silkthread"] * 2 + ["orca --revoke-extension silkthread"],
            self.log.read_text().splitlines(),
        )
        self.assertEqual(
            (0, "SilkThread is not installed for this user.\n"), self.run_installer("--uninstall")
        )

    def test_the_starter_runs_the_module_of_the_installed_extension(self) -> None:
        self.run_installer()
        result = subprocess.run(
            [self.starter], input="QUIT\n", capture_output=True, text=True, timeout=30, check=False
        )
        # The module answers: Speech Dispatcher has to initialise it first.
        self.assertEqual("399 INIT REQUIRED\n", result.stdout, result.stderr)

    def test_the_check_changes_nothing(self) -> None:
        code, said = self.run_installer("--check")
        self.assertEqual(0, code, said)
        self.assertIn("SilkThread 0.7.0 can be installed.", said)
        self.assertIn("does not know the package names of Example Linux", said)
        self.assertFalse(self.home.exists())

    def test_the_check_names_what_is_installed(self) -> None:
        self.installer.write_text("#!/bin/sh\necho SilkThread 0.6.0\n")
        self.run_installer()
        distribution = install.Distribution("Leap", packages.SUSE, "leap16.1")
        with (
            mock.patch.object(install.Distribution, "read", return_value=distribution),
            mock.patch.object(
                packages.Packages, "own", return_value={"silkthread-freerdp": "0.6.0"}
            ),
        ):
            code, said = self.run_installer("--check")
        self.assertEqual(0, code, said)
        self.assertIn("Installed: SilkThread 0.6.0, silkthread-freerdp 0.6.0\n", said)

    def test_the_exit_status_says_whether_everything_wanted_is_there(self) -> None:
        distribution = install.Distribution("Leap", packages.SUSE, "leap16.1")
        for complete in (True, False):
            with (
                self.subTest(complete),
                mock.patch.object(install.Distribution, "read", return_value=distribution),
                mock.patch.object(sys.stdin, "isatty", return_value=True),
                mock.patch.object(install, "set_up", return_value=complete),
            ):
                code, said = self.run_installer()
                self.assertEqual(0 if complete else 1, code)
                self.assertEqual(not complete, "Not everything you chose" in said)

    def test_an_older_orca_is_refused(self) -> None:
        self.add_orca("orca", "51.2")
        code, said = self.run_installer()
        self.assertEqual(1, code)
        self.assertIn("orca is: Orca version 51.2", said)
        self.assertIn("guide.md#orca-52", said)
        self.assertFalse(self.home.exists())

    def test_nothing_is_installed_next_to_orca_remote(self) -> None:
        former = self.extension.with_name("orca_remote_session")
        former.mkdir(parents=True)
        (former / "__init__.py").touch()
        code, said = self.run_installer()
        self.assertEqual(1, code)
        self.assertIn("Remove Orca Remote first", said)
        self.assertIn(f"installed in {former.parent}.", said)
        self.assertEqual([former], list(self.extension.parent.iterdir()))

    def test_compiled_files_left_by_orca_remote_are_no_installation(self) -> None:
        left = self.extension.with_name("orca_remote_session") / "__pycache__/old.cpython-313.pyc"
        left.parent.mkdir(parents=True)
        left.touch()
        code, _said = self.run_installer()
        self.assertEqual(0, code)
        self.assertTrue((self.extension / "__init__.py").exists())
        self.assertTrue(left.exists())

    def test_an_extension_of_other_origin_stays(self) -> None:
        self.extension.mkdir(parents=True)
        (self.extension / "__init__.py").write_text("# own work\n")
        code, said = self.run_installer()
        self.assertEqual(1, code)
        self.assertIn("was not installed by this installer", said)
        self.assertEqual({self.extension / "__init__.py"}, self.installed())

    def test_a_refused_approval_leaves_the_former_version(self) -> None:
        self.run_installer()
        (self.extension / "former.py").touch()
        before = self.installed()
        self.add_orca("orca", status=1)
        code, said = self.run_installer()
        self.assertEqual(1, code)
        self.assertIn("orca did not approve the extension", said)
        self.assertEqual(before, self.installed())
        # The approval follows the files.
        self.assertEqual(
            ["orca --approve-extension silkthread"] * 3, self.log.read_text().splitlines()
        )

    def test_an_approval_that_was_not_saved_is_an_error(self) -> None:
        self.add_orca("orca", saves=False)
        code, said = self.run_installer()
        self.assertEqual(1, code)
        self.assertIn("Run this installer again in a terminal there.", said)
        self.assertEqual(set(), self.installed())
        self.assertEqual(
            ["orca --approve-extension silkthread", "orca --revoke-extension silkthread"],
            self.log.read_text().splitlines(),
        )

    def test_orca_gets_a_session_bus_where_there_is_none(self) -> None:
        runner = self.root / "bin/dbus-run-session"
        runner.write_text(f'#!/bin/sh\necho bus >> "{self.log}"\nshift\nexec "$@"\n')
        runner.chmod(0o755)
        self.assertEqual(0, self.run_installer()[0])
        self.assertEqual(
            ["bus", "orca --approve-extension silkthread"], self.log.read_text().splitlines()
        )

    def test_the_bus_of_the_users_running_session_is_used(self) -> None:
        own = self.root / f"run/{os.getuid()}"
        own.mkdir(parents=True)
        (own / "bus").touch()
        of_root = {
            "XDG_RUNTIME_DIR": "/proc/1",
            "DBUS_SESSION_BUS_ADDRESS": "unix:path=/proc/1/bus",
        }
        for inherited in ({}, of_root):  # as after "su -" and after "su"
            with self.subTest(inherited), mock.patch.dict(os.environ, inherited):
                self.log.write_text("")
                self.assertEqual(0, self.run_installer()[0])
                self.assertEqual(
                    ["orca --approve-extension silkthread", f"unix:path={own}/bus {own}"],
                    self.log.read_text().splitlines(),
                )

    def test_a_second_orca_is_kept_by_later_updates(self) -> None:
        self.run_installer()
        self.add_orca("other-orca")
        self.assertEqual(0, self.run_installer("--orca", "other-orca")[0])
        other = self.home / ".local/share/other-orca/extensions/silkthread"
        self.assertTrue((other / "__init__.py").is_file())
        self.log.write_text("")
        self.run_installer()
        self.assertEqual(
            ["orca --approve-extension silkthread", "other-orca --approve-extension silkthread"],
            self.log.read_text().splitlines(),
        )
        orca = install.identify("other-orca")
        self.assertEqual("org.example.other-orca", orca.application_id)
        self.assertEqual("/opt/other-orca/share/glib-2.0/schemas", orca.schema_directory)
        # It can be removed although the program is gone.
        (self.root / "bin/other-orca").unlink()
        self.assertEqual(0, self.run_installer("--uninstall")[0])
        self.assertEqual(set(), self.installed())

    def test_the_module_is_listed_where_modules_are_listed(self) -> None:
        included = self.system / "modules.conf"
        included.write_text('AddModule "espeak-ng" "sd_espeak-ng"\n')
        self.system_configuration.write_text('Include "modules.conf"')
        self.run_installer()
        self.run_installer()
        text = self.configuration.read_text()
        self.assertEqual(
            'Include "modules.conf"\n'
            f'# BEGIN silkthread\nAddModule "silkthread" "{self.starter}"\n# END silkthread\n',
            text,
        )
        self.run_installer("--uninstall")
        self.assertFalse(self.configuration.exists())

    def test_the_users_own_configuration_is_kept(self) -> None:
        self.configuration.parent.mkdir(parents=True)
        own = 'AddModule "espeak-ng" "sd_espeak-ng"\n'
        self.configuration.write_text(own)
        self.run_installer()
        self.configuration.write_text(self.configuration.read_text() + "DefaultRate 20\n")
        self.run_installer()
        self.run_installer("--uninstall")
        self.assertEqual(own + "DefaultRate 20\n", self.configuration.read_text())

    def test_the_receipt_is_plain(self) -> None:
        self.run_installer()
        receipt = json.loads((self.home / ".local/state/silkthread/install.json").read_text())
        self.assertEqual({"orcas": {"orca": "orca"}, "created_configuration": None}, receipt)

    def test_versions(self) -> None:
        for output, expected in (
            ("Orca version 52.alpha (rev 8f639dd41), AT-SPI2 version: 2.63.0", True),
            ("Orca version 52.0", True),
            ("Orca SE version 52.alpha", True),
            ("Orca version 53.beta", True),
            ("Orca version 51.2, AT-SPI2 version: 2.63.0", False),
        ):
            with self.subTest(output=output):
                self.assertEqual(expected, install.orca_supported(output))


class _Settings(dict[str, object]):
    def get_string(self, key: str) -> object:
        return self[key]

    set_string = dict.__setitem__

    def reset(self, key: str) -> None:
        del self[key]

    def get_user_value(self, key: str) -> object:
        return types.SimpleNamespace(unpack=lambda: self[key]) if key in self else None


class ProfileTests(unittest.TestCase):
    def test_only_profiles_that_speak_through_silkthread_are_changed(self) -> None:
        stored = {
            "/o/default/speech/": _Settings(synthesizer="silkthread"),
            "/o/default/extensions/silkthread/": _Settings(settings={"fallback": "voxin"}),
            "/o/work/speech/": _Settings(synthesizer="silkthread"),
            "/o/work/extensions/silkthread/": _Settings(),
            "/o/other/speech/": _Settings(synthesizer="espeak-ng"),
        }
        profiles.restore(["default", "work", "other"], "/o/", lambda _name, path: stored[path])
        self.assertEqual({"synthesizer": "voxin"}, stored["/o/default/speech/"])
        self.assertEqual({}, stored["/o/work/speech/"])
        self.assertEqual({"synthesizer": "espeak-ng"}, stored["/o/other/speech/"])


if __name__ == "__main__":
    unittest.main()
