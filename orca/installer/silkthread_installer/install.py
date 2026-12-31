# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Install, update and remove SilkThread for Orca in the user's own directories.

Installed are the extension, once for each Orca build it is used with, and a starter for
Speech Dispatcher's module.  A receipt keeps what an update and the removal need to know.
What else a function needs comes from the package manager, if the user agrees; see packages.py.
"""

from __future__ import annotations

import argparse
import contextlib
import gettext
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import capabilities

from .packages import (
    Distribution,
    Packages,
    SetupError,
    ask,
    incomplete,
    output,
    remove_empty,
)

NAME = "silkthread"
SETUP = "~/.local/bin/silkthread-setup"
MINIMUM_ORCA = 52
DEFAULT_PROGRAM = "orca"
DEFAULT_APPLICATION_ID = "org.gnome.Orca"
# The two extensions of Orca Remote, which use the same speech and session.
FORMER_EXTENSIONS = ("orca_remote_control", "orca_remote_session")
SYSTEM_CONFIGURATION = Path("/etc/speech-dispatcher")
RUNTIME_DIRECTORIES = Path("/run/user")
BEGIN = f"# BEGIN {NAME}\n"
END = f"# END {NAME}\n"

PAYLOAD = Path(__file__).resolve().parents[1]
_ = gettext.translation(NAME, str(PAYLOAD / NAME / "locale"), fallback=True).gettext


class InstallError(Exception):
    """Why SilkThread was not installed, as a sentence for the user."""


@dataclass(frozen=True)
class Orca:
    """One Orca build: its program, user data directory, settings and interpreter.

    A build with another program name, such as one installed next to the
    distribution's Orca, keeps its user files and settings under that name.
    """

    program: str = DEFAULT_PROGRAM
    directory: str = "orca"
    application_id: str = DEFAULT_APPLICATION_ID
    # Compiled GSettings schemas of a build that keeps them out of the system directory.
    schema_directory: str | None = None
    interpreter: str = sys.executable
    # Where the interpreter finds Orca's modules, if that is not its own place for them.
    modules: str = ""


def orca_supported(output: str) -> bool:
    """Whether ``orca --version`` names a supported Orca, such as "52.alpha" or "52.1".

    A build with its own display name reports it between "Orca" and "version".
    """
    match = re.search(r"\bOrca(?: [^\s,:]+){0,3} version (\d+)\.", output, re.IGNORECASE)
    return match is not None and int(match[1]) >= MINIMUM_ORCA


def launcher_parts(text: str) -> tuple[str, str] | None:
    """Interpreter and module directory named in Orca's start script."""
    interpreter = re.match(r"#!(/\S+)", text)
    modules = re.search(r'^sys\.path\.insert\(1, "([^"\n]+)"\)$', text, re.MULTILINE)
    return (interpreter[1], modules[1] if modules else "") if interpreter else None


_PROBE = """
import json, sys
if sys.argv[1]:
    sys.path.insert(1, sys.argv[1])
from orca import orca_platform
print(json.dumps([getattr(orca_platform, name, "") for name in
    ("package", "application_id", "datadir")]))
"""


def identify(program: str) -> Orca:
    """Check the version of an Orca and ask it where it keeps user files and settings."""
    # Translators: The address of the English guide; the German one is .../docs/user/de/guide.md
    guide = _("https://github.com/helmsaccess/SilkThread/blob/main/docs/user/en/guide.md#orca-52")
    advice = _("How to get Orca {version}: {address}").format(version=MINIMUM_ORCA, address=guide)
    path = shutil.which(program)
    if path is None:
        raise InstallError(
            _("SilkThread needs Orca {version} or later; {program} is not installed.").format(
                version=MINIMUM_ORCA, program=program
            )
            + f"\n{advice}"
        )
    result = subprocess.run(
        [path, "--version"], capture_output=True, text=True, timeout=30, check=False
    )
    said = (result.stdout + result.stderr).strip()
    if not orca_supported(said):
        raise InstallError(
            _("SilkThread needs Orca {version} or later. {program} is: {found}").format(
                version=MINIMUM_ORCA, program=program, found=said.partition("\n")[0]
            )
            + f"\n{advice}"
        )
    try:
        parts = launcher_parts(Path(path).read_text(encoding="utf-8"))
        if parts is None:
            raise ValueError(path)
        result = subprocess.run(
            [parts[0], "-I", "-c", _PROBE, parts[1]],
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        directory, application_id, datadir = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        if program == DEFAULT_PROGRAM:
            # Started in a way of its own, but still the distribution's Orca.
            return Orca()
        raise InstallError(
            _("{program} does not say where it keeps its settings.").format(program=program)
        ) from error
    if application_id in ("", DEFAULT_APPLICATION_ID):
        return Orca(program, directory or "orca", interpreter=parts[0], modules=parts[1])
    schemas = str(Path(datadir) / "glib-2.0/schemas")
    return Orca(program, directory, application_id, schemas, *parts)


def _directory(variable: str, default: str) -> Path:
    value = os.environ.get(variable, "")
    return Path(value) if value.startswith("/") else Path.home() / default


@dataclass(frozen=True)
class Layout:
    """Where the parts go."""

    data: Path
    config: Path
    state: Path

    @classmethod
    def current(cls) -> Layout:
        return cls(
            _directory("XDG_DATA_HOME", ".local/share"),
            _directory("XDG_CONFIG_HOME", ".config"),
            _directory("XDG_STATE_HOME", ".local/state"),
        )

    def extensions(self, orca_directory: str) -> Path:
        return self.data / orca_directory / "extensions"

    @property
    def starter(self) -> Path:
        # Speech Dispatcher looks for user modules in user_data_dir/../libexec.
        return self.data.parent / f"libexec/speech-dispatcher-modules/sd_{NAME}"

    @property
    def speech_configuration(self) -> Path:
        return self.config / "speech-dispatcher/speechd.conf"

    @property
    def receipt(self) -> Path:
        return self.state / NAME / "install.json"

    @property
    def setup(self) -> Path:
        # A copy of the installer for later; SilkThread's texts name it by this path.
        return Path.home() / f".local/bin/{NAME}-setup"


@dataclass(frozen=True)
class Receipt:
    # Program name of each Orca build -> its user data directory below the data directory.
    orcas: dict[str, str]
    # Checksum of the user's speechd.conf if the installer created it.
    created_configuration: str | None = None


def read_receipt(layout: Layout) -> Receipt | None:
    try:
        values = json.loads(layout.receipt.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    return Receipt(values["orcas"], values["created_configuration"])


def write_file(path: Path, text: str, mode: int = 0o600) -> None:
    """Replaces a file; a link stays a link."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(prefix=f".{NAME}-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(text)
            os.fchmod(stream.fileno(), mode)
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise


# Speech Dispatcher's configuration


def without_section(text: str) -> str:
    start, begin, rest = text.partition(BEGIN)
    _section, end, tail = rest.partition(END)
    return start + tail if begin and end else text


def names_modules(path: Path, seen: set[Path]) -> bool:
    """Whether a configuration or a file it includes lists modules.

    Speech Dispatcher finds modules on its own only without such a list.
    """
    if path in seen:
        return False
    seen.add(path)
    for line in without_section(path.read_text(encoding="utf-8")).splitlines():
        words = shlex.split(line, comments=True)
        if len(words) > 1 and words[0].lower() == "addmodule":
            return True
        if len(words) > 1 and words[0].lower() == "include":
            # Relative names start at the system directory, also in a user's file.
            for name in sorted(glob.glob(str(SYSTEM_CONFIGURATION / words[1]))):
                if names_modules(Path(name), seen):
                    return True
    return False


def add_module(layout: Layout, receipt: Receipt | None) -> str | None:
    """Lists the module where modules are listed; returns the receipt's checksum."""
    own = layout.speech_configuration
    source = own if own.exists() else SYSTEM_CONFIGURATION / "speechd.conf"
    if not source.exists() or not names_modules(source, set()):
        return None
    text = without_section(source.read_text(encoding="utf-8"))
    if text and not text.endswith("\n"):
        text += "\n"
    created = receipt.created_configuration if receipt is not None else None
    if source != own:
        created = hashlib.sha256(text.encode()).hexdigest()
    # The quotation of JSON is the one of Speech Dispatcher's configuration.
    module = f'AddModule "{NAME}" {json.dumps(str(layout.starter), ensure_ascii=False)}\n'
    write_file(own, text + BEGIN + module + END)
    return created


def remove_module(layout: Layout, receipt: Receipt) -> None:
    own = layout.speech_configuration
    if not own.exists():
        return
    text = own.read_text(encoding="utf-8")
    rest = without_section(text)
    if hashlib.sha256(rest.encode()).hexdigest() == receipt.created_configuration:
        own.unlink()
        remove_empty(own.parent)
    elif rest != text:
        write_file(own, rest)


# The extension


def check_free(layout: Layout, orcas: Sequence[Orca], receipt: Receipt | None) -> None:
    """Nothing is installed next to Orca Remote or over files of unknown origin."""
    installed = receipt.orcas if receipt is not None else {}
    for orca in orcas:
        extensions = layout.extensions(orca.directory)
        # Orca loads a directory with this file. One without it, such as a rest of compiled
        # files that Orca Remote's uninstaller left, does nothing and stays as it is.
        if any((extensions / name / "__init__.py").exists() for name in FORMER_EXTENSIONS):
            raise InstallError(
                _(
                    "Orca Remote is installed in {path}. SilkThread replaces it, and only one of "
                    "them can be used. Remove Orca Remote first: run its installer, "
                    "orca-remote-….run, with --uninstall."
                ).format(path=extensions)
            )
        target = extensions / NAME
        if orca.program not in installed and (target.exists() or target.is_symlink()):
            raise InstallError(
                _("{path} exists and was not installed by this installer. Remove it first.").format(
                    path=target
                )
            )


@contextlib.contextmanager
def replaced(targets: Sequence[Path], source: Path) -> Iterator[None]:
    """Puts a copy of ``source`` at each target; after an error the former state is back."""
    works: dict[Path, Path] = {}
    changed: list[Path] = []
    try:
        for target in targets:
            target.parent.mkdir(parents=True, exist_ok=True)
            # Next to the directory of the extensions, where Orca does not look.
            work = Path(tempfile.mkdtemp(prefix=f".{NAME}-", dir=target.parents[1]))
            works[target] = work
            shutil.copytree(source, work / "new")
        for target, work in works.items():
            if target.exists():
                target.rename(work / "old")
            changed.append(target)
            (work / "new").rename(target)
        yield
    except BaseException:
        for target in changed:
            shutil.rmtree(target, ignore_errors=True)
            if (works[target] / "old").exists():
                (works[target] / "old").rename(target)
        raise
    finally:
        for work in works.values():
            shutil.rmtree(work, ignore_errors=True)


def use_own_session_bus() -> None:
    """Leads everything the installer starts to the session bus of its user, if there is one.

    The dconf service of a running session keeps the settings in memory and writes all of them
    with the next change, so a change past it is lost. ``su -`` removes the variables that name
    the bus; ``su`` leaves those of the user before.
    """
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if os.path.exists(runtime) and os.stat(runtime).st_uid != os.getuid():
        del os.environ["XDG_RUNTIME_DIR"]
        os.environ.pop("DBUS_SESSION_BUS_ADDRESS", None)
    own = RUNTIME_DIRECTORIES / str(os.getuid())
    if "DBUS_SESSION_BUS_ADDRESS" not in os.environ and (own / "bus").exists():
        os.environ["XDG_RUNTIME_DIR"] = str(own)
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={own}/bus"


def with_session_bus(command: list[str]) -> list[str]:
    """Gives a command that changes Orca's settings a bus of its own if the user has none.

    dconf saves nothing without one.
    """
    if "DBUS_SESSION_BUS_ADDRESS" in os.environ:
        return command
    program = shutil.which("dbus-run-session")
    return [program, "--", *command] if program is not None else command


NOT_APPROVED = 3
_APPROVED = f"""
import sys
if sys.argv[1]:
    sys.path.insert(1, sys.argv[1])
from orca import extension_loader
for found in extension_loader.get_loader().discover_user_extensions(sys.argv[2]):
    if found.filename == sys.argv[3] and found.approved_hash != found.file_hash:
        sys.exit({NOT_APPROVED})
"""


def ask_orca(program: str, option: str) -> subprocess.CompletedProcess[str]:
    """Lets Orca approve or revoke the extension in its own settings."""
    return subprocess.run(
        with_session_bus([program, option, NAME]),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def approve(orca: Orca, extensions: Path) -> None:
    result = ask_orca(orca.program, "--approve-extension")
    environment = dict(os.environ)
    if orca.schema_directory is not None:
        # Its start script does this too; without its schemas Orca sees no settings.
        environment["GSETTINGS_SCHEMA_DIR"] = orca.schema_directory
    # Orca can report success although the approval was not saved; only a new process sees that.
    stored = subprocess.run(
        [orca.interpreter, "-I", "-c", _APPROVED, orca.modules, str(extensions), NAME],
        env=environment,
        capture_output=True,
        timeout=60,
        check=False,
    )
    # Any other status is an Orca that cannot be asked this way.
    if result.returncode or stored.returncode == NOT_APPROVED:
        raise InstallError(
            _("{program} did not approve the extension: {reason}").format(
                program=orca.program, reason=(result.stderr or result.stdout).strip()
            )
            + "\n"
            + _(
                "Orca keeps the approval in the settings of your desktop session. Run this "
                "installer again in a terminal there."
            )
        )


def install(layout: Layout, orcas: Sequence[Orca], installer: Path) -> None:
    receipt = read_receipt(layout)
    check_free(layout, orcas, receipt)
    targets = [layout.extensions(orca.directory) / NAME for orca in orcas]
    try:
        with replaced(targets, PAYLOAD / NAME):
            for orca in orcas:
                approve(orca, layout.extensions(orca.directory))
    except BaseException:
        # The former files are back; the approval, which is for their content, has to follow.
        for orca, target in zip(orcas, targets, strict=True):
            former = target.exists()
            ask_orca(orca.program, "--approve-extension" if former else "--revoke-extension")
        raise
    write_file(
        layout.starter,
        f"#!{sys.executable}\nimport sys\n"
        f"sys.path.insert(0, {str(targets[0])!r})\n"
        f"from _backend.{NAME}.module import main\nmain()\n",
        0o700,
    )
    created = add_module(layout, receipt)
    values = {
        "orcas": {orca.program: orca.directory for orca in orcas},
        "created_configuration": created,
    }
    write_file(layout.receipt, json.dumps(values, indent=2) + "\n")
    write_file(layout.setup, installer.read_text(encoding="utf-8"), 0o755)


def restore_profiles(orca: Orca) -> bool:
    command = [orca.interpreter, "-I", str(Path(__file__).with_name("profiles.py"))]
    command.append(orca.application_id)
    if orca.schema_directory is not None:
        command.append(orca.schema_directory)
    try:
        result = subprocess.run(
            with_session_bus(command), capture_output=True, timeout=60, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode == 0


def uninstall(layout: Layout, receipt: Receipt) -> None:
    for program, directory in receipt.orcas.items():
        try:
            orca = identify(program)
        except (InstallError, OSError, subprocess.SubprocessError):
            pass  # This Orca is gone; its copy of the extension is removed all the same.
        else:
            if not restore_profiles(orca):
                print(
                    _(
                        "The speech settings of {program} could not be restored. If Orca does "
                        "not speak, choose a speech synthesizer in its preferences."
                    ).format(program=program)
                )
            # Fails for an extension whose approval the user has revoked already.
            ask_orca(program, "--revoke-extension")
        shutil.rmtree(layout.extensions(directory) / NAME, ignore_errors=True)
        remove_empty(layout.extensions(directory))
    layout.starter.unlink(missing_ok=True)
    remove_module(layout, receipt)
    layout.setup.unlink(missing_ok=True)
    layout.receipt.unlink()
    modules = layout.starter.parent
    remove_empty(layout.receipt.parent, modules, modules.parent)


def report_versions(layout: Layout, receipt: Receipt | None, packages: Packages | None) -> None:
    """Names what is installed of SilkThread; the setup program is of the installed version."""
    found = []
    if receipt is not None:
        found.append((output([str(layout.setup), "--version"]) or "SilkThread").strip())
    if packages is not None:
        found += [f"{name} {version}" for name, version in packages.own().items()]
    if found:
        print(_("Installed: {parts}").format(parts=", ".join(found)))


def report_features() -> None:
    """Says which of SilkThread's functions this computer can offer, and why not."""
    print(_("On this computer:"))
    for feature in capabilities.features(capabilities.System()):
        name = _(feature.name)
        if feature.missing:
            missing = ", ".join(_(part) for part in feature.missing)
            print(
                "  "
                + _("{function}: unavailable, missing: {parts}").format(
                    function=name, parts=missing
                )
            )
        else:
            print("  " + _("{function}: available").format(function=name))


def set_up(packages: Packages) -> bool:
    """Asks which of the missing functions the user wants, and adds what they need.

    Returns whether everything the user wanted is there.
    """
    system = capabilities.System()
    off = "sudo systemctl disable --now xrdp"
    wanted = []
    for feature in incomplete(system):
        obstacles = packages.obstacles(feature)
        if obstacles:
            print("\n" + _("{function}: not possible here.").format(function=_(feature.name)))
            print(*obstacles, sep="\n")
            continue
        print("\n" + _("{function} needs more packages.").format(function=_(feature.name)))
        packages.describe(feature)
        if capabilities.XRDP_PART in feature.missing:
            print(
                _(
                    "This includes xrdp, which lets other computers connect to this one by remote "
                    "desktop."
                )
            )
            if packages.family.starts_services:
                print(
                    _(
                        "On this system xrdp is switched on as soon as it is installed and then "
                        "listens on port 3389. This command switches it off:"
                    )
                )
                print(f"  {off}")
        if ask(_("Install them now?"), _):
            wanted.append(feature)
    complete = True
    try:
        complete = packages.add(wanted, lambda: incomplete(system))
    except SetupError as error:
        print(f"\n{error}", file=sys.stderr, flush=True)
        complete = False
    installed_xrdp = capabilities.xrdp_library(system) is not None
    if installed_xrdp and any(capabilities.XRDP_PART in feature.missing for feature in wanted):
        if (output(["systemctl", "is-enabled", "xrdp"]) or "").strip() == "enabled":
            print("\n" + _("xrdp is switched on. This command switches it off:"))
            print(f"  {off}")
        else:
            print("\n" + _("xrdp is not switched on. This command switches it on:"))
            print("  sudo systemctl enable --now xrdp")
    return complete


def explain(distribution: Distribution, packages: Packages | None) -> None:
    """Says how to get what is missing, where the installer does not add it itself."""
    missing = incomplete(capabilities.System())
    if not missing:
        return
    print("\n" + _("What is available works without the missing parts."))
    if packages is None:
        print(
            _(
                "This installer does not know the package names of {distribution}. Install the "
                "missing programs with its package manager. SilkThread's own two parts are "
                "built from source with a C compiler, meson, pkg-config and the development "
                "files of FreeRDP 3 and BRLTTY:"
            ).format(distribution=distribution.name)
        )
        print(f"  {SETUP} --extract silkthread-source")
        print("  cd silkthread-source/native")
        print("  meson setup build && sudo meson install -C build")
        print(_("Details are in the file README.md there."))
        return
    print(
        _(
            "Run this installer in a terminal without options: it asks which functions you "
            "want, installs what they need and, where necessary, builds SilkThread's own two "
            "packages."
        )
    )
    obstacles = {feature.name: packages.obstacles(feature) for feature in missing}
    for reason in dict.fromkeys(reason for reasons in obstacles.values() for reason in reasons):
        print(reason)
    possible = [feature for feature in missing if not obstacles[feature.name]]
    commands = packages.commands(possible)
    if commands:
        print(
            _("For what is possible on {distribution} these are the commands:").format(
                distribution=distribution.name
            )
        )
        if packages.family.refresh:
            print(f"  {packages.family.refresh}")
        for command in commands:
            print("  sudo " + shlex.join(command))
        if packages.family.build_hint:
            print(_(packages.family.build_hint))
        print(
            _(
                "Package names can have changed since this version of SilkThread. If one is not "
                "found, search for it with the package manager."
            )
        )


def main(version: str, installer: Path) -> int:
    parser = argparse.ArgumentParser(
        description=_(
            "Installs SilkThread {version} for Orca, for the current user. In a terminal it then "
            "asks which functions you want and installs the packages they need; commands that "
            "need administrator rights are shown and run with sudo."
        ).format(version=version),
        epilog=_(
            "Exit status: 0 if everything asked for was done, 1 after an error or if you stopped "
            "it, 2 for a wrong option."
        ),
    )
    # Python 3.14 colours the help.
    parser.color = False  # type: ignore[attr-defined,unused-ignore]
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--check",
        action="store_true",
        help=_("only say whether SilkThread can be installed and what works here"),
    )
    action.add_argument("--uninstall", action="store_true", help=_("remove SilkThread again"))
    parser.add_argument(
        "--orca",
        action="append",
        default=[],
        metavar=_("PROGRAM"),
        help=_(
            "also install for this Orca, for example a build with a name of its own; "
            "may be given several times"
        ),
    )
    action.add_argument(
        "--extract",
        type=Path,
        metavar=_("DIRECTORY"),
        help=_("only unpack this installer, with the source of the native parts"),
    )
    parser.add_argument("--version", action="version", version=f"SilkThread {version}")
    arguments = parser.parse_args()
    if os.geteuid() == 0:
        print(_("Run this as the user who works with Orca, not as root."), file=sys.stderr)
        return 1
    use_own_session_bus()
    layout = Layout.current()
    try:
        if arguments.extract is not None:
            shutil.copytree(PAYLOAD, arguments.extract)
            return 0
        distribution = Distribution.read()
        packages = None
        if distribution.family is not None:
            work = _directory("XDG_CACHE_HOME", ".cache") / NAME
            packages = Packages(PAYLOAD, work, version, _, distribution, distribution.family)
        interactive = sys.stdin.isatty()
        receipt = read_receipt(layout)
        if arguments.uninstall:
            if receipt is None:
                print(_("SilkThread is not installed for this user."))
            else:
                uninstall(layout, receipt)
                print(_("SilkThread was removed. Log out and in again."))
            if packages is not None:
                packages.remove(interactive)
            if receipt is not None:
                print(
                    _(
                        "Packages of the distribution, such as xrdp and brltty, and their "
                        "services stay as they are."
                    )
                )
            return 0
        installed = receipt.orcas if receipt is not None else {}
        programs = dict.fromkeys([*installed, *arguments.orca]) or [DEFAULT_PROGRAM]
        orcas = [identify(program) for program in programs]
        if arguments.check:
            check_free(layout, orcas, receipt)
            report_versions(layout, receipt, packages)
            report_features()
            explain(distribution, packages)
            if receipt is None:
                print("\n" + _("SilkThread {version} can be installed.").format(version=version))
            return 0
        install(layout, orcas, installer)
        print(_("The Orca extension of SilkThread {version} is installed.").format(version=version))
        complete = True
        if packages is not None and interactive:
            complete = set_up(packages)
            print()
        report_features()
        if packages is None or not interactive:
            explain(distribution, packages)
        system = capabilities.System()
        usable = len(incomplete(system)) < len(capabilities.features(system))
        if complete:
            print()
            if usable:
                print(
                    _(
                        "SilkThread {version} is ready with the functions named as available. Log "
                        "out and in again to use it."
                    ).format(version=version)
                )
            else:
                print(_("No function of SilkThread can be used yet; the missing parts are above."))
            return 0
        if usable:
            print("\n" + _("Log out and in again to use what is available."))
        print(
            "\n"
            + _(
                "Not everything you chose was installed. When the reason named above is solved, "
                "run this command:"
            )
        )
        print(f"  {SETUP}")
        return 1
    except (EOFError, KeyboardInterrupt):
        print("\n" + _("Stopped."))
        return 1
    except (InstallError, SetupError, OSError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 1
