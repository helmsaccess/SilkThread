# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Adds what a function needs with the distribution's package manager.

Missing packages of the distribution come from its repositories.  SilkThread's own two
packages are in the installer for the systems they were built on; elsewhere they are built
here from the source in the installer.  Every command that needs administrator rights is
shown and started with sudo in the terminal; the package manager asks before it changes
anything.  A package manager is what keeps the BRLTTY driver with the version of BRLTTY it
was built for, so nothing is copied into system directories without one.
"""

from __future__ import annotations

import contextlib
import hashlib
import platform
import re
import shlex
import shutil
import subprocess
import sys
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import build_packages
import capabilities
from capabilities import N_, Feature, System

ADDIN = "silkthread-freerdp"
DRIVER = "silkthread-brltty"
OWN_PACKAGES = {capabilities.ADDIN_PART: ADDIN, capabilities.DRIVER_PART: DRIVER}
# The add-in of Orca Remote; silkthread-freerdp replaces it.
FORMER_PACKAGE = "orca-remote-freerdp"
DOWNLOAD_ATTEMPTS = 3
BRLTTY_SOURCE = "https://brltty.app/archive/brltty-{version}.tar.xz"
# The versions this release was tested with. The sums are those of the archives in openSUSE's
# signed source package (6.9.1) and of BRLTTY's own archive, compared with Debian's (6.7).
BRLTTY_SHA256 = {
    "6.7": "ea5594acf307b58d2ecdc6423f762d7881e30d91d396f71a2adbf9440a27ac58",
    "6.9.1": "cf4619ce1471690e4ecc5544ee6289cef6c5bdf5855a1ac8dcc63f5beedf108d",
}


@dataclass(frozen=True)
class Family:
    """Distributions with the same package manager and package names."""

    format: str
    install: tuple[str, ...]
    install_files: tuple[str, ...]
    remove: tuple[str, ...]
    # Missing part -> package.
    parts: Mapping[str, str]
    build_tools: tuple[str, ...]
    # Missing part -> why the package manager cannot install it.
    elsewhere: Mapping[str, str] = field(default_factory=dict)
    # What to do first if the build tools are not found.
    build_hint: str = ""
    # Whether the packages need BRLTTY's source for the driver headers.
    needs_source: bool = False
    # How to make the package manager provide that source: a sentence and commands for it.
    source_hint: str = ""
    source_commands: tuple[str, ...] = ()
    # Asks for a package without administrator rights and at once; fails if it is unknown.
    query: tuple[str, ...] = ()
    # The command that brings the package lists up to date.
    refresh: str = ""
    # Whether installing a service switches it on.
    starts_services: bool = False
    # Exit statuses besides 0 after which the packages are installed.
    done: tuple[int, ...] = ()


SUSE = Family(
    "rpm",
    ("zypper", "-q", "--no-color", "install"),
    ("zypper", "-q", "--no-color", "install", "--allow-unsigned-rpm"),
    ("zypper", "-q", "--no-color", "remove"),
    {
        capabilities.SPEECH_DISPATCHER_PART: "speech-dispatcher",
        capabilities.XRDP_PART: "xrdp",
        capabilities.BRLTTY_PART: "brltty",
        capabilities.BRLAPI_PART: "python3-brlapi",
        capabilities.SCREEN_DRIVER_PART: "brltty-driver-at-spi2",
        capabilities.FREERDP_PART: "freerdp",
    },
    ("gcc", "make", "meson", "tcl", "rpm-build", "freerdp-devel", "winpr-devel"),
    needs_source=True,
    source_hint=N_("Update the system, so that BRLTTY and its source fit together."),
    # A restart is needed (102, 103), a repository was left out (106), a script failed (107).
    done=(102, 103, 106, 107),
)
FEDORA = Family(
    "rpm",
    ("dnf", "-q", "--setopt=color=never", "install"),
    ("dnf", "-q", "--setopt=color=never", "install"),
    ("dnf", "-q", "--setopt=color=never", "remove"),
    {**SUSE.parts, capabilities.SCREEN_DRIVER_PART: "brltty-at-spi2"},
    ("gcc", "meson", "rpm-build", "freerdp-devel", "libwinpr-devel", "brlapi-devel"),
)
RHEL = replace(
    FEDORA,
    # Its dnf 4 with -q would not show what it is about to install.
    install=("dnf", "--setopt=color=never", "install"),
    install_files=("dnf", "--setopt=color=never", "install"),
    remove=("dnf", "--setopt=color=never", "remove"),
    elsewhere={
        capabilities.XRDP_PART: N_(
            "This system has no package of xrdp, so other computers cannot connect to it. "
            "Connecting from this computer to others works."
        )
    },
    build_hint=N_(
        "Meson and the development files are in the repository CRB. If it is off, switch it on "
        "first: sudo dnf config-manager --set-enabled crb"
    ),
)
# With -q apt-get shows no progress bar.
DEBIAN = Family(
    "deb",
    ("apt-get", "-q", "install"),
    ("apt-get", "-q", "install"),
    ("apt-get", "-q", "remove"),
    {
        **SUSE.parts,
        capabilities.SCREEN_DRIVER_PART: "brltty-x11",
        capabilities.FREERDP_PART: "freerdp3-x11",
    },
    (
        *("build-essential", "debhelper", "meson", "pkgconf", "tcl", "zlib1g-dev"),
        *("freerdp3-dev", "libwinpr3-dev"),
    ),
    needs_source=True,
    source_hint=N_("These commands make the package manager provide the source:"),
    source_commands=(
        "sudo sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/*.sources",
        "sudo apt update",
    ),
    query=("apt-cache", "show"),
    refresh="sudo apt update",
    starts_services=True,
)
ARCH = Family(
    "arch",
    ("pacman", "-S", "--needed", "--noprogressbar", "--color=never"),
    ("pacman", "-U", "--noprogressbar", "--color=never"),
    ("pacman", "-R", "--noprogressbar", "--color=never"),
    {
        **SUSE.parts,
        capabilities.BRLAPI_PART: "python-brltty",
        capabilities.SCREEN_DRIVER_PART: "brltty",
    },
    ("base-devel", "meson"),
    {
        capabilities.XRDP_PART: N_(
            "Arch Linux has xrdp only in the AUR. Build and install the AUR packages xrdp and "
            "xorgxrdp, then run this installer again."
        )
    },
    query=("pacman", "-Si"),
    refresh="sudo pacman -Syu",
)
# Names in ID and ID_LIKE of os-release.
FAMILIES = {
    "suse": SUSE,
    "rhel": RHEL,
    "fedora": FEDORA,
    "debian": DEBIAN,
    "ubuntu": DEBIAN,
    "arch": ARCH,
}


@dataclass(frozen=True)
class Distribution:
    name: str
    family: Family | None
    # The directory of its packages in the installer.
    tag: str

    @classmethod
    def read(cls, path: Path = Path("/etc/os-release")) -> Distribution:
        values = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.partition("=")
            if separator:
                values[key] = "".join(shlex.split(value))
        identity = values.get("ID", "")
        names = [identity, *values.get("ID_LIKE", "").split()]
        family = next((FAMILIES[name] for name in names if name in FAMILIES), None)
        tags = {
            "opensuse-leap": f"leap{values.get('VERSION_ID', '')}",
            "opensuse-tumbleweed": "tumbleweed",
        }
        return cls(values.get("PRETTY_NAME", identity), family, tags.get(identity, ""))


class SetupError(Exception):
    """Why a package was not installed, as a sentence for the user."""


def output(command: Sequence[str]) -> str | None:
    """What a query prints, or None if it fails."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60, check=False)
    except FileNotFoundError:
        return None
    return result.stdout if result.returncode == 0 else None


def authorize(names: Sequence[str], _: Callable[[str], str]) -> None:
    """Says what follows and has sudo ask for the password once, before the first step."""
    if shutil.which("sudo") is None:
        raise SetupError(
            _(
                "sudo is not installed. ~/.local/bin/silkthread-setup --check prints the commands. "
                "Run them as administrator, then this installer again."
            )
        )
    print(
        "\n"
        + _("The installer now installs these packages: {packages}").format(
            packages=", ".join(names)
        )
        + "\n"
        + _(
            "This needs administrator rights, so sudo may ask for a password. Each command is "
            "shown before it runs."
        ),
        flush=True,
    )
    # Not "sudo -v": it asks for a password even if the commands themselves need none.
    if subprocess.run(["sudo", "true"], check=False).returncode:
        raise SetupError(
            _("sudo gave no administrator rights; the reason is above. No packages were installed.")
        )


def as_administrator(
    command: Sequence[str], _: Callable[[str], str], done: Sequence[int] = ()
) -> None:
    """Runs one shown command as root."""
    print("\n" + _("This command runs with administrator rights:"))
    print("  sudo " + shlex.join(command) + "\n", flush=True)
    status = subprocess.run(["sudo", *command], check=False).returncode
    if status not in (0, *done):
        raise SetupError(
            _("This step failed; the reason is above: {command}").format(
                command="sudo " + shlex.join(command)
            )
        )


def ask(question: str, _: Callable[[str], str]) -> bool:
    # Translators: The letter for "yes" in the questions of the installer.
    yes = _("y")
    # Translators: The letter for "no" in the questions of the installer.
    no = _("n")
    choice = _("[{yes}/{no}, Enter means {no}]").format(yes=yes, no=no)
    while True:
        answer = input(f"{question} {choice} ").strip().lower()
        if answer[:1] in (yes, "y"):
            return True
        if answer[:1] in (no, ""):
            return False


class Packages:
    def __init__(
        self,
        payload: Path,
        work: Path,
        version: str,
        translate: Callable[[str], str],
        distribution: Distribution,
        family: Family,
    ) -> None:
        self.payload = payload
        # Kept if a command fails: what is printed can be run by hand.
        self.work = work
        self.version = build_packages.package_version(version)
        self._ = translate
        self.distribution = distribution
        self.family = family

    def installed(self, package: str) -> str | None:
        """The version of an installed package, without the release."""
        if self.family.format == "rpm":
            return output(["rpm", "-q", "--qf", "%{VERSION}", package])
        if self.family.format == "arch":
            _name, _separator, version = (output(["pacman", "-Q", package]) or "").partition(" ")
            return version.partition("-")[0] or None
        found = output(["dpkg-query", "-W", "-f", "${db:Status-Status} ${Version}", package])
        state, _separator, version = (found or "").partition(" ")
        return version.partition("-")[0] if state == "installed" else None

    def own(self) -> dict[str, str]:
        """SilkThread's packages on this computer and their versions."""
        found = {name: self.installed(name) for name in (ADDIN, DRIVER)}
        return {name: version for name, version in found.items() if version is not None}

    def distribution_packages(self, missing: Iterable[str]) -> list[str]:
        known = self.family.parts
        return list(dict.fromkeys(known[part] for part in missing if part in known))

    def obstacles(self, feature: Feature) -> list[str]:
        """Why the package manager cannot provide a function here, as sentences."""
        _ = self._
        reasons = [
            _(text) for part, text in self.family.elsewhere.items() if part in feature.missing
        ]
        speech = capabilities.SPEECH_DISPATCHER_PART
        if speech in feature.missing and self.installed(self.family.parts[speech]):
            reasons.append(_("The Speech Dispatcher of this system is older than 0.12."))
        if reasons or not self.family.query:
            return reasons
        names = self.distribution_packages(feature.missing)
        unknown = [name for name in names if output([*self.family.query, name]) is None]
        if unknown:
            reasons.append(
                _(
                    "The package lists of this system do not have: {packages}. If the lists are "
                    "not up to date, run this command, then this installer again:"
                ).format(packages=", ".join(unknown))
                + f"\n  {self.family.refresh}"
            )
        return reasons

    def ready_made(self, name: str, brltty: str | None) -> Path | None:
        """The package in the installer, if it is for this system and its BRLTTY."""
        directory = self.payload / "packages" / self.distribution.tag
        if not self.distribution.tag or not directory.is_dir():
            return None
        path = next(directory.glob(f"{name}-*.{platform.machine()}.rpm"), None)
        if path is None or name != DRIVER or brltty is None:
            return path
        requires = output(["rpm", "-qp", "--requires", str(path)]) or ""
        return path if f"brltty = {brltty}" in requires.splitlines() else None

    def missing_tools(self) -> list[str]:
        return [name for name in self.family.build_tools if self.installed(name) is None]

    def brltty_version(self) -> str | None:
        # Debian and Ubuntu add to it, such as 6.9.1+repack.
        match = re.match(r"\d+(?:\.\d+)+", self.installed("brltty") or "")
        return match[0] if match else None

    def to_build(self, feature: Feature) -> list[str]:
        """SilkThread's packages for a function that have to be built here."""
        brltty = self.brltty_version()
        own = [OWN_PACKAGES[part] for part in feature.missing if part in OWN_PACKAGES]
        return [name for name in own if self.ready_made(name, brltty) is None]

    def describe(self, feature: Feature) -> None:
        """Says what adding a function installs."""
        _ = self._
        own = [OWN_PACKAGES[part] for part in feature.missing if part in OWN_PACKAGES]
        names = [*self.distribution_packages(feature.missing), *own]
        print(_("Packages: {packages}").format(packages=", ".join(names)))
        build = self.to_build(feature)
        if build:
            print(_("{packages} is built on this computer.").format(packages=", ".join(build)))
            tools = self.missing_tools()
            if tools:
                print(_("Packages for building: {packages}").format(packages=", ".join(tools)))

    def commands(self, features: Sequence[Feature]) -> list[list[str]]:
        """What the missing parts need from the distribution, to be shown."""
        commands = []
        names = self.distribution_packages(part for f in features for part in f.missing)
        if names:
            commands.append([*self.family.install, *names])
        tools = self.missing_tools()
        if tools and any(self.to_build(feature) for feature in features):
            commands.append([*self.family.install, *tools])
        return commands

    def names(self, features: Sequence[Feature], outdated: Sequence[str]) -> list[str]:
        """All packages that adding these functions and updating SilkThread's own ones installs."""
        parts = [part for feature in features for part in feature.missing]
        own = [OWN_PACKAGES[part] for part in parts if part in OWN_PACKAGES]
        tools = self.missing_tools() if any(self.to_build(f) for f in features) else []
        return list(dict.fromkeys([*self.distribution_packages(parts), *tools, *own, *outdated]))

    def add(self, features: Sequence[Feature], look: Callable[[], list[Feature]]) -> bool:
        """Adds what these functions lack, one after the other, and updates SilkThread's packages.

        ``look`` examines the computer again.  A step that fails ends only its function.
        """
        outdated = [name for name, version in self.own().items() if version != self.version]
        if not features and not outdated:
            return True
        authorize(self.names(features, outdated), self._)
        tried: set[str] = set()
        complete = True
        for feature in features:
            try:
                self.add_function(feature.name, look, tried)
            except SetupError as error:
                print(f"\n{error}", file=sys.stderr, flush=True)
                complete = False
        for name in outdated:
            if name not in tried:
                try:
                    self.add_own(name)
                except SetupError as error:
                    print(f"\n{error}", file=sys.stderr, flush=True)
                    complete = False
        return complete

    def add_function(self, name: str, look: Callable[[], list[Feature]], tried: set[str]) -> None:
        def missing() -> tuple[str, ...]:
            return next((feature.missing for feature in look() if feature.name == name), ())

        parts = missing()
        names = self.distribution_packages(parts)
        if names:
            as_administrator([*self.family.install, *names], self._, self.family.done)
            parts = missing()
        others = [self._(part) for part in parts if part not in OWN_PACKAGES]
        if others:
            raise SetupError(self._("Still missing: {parts}").format(parts=", ".join(others)))
        for part in parts:
            tried.add(OWN_PACKAGES[part])
            self.add_own(OWN_PACKAGES[part])

    def add_own(self, name: str) -> None:
        _ = self._
        brltty = self.brltty_version() if name == DRIVER else None
        # Kept if a command fails: what is printed can be run by hand.
        work = self.work / name
        shutil.rmtree(work, ignore_errors=True)
        files = work / "packages"
        files.mkdir(parents=True)
        path = self.ready_made(name, brltty)
        if path is not None:
            shutil.copyfile(path, files / path.name)
        else:
            self.build(work, brltty)
        if name == ADDIN and self.installed(FORMER_PACKAGE):
            print(
                _("silkthread-freerdp replaces the package {package} of Orca Remote.").format(
                    package=FORMER_PACKAGE
                )
            )
        if self.family.format == "rpm":
            print(_("SilkThread's package is not signed; the package manager may point that out."))
        chosen = [str(path) for path in sorted(files.glob(f"{name}*"))]
        as_administrator([*self.family.install_files, *chosen], _, self.family.done)
        if self.installed(name) != self.version:
            raise SetupError(_("Still missing: {parts}").format(parts=name))
        shutil.rmtree(work)
        remove_empty(self.work)

    def build(self, work: Path, brltty: str | None) -> None:
        _ = self._
        print(
            "\n"
            + _(
                "The installer has no ready-made {package} that fits this system, so it builds "
                "one here."
            ).format(package=work.name)
        )
        tools = self.missing_tools()
        if tools:
            print(_("This needs a compiler and other tools."))
            if self.family.build_hint:
                print(_(self.family.build_hint))
            as_administrator([*self.family.install, *tools], _, self.family.done)
            tools = self.missing_tools()
        if tools:
            raise SetupError(
                _(
                    "These packages are needed for building and are not installed: {packages}."
                ).format(packages=", ".join(tools))
            )
        command = [sys.executable, "-B", str(self.payload / "native/build_packages.py")]
        command += [self.family.format, "--output", str(work / "packages")]
        if brltty is not None:
            command += ["--brltty-version", brltty]
            if self.family.needs_source:
                command += ["--brltty-source", str(self.brltty_source(work, brltty))]
        directory, log = work / "build", work / "build.log"
        directory.mkdir()
        print(_("Building; this takes a minute or two."), flush=True)
        with log.open("w", encoding="utf-8") as stream:
            result = subprocess.run(
                [*command, "--work", str(directory)],
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                check=False,
            )
        if result.returncode:
            raise SetupError(
                _("Building failed. The reason is at the end of {log}.").format(log=log)
            )

    def brltty_source(self, work: Path, version: str) -> Path:
        """The source of the installed BRLTTY, for the driver headers its packages lack."""
        _ = self._
        print(
            _("The driver for BRLTTY needs the source of BRLTTY {version}.").format(version=version)
        )
        if self.family.format == "rpm":
            with contextlib.suppress(SetupError):
                as_administrator(
                    [
                        *("zypper", "-q", "--no-color", "--plus-content", "source"),
                        *("source-install", "--no-build-deps", "brltty"),
                    ],
                    _,
                )
            source = Path(f"/usr/src/packages/SOURCES/brltty-{version}.tar.xz")
            if source.is_file():
                return source
        else:
            directory = work / "source"
            directory.mkdir()
            package = output(["dpkg-query", "-W", "-f", "${source:Version}", "brltty"])
            # Fails if the source packages are not switched on, as on a new system.
            subprocess.run(
                ["apt-get", "-q", "source", f"brltty={package}"],
                cwd=directory,
                capture_output=True,
                check=False,
            )
            unpacked = next(directory.glob("brltty-*/"), None)
            if unpacked is not None:
                return unpacked
        return self.fetch_brltty(work, version)

    def fetch_brltty(self, work: Path, version: str) -> Path:
        """BRLTTY's own archive, if this release knows what is in it."""
        _ = self._
        print(_("The package manager does not provide this source at present."))
        by_package_manager = "\n".join(
            (
                _(self.family.source_hint),
                *(f"  {command}" for command in self.family.source_commands),
            )
        )
        if version not in BRLTTY_SHA256:
            raise SetupError(
                _(
                    "This installer has no checksum for BRLTTY {version} and does not use "
                    "unchecked source."
                ).format(version=version)
                + f"\n{by_package_manager}"
            )
        address = BRLTTY_SOURCE.format(version=version)
        print(
            _("Fetching and checking {address}; this can take some minutes.").format(
                address=address
            ),
            flush=True,
        )
        target = work / address.rpartition("/")[2]
        for _attempt in range(DOWNLOAD_ATTEMPTS):
            problem = self.download(address, target)
            if problem is None:
                break
        else:
            target.unlink(missing_ok=True)
            raise SetupError(
                _("{address} could not be fetched: {reason}").format(
                    address=address, reason=problem
                )
                + "\n"
                + _("Try again later, or let the package manager provide the source.")
                + f"\n{by_package_manager}"
            )
        if hashlib.sha256(target.read_bytes()).hexdigest() != BRLTTY_SHA256[version]:
            target.unlink()
            raise SetupError(
                _("{address} is not the file this installer knows; it was deleted.").format(
                    address=address
                )
            )
        return target

    def download(self, address: str, target: Path) -> str | None:
        """Returns what went wrong; a server that stops early is not an error for urllib."""
        try:
            with urllib.request.urlopen(address, timeout=60) as source, target.open("wb") as copy:
                shutil.copyfileobj(source, copy)
                expected = source.headers.get("Content-Length")
        except OSError as error:
            return str(error)
        if expected is not None and target.stat().st_size != int(expected):
            return self._("the download is incomplete")
        return None

    def remove(self, interactive: bool) -> None:
        """Offers to remove SilkThread's packages, or says how."""
        _ = self._
        shutil.rmtree(self.work, ignore_errors=True)
        names = list(self.own())
        if not names:
            return
        command = [*self.family.remove, *names]
        if interactive and ask(
            _("Remove the packages {packages} for all users too?").format(
                packages=", ".join(names)
            ),
            _,
        ):
            as_administrator(command, _, self.family.done)
            if not self.own():
                return
        print(_("These packages of SilkThread are still installed. This command removes them:"))
        print("  sudo " + shlex.join(command))


def remove_empty(*directories: Path) -> None:
    """Removes those directories in which nothing is left."""
    for directory in directories:
        with contextlib.suppress(OSError):
            directory.rmdir()


def incomplete(system: System) -> list[Feature]:
    return [feature for feature in capabilities.features(system) if feature.missing]
