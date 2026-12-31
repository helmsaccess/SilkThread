"""The built packages: contents, the copy of the core and reproducibility."""

from __future__ import annotations

import io
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from build_docs import build as build_docs

from build_native import build_source
from build_nvda import RD_PIPE
from build_nvda import build as build_nvda
from build_orca import build as build_orca
from build_packages import package_version
from buildlib import (
    CORE,
    artifact_version,
    changes,
    checked_version,
    digest,
    git,
    product_version,
    update_channel,
)
from check_release import changelog_problems, tag_problem

PAGES = ("guide", "changelog")


def run(*arguments: str) -> str:
    return subprocess.run(
        [sys.executable, "-I", "-B", *arguments],
        check=True, capture_output=True, text=True, timeout=60,
    ).stdout.strip()


class BuildTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.version = artifact_version()

    def assert_core(self, archive: zipfile.ZipFile, prefix: str) -> None:
        names = {n.removeprefix(prefix) for n in archive.namelist() if n.startswith(prefix)}
        self.assertEqual({p.name for p in CORE.glob("*.py")}, names)
        for path in CORE.glob("*.py"):
            expected = path.read_bytes()
            if path.name == "product.py":
                expected = expected.replace(b'"0.0.0"', f'"{self.version}"'.encode())
            self.assertEqual(expected, archive.read(prefix + path.name), path.name)

    def assert_rd_pipe(self, archive: zipfile.ZipFile) -> None:
        """Both builds of RD Pipe as recorded, with licence and origin."""
        recorded = (RD_PIPE / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        self.assertEqual(2, len(recorded))
        for line in recorded:
            expected, name = line.split()
            data = archive.read(f"dll/{name}")
            self.assertEqual(expected, digest(data), name)
            self.assertEqual(b"MZ", data[:2], name)
        self.assertIn(b"AFFERO", archive.read("dll/AGPL-3.0.txt"))
        self.assertIn(b"github.com/leonardder/rd_pipe-rs", archive.read("dll/README.md"))

    def assert_documents(self, archive: zipfile.ZipFile, prefix: str) -> None:
        """Guide and changelog of this version in both languages, complete in themselves."""
        names = {n.removeprefix(prefix) for n in archive.namelist() if n.startswith(prefix)}
        self.assertEqual({f"{d}/{n}.html" for d in ("en", "de") for n in PAGES}, names)
        for name in names:
            page = archive.read(prefix + name).decode()
            self.assertIn(f'<html lang="{name[:2]}">', page, name)
            self.assertIn(f"<p>SilkThread {self.version}</p>", page, name)
            self.assertEqual(1, page.count("<h1"), name)
            # Neither other files of the repository nor resources from the network.
            self.assertNotRegex(page, r'href="(?!https://|#)|src=|<link', name)

    def test_documentation(self) -> None:
        first = build_docs(self.directory / "a", self.directory / "work-a")
        second = build_docs(self.directory / "b", self.directory / "work-b")
        self.assertEqual(f"SilkThread-documentation-{self.version}.zip", first.name)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as archive:
            self.assert_documents(archive, f"{first.stem}/")

    def test_native_source(self) -> None:
        first, second = (
            build_source(self.directory / name, self.directory / "work") for name in "ab"
        )
        self.assertEqual(f"SilkThread-native-{self.version}.tar.gz", first.name)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        top = first.name.removesuffix(".tar.gz")
        with tarfile.open(first) as archive:
            self.assertLessEqual(
                {f"{top}/{name}" for name in ("LICENSE", "VERSION", "README.md", "meson.build")},
                set(archive.getnames()),
            )

    def test_package_versions_sort_before_the_release(self) -> None:
        self.assertEqual("0.7.0~dev.2+1a2b3c4d", package_version("0.7.0-dev.2+1a2b3c4d"))
        self.assertEqual("0.8.0", package_version("0.8.0"))

    def test_nvda_addon(self) -> None:
        first = build_nvda(self.directory / "a", self.directory / "work-a")
        second = build_nvda(self.directory / "b", self.directory / "work-b")
        self.assertEqual(f"SilkThread-NVDA-{self.version}.nvda-addon", first.name)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        with zipfile.ZipFile(first) as archive:
            self.assert_core(archive, "lib/silkthread_core/")
            manifest = archive.read("manifest.ini").decode()
            self.assertIn(f'version = "{product_version()}"\n', manifest)
            self.assertIn(f'changelog = """{changes("en")}"""\n', manifest)
            self.assertIn(f"\nupdateChannel = {update_channel()}\n", manifest)
            german = archive.read("locale/de/manifest.ini").decode()
            self.assertIn(f'changelog = """{changes("de")}"""\n', german)
            self.assertIn('name = "silkThread"\n', manifest)
            self.assertIn('minimumNVDAVersion = "2026.3.0"\n', manifest)
            names = set(archive.namelist())
            self.assert_rd_pipe(archive)
            self.assert_documents(archive, "doc/")
            self.assertIn('docFileName = "guide.html"\n', manifest)
        self.assertIn("COPYING.txt", names)
        self.assertIn("NOTICE.md", names)
        self.assertIn("installTasks.py", names)
        self.assertIn("locale/de/LC_MESSAGES/nvda.mo", names)
        self.assertFalse([name for name in names if name.endswith((".po", ".pyc"))])

    def test_orca_installer(self) -> None:
        packages = self.directory / "packages"
        name = f"silkthread-freerdp-{package_version(self.version)}-1.leap16.1.x86_64.rpm"
        (packages / "leap16.1").mkdir(parents=True)
        (packages / "leap16.1" / name).write_bytes(b"package")
        first = build_orca(self.directory / "a", self.directory / "work-a", packages)
        second = build_orca(self.directory / "b", self.directory / "work-b", packages)
        self.assertEqual(f"SilkThread-Orca-{self.version}.run", first.name)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        target = self.directory / "unpacked"
        run(str(first), "--extract", str(target))
        with zipfile.ZipFile(io.BytesIO(_zip_of(target))) as archive:
            self.assert_core(archive, "silkthread/_backend/silkthread_core/")
            self.assertIn("silkthread/locale/de/LC_MESSAGES/silkthread.mo", archive.namelist())
            self.assertIn(f"packages/leap16.1/{name}", archive.namelist())
            self.assert_documents(archive, "silkthread/doc/")
            self.assertIn("native/VERSION", archive.namelist())
            self.assertIn("native/build_packages.py", archive.namelist())
            entry = archive.read("silkthread/__init__.py").decode()
        # Orca shows the version it reads from the source.
        self.assertIn(f'    VERSION = "{self.version}"\n', entry)

    def test_packages_of_another_version_are_refused(self) -> None:
        old = self.directory / "packages/tumbleweed/silkthread-freerdp-0.1.0-1.x86_64.rpm"
        old.parent.mkdir(parents=True)
        old.touch()
        with self.assertRaisesRegex(ValueError, "build it again"):
            build_orca(self.directory / "a", self.directory / "work", old.parents[1])

    def test_development_builds_name_their_commit(self) -> None:
        with mock.patch("buildlib.read_version", return_value="0.7.0-dev.2"):
            commit = git("rev-parse", "--short=8", "HEAD")
            self.assertEqual("dev", update_channel())
            self.assertRegex(artifact_version(), rf"^0\.7\.0-dev\.2\+{commit}(\.dirty)?$")
        with mock.patch("buildlib.read_version", return_value="0.8.0"):
            self.assertEqual("0.8.0", artifact_version())
            self.assertEqual("None", update_channel())

    def test_development_versions_are_odd_and_releases_even(self) -> None:
        for version in ("0.7.0-dev.1", "0.8.0", "0.9.0-dev.12", "0.10.0", "1.0.0"):
            self.assertEqual(version, checked_version(version))
        for version in ("0.8.0-dev.1", "0.10.0-dev.1"):
            with self.assertRaisesRegex(ValueError, "odd second number"):
                checked_version(version)
        for version in ("0.7.0", "0.11.0", "1.1.0"):
            with self.assertRaisesRegex(ValueError, "even second number"):
                checked_version(version)

    def test_release_needs_its_own_changelog_section(self) -> None:
        self.assertEqual([], changelog_problems())
        with mock.patch("buildlib.read_version", return_value="99.0.0"):
            with self.assertRaisesRegex(ValueError, "99.0.0"):
                changes("en")
            self.assertTrue(changelog_problems())

    def test_release_tag(self) -> None:
        self.assertIsNone(tag_problem("v0.8.0", "0.8.0"))
        self.assertIsNotNone(tag_problem("v0.8.1", "0.8.0"))
        self.assertIsNotNone(tag_problem("v0.7.0-dev.1", "0.7.0-dev.1"))


def _zip_of(directory: Path) -> bytes:
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for path in directory.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(directory).as_posix())
    return output.getvalue()


if __name__ == "__main__":
    unittest.main()
