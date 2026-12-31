# The installer of SilkThread for Orca

`SilkThread-Orca-<version>.run` is one file for every distribution and architecture: a Python
script with a verified zip payload. The user starts it in a terminal and has working sessions
afterwards, without looking for packages.

## What it does

1. Installs the extension for each Orca 52 or later the user names (default: `orca`) into the
   user's own directories, approves it, and registers the speech module. No root rights.
   Orca saves the approval with dconf, over the session bus. The dconf service of a running session
   writes back what it has in memory, so the installer uses the user's own bus,
   `/run/user/<uid>/bus`, also after `su`, and `dbus-run-session` only if the user has none. A
   desktop session with a private bus somewhere else is not found from outside: run the installer
   inside it. Since some builds of Orca 52 report success
   without having saved it, a new process then compares the saved approval, with the settings and
   schemas of that Orca. If it is missing, the former files and their approval are restored and the
   installer returns 1.
2. Copies itself to `~/.local/bin/silkthread-setup`. SilkThread's settings page and error messages
   name this command for everything that has to be added or repaired later.
3. Examines the computer (`_backend/capabilities.py`). For each of the three functions that lacks
   something it names the packages and asks whether to install them. A function the system cannot have
   is not offered; the reason is printed. apt and pacman are asked whether they know the packages,
   because that is quick and needs no root rights; with zypper and dnf it shows when installing.
4. Adds one function after the other: the distribution's packages, then SilkThread's package for it.
   A step that fails is named and ends only its function.
5. Examines the computer again and says what works.

`--check` also names the installed build and the versions of SilkThread's packages.
Without a terminal, and with `--check`, it only reports and prints the commands with the package
names, and says that names can have changed. A second run asks only for what is still missing.
Exit status: 0 done, 1 error, stopped, or something the user chose is still missing, 2 wrong option.

## Root rights

Only the package manager runs with them, through `sudo` in the terminal. Each command is printed
before it runs, and the package manager asks before it changes anything. Nothing is copied into
system directories: FreeRDP and BRLTTY load SilkThread's parts only from there, and only a
package keeps the BRLTTY driver with the BRLTTY it was built for and can be removed cleanly.
`pkexec` is not used: the package manager's questions need the terminal anyway.

## Ready-made packages and building

SilkThread's packages are in the installer for the tested distributions (`leap16.1`, `tumbleweed`;
about 20 KB each) and are built on the user's computer everywhere else.

| | Ready-made | Built on the computer |
| --- | --- | --- |
| Needs | nothing | compiler, meson and development files, about 100 MB or more |
| Takes | seconds | a minute or two after the download |
| Fits | one distribution release and one BRLTTY version | whatever is installed |
| Tested | the file itself | the recipe |

Both are needed: ready-made alone fails on every distribution that is not listed and after each
BRLTTY update on Tumbleweed; building alone makes everybody install a compiler. The installer
takes the ready-made driver only if it requires exactly the installed BRLTTY version. What it
builds is an RPM, deb or Arch package from the recipes in `orca/native/packaging`.

Files stay in `~/.cache/silkthread` after a failure, with `build.log`; the printed command can then
be repeated by hand. After success the directory is removed.

### BRLTTY's headers

The driver is built with BRLTTY's internal headers. It includes 20 of them (`brl_driver.h`,
`brl_cmds.h` and what they include) and `config.h`, which BRLTTY's `configure` writes. They are no
stable interface, so they have to come from the installed version.

| Family | Source of the headers | Checked by |
| --- | --- | --- |
| Fedora, RHEL | package `brlapi-devel` has them all, with `brltty.pc`; the build requires the same version as the installed BRLTTY | package manager |
| Arch | package `brltty` itself has them | package manager |
| openSUSE | `brlapi-devel` lacks them. Source package, `zypper --plus-content source source-install`; works although the source repository is off by default | package manager |
| Debian, Ubuntu | `libbrlapi-dev` has only a few of them. `apt-get source` with the distribution's patches, if source packages are switched on; by default they are not | package manager |
| openSUSE, Debian, Ubuntu without that source | BRLTTY's own archive from brltty.app, only for the versions in `BRLTTY_SHA256` | SHA-256 in the installer |

For any other version the installer refuses and says how to switch the source packages on. An
incomplete download is repeated twice; a file with another checksum is deleted. The
patches of openSUSE (two), Fedora, Debian 13 and Ubuntu 26.10 do not touch a header the driver
includes, so BRLTTY's own archive of the same version is equivalent there. When a release adds a
distribution, compare again and extend `BRLTTY_SHA256`.

## Distributions

`ID` and `ID_LIKE` in `/etc/os-release` choose the family; `packages.py` has the package names.

| Family | Particular |
| --- | --- |
| openSUSE | the only one with ready-made packages. They are not signed, which zypper reports (`--allow-unsigned-rpm`). |
| Fedora | |
| RHEL, Rocky, Alma | meson and development files are in CRB; the installer prints how to switch it on. Version 10 has no xrdp, also not in EPEL, and Speech Dispatcher 0.11: only outgoing sessions are offered. |
| Debian, Ubuntu | installing xrdp also enables and starts it; the installer says so before it asks. |
| Arch | xrdp and xorgxrdp are only in the AUR; the installer says so and does not ask for the functions that need them until they are there. |
| others | the installer lists what is missing and how to build the native parts by hand (`--extract`) |

Not supported are systems whose `/usr` is read-only (MicroOS, Aeon, Silverblue).

**BRLTTY updates** on Tumbleweed and Arch: `silkthread-brltty` requires one version, so the package
manager holds the update back or offers to remove `silkthread-brltty`. Remove it, update, and run
`silkthread-setup` again; it builds the driver for the new version.

## Update, removal, predecessors

- An update is the new `.run`. Own packages of another version are updated with it.
- `--uninstall` removes the extension, restores the speech settings and asks whether to remove
  SilkThread's two packages for all users, also if only they are left. If they stay, it prints the
  command. Packages of the distribution and their services stay.
- The package `orca-remote-freerdp` of Orca Remote is replaced by `silkthread-freerdp` in the same
  step (`Obsoletes`); the installer says so.
- The extension of Orca Remote stops the installation, with its directory and the way to remove it.
  It has changed speech settings that only its own installer can restore.
