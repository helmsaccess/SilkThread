#!/usr/bin/env python3
"""Install the extension, load it in a real Orca and read its preferences over AT-SPI.

For a throwaway container or test account only: it starts Orca with a temporary
home on a private session bus and Xvfb, installs, looks at the preferences and
removes everything again.  Needs Orca 52, Xvfb, dbus-daemon, dconf and at-spi2,
and an ordinary user: the installer refuses root.

    python3 tools/build.py
    podman run --rm --network=none --user nobody -v "$PWD:/repo:ro,z" IMAGE \\
        python3 /repo/orca/tests/container/check_load.py /repo/dist/SilkThread-Orca-*.run
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

SERVICE = "org.gnome.Orca1.Service"


def wait_for(what: str, condition: Callable[[], object], timeout: float = 60) -> object:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = condition()
        if result:
            return result
        time.sleep(0.3)
    raise AssertionError(f"timed out: {what}")


def read_line(descriptor: int) -> str:
    with os.fdopen(descriptor) as stream:
        return stream.readline().strip()


class Desktop:
    def __init__(self, root: Path) -> None:
        home, runtime = root / "home", root / "runtime"
        home.mkdir(mode=0o700)
        runtime.mkdir(mode=0o700)
        self.root = root
        self.children: list[subprocess.Popen[bytes]] = []
        self.env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(home),
            "XDG_DATA_HOME": str(home / ".local/share"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_STATE_HOME": str(home / ".local/state"),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_RUNTIME_DIR": str(runtime),
            "LANG": "C.UTF-8",
            "GSETTINGS_BACKEND": "dconf",
            "GDK_BACKEND": "x11",
        }

    def spawn(self, argv: list[str], **options: object) -> subprocess.Popen[bytes]:
        process = subprocess.Popen(argv, env=self.env, **options)  # type: ignore[call-overload]
        self.children.append(process)
        return process

    def run(self, argv: list[str]) -> str:
        result = subprocess.run(
            argv, env=self.env, capture_output=True, text=True, timeout=60, check=False
        )
        if result.returncode:
            raise RuntimeError(f"{argv[0]} failed: {result.stderr.strip()}")
        return result.stdout.strip()

    def reporting(self, argv: list[str], option: str) -> str:
        """Starts a server that writes its address to a descriptor and reads it."""
        read, write = os.pipe()
        self.spawn([*argv, option.format(write)], pass_fds=(write,))
        os.close(write)
        return read_line(read)

    def start(self) -> None:
        services = self.root / "services"
        services.mkdir()
        (services / "ca.desrt.dconf.service").write_text(
            "[D-BUS Service]\nName=ca.desrt.dconf\nExec=/usr/libexec/dconf-service\n"
        )
        config = self.root / "session.conf"
        config.write_text(
            "<busconfig><type>session</type><keep_umask/>"
            f"<listen>unix:dir={self.env['XDG_RUNTIME_DIR']}</listen><auth>EXTERNAL</auth>"
            f"<servicedir>{services}</servicedir>"
            '<policy context="default"><allow send_destination="*" eavesdrop="true"/>'
            '<allow eavesdrop="true"/><allow own="*"/></policy></busconfig>\n'
        )
        self.env["DBUS_SESSION_BUS_ADDRESS"] = self.reporting(
            ["dbus-daemon", f"--config-file={config}", "--nofork"], "--print-address={}"
        )
        read, write = os.pipe()
        self.spawn(
            ["Xvfb", "-displayfd", str(write), "-screen", "0", "1024x768x24", "-nolisten", "tcp"],
            pass_fds=(write,),
        )
        os.close(write)
        self.env["DISPLAY"] = ":" + read_line(read)
        directory = next(
            path
            for path in ("/usr/libexec", "/usr/libexec/at-spi2", "/usr/lib/at-spi2-core")
            if Path(path, "at-spi-bus-launcher").exists()
        )
        self.spawn([f"{directory}/at-spi-bus-launcher", "--launch-immediately"])
        wait_for("AT-SPI bus", lambda: self.owned("org.a11y.Bus"), 15)
        address = self.gdbus("org.a11y.Bus", "/org/a11y/bus", "org.a11y.Bus.GetAddress")
        self.env["AT_SPI_BUS_ADDRESS"] = address.removeprefix("('").removesuffix("',)")
        self.spawn([f"{directory}/at-spi2-registryd"])

    def gdbus(self, destination: str, path: str, method: str, *arguments: str) -> str:
        return self.run(
            ["gdbus", "call", "--session", "--dest", destination, "--object-path", path,
             "--method", method, *arguments]
        )  # fmt: skip

    def owned(self, name: str) -> bool:
        return "true" in self.gdbus(
            "org.freedesktop.DBus",
            "/org/freedesktop/DBus",
            "org.freedesktop.DBus.NameHasOwner",
            name,
        )

    def close(self) -> None:
        for process in reversed(self.children):
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(5)


# Runs with the private session's environment: opens the preferences' list of
# extensions, then the dialog of SilkThread, and prints every text of it.
READ_PREFERENCES = r"""
import time, gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi

def walk(node):
    if node is None:
        return
    yield node
    for index in range(node.get_child_count()):
        yield from walk(node.get_child_at_index(index))

def nodes():
    desktop = Atspi.get_desktop(0)
    for index in range(desktop.get_child_count()):
        application = desktop.get_child_at_index(index)
        if application is not None and "orca" in (application.get_name() or "").lower():
            application.clear_cache()
            yield from walk(application)

def find(test, what):
    for _attempt in range(60):
        for node in nodes():
            if test(node):
                return node
        time.sleep(0.5)
    for node in nodes():
        if node.get_name():
            print("seen:", node.get_role_name(), "|", node.get_name())
    raise SystemExit("not found: " + what)

def activate(node):
    while node is not None:
        action = node.get_action_iface()
        if action is not None and action.get_n_actions():
            action.do_action(0)
            return
        selection = node.get_parent()
        if selection is not None and selection.get_selection_iface() is not None:
            selection.get_selection_iface().select_child(node.get_index_in_parent())
            return
        node = selection
    raise SystemExit("nothing to activate")

def named(text):
    return lambda node: (node.get_name() or "") == text

activate(find(named("User Extensions"), "User Extensions page"))
time.sleep(1)
find(lambda n: "SilkThread" in (n.get_name() or ""), "SilkThread in the list")
for node in nodes():
    name = node.get_name() or ""
    if "SilkThread" in name:
        print("listed:", node.get_role_name(), "|", name)
button = find(
    lambda n: n.get_role_name() in ("button", "push button")
    and (n.get_name() or "").startswith("Settings"),
    "settings button of SilkThread, the only user extension",
)
print("button:", button.get_name())
activate(button)
find(lambda n: "Outgoing sessions" in (n.get_name() or ""), "second settings row")
for node in nodes():
    name = node.get_name() or ""
    if "sessions" in name or "SilkThread" in name or "uality" in name:
        print("row:", node.get_role_name(), "|", name)
"""


def main() -> None:
    installer = Path(sys.argv[1]).resolve()
    keep = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
    with tempfile.TemporaryDirectory(prefix="silkthread-load-") as name:
        root = Path(name)
        desktop = Desktop(root)
        print(desktop.run(["orca", "--version"]))
        extension = Path(desktop.env["XDG_DATA_HOME"]) / "orca/extensions/silkthread"
        log = root / "orca-debug.log"
        try:
            desktop.start()
            print(desktop.run([sys.executable, str(installer)]))
            orca = desktop.spawn(["orca", f"--debug-file={log}"])
            wait_for(
                "extension ready",
                lambda: log.exists() and "SILKTHREAD:" in log.read_text(errors="replace"),
            )
            wait_for("Orca D-Bus service", lambda: desktop.owned(SERVICE))
            shown = desktop.gdbus(
                SERVICE, "/org/gnome/Orca1/Service", "org.gnome.Orca1.Service.ShowPreferences"
            )
            print("ShowPreferences:", shown)
            result = subprocess.run(
                [sys.executable, "-c", READ_PREFERENCES],
                env=desktop.env, capture_output=True, text=True, timeout=200, check=False,
            )  # fmt: skip
            print(result.stdout + result.stderr, end="")
            orca.send_signal(signal.SIGTERM)
            orca.wait(30)
            # As the extension leaves it when Orca ends during a session.
            profile = "/org/gnome/orca/default"
            stored = "{'fallback': <'espeak-ng'>}"
            desktop.run(["dconf", "write", f"{profile}/speech/synthesizer", "'silkthread'"])
            desktop.run(["dconf", "write", f"{profile}/extensions/silkthread/settings", stored])
            print(desktop.run([sys.executable, str(installer), "--uninstall"]))
            restored = desktop.run(["dconf", "read", f"{profile}/speech/synthesizer"])
            assert restored == "'espeak-ng'", restored
            assert not extension.exists()
            settings = desktop.run(["dconf", "dump", "/org/gnome/orca/"]).splitlines()
            assert not [x for x in settings if x.startswith("approved") and "silkthread" in x]
        finally:
            desktop.close()
            if keep and log.exists():
                shutil.copyfile(log, keep)
        text = log.read_text(errors="replace")
        for line in text.splitlines():
            if "SILKTHREAD:" in line or ("EXTENSION LOADER" in line and "ilk" in line):
                print("log:", line.strip()[:220])
        for unexpected in ("Failed to load", "Failed to instantiate"):
            assert unexpected not in text, f"found in Orca debug log: {unexpected}"
        assert result.returncode == 0, "the preferences could not be read"
    print("PASS")


if __name__ == "__main__":
    main()
