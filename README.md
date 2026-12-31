# SilkThread

SilkThread gives screen reader users speech and braille of a remote computer on the
computer they sit at, with NVDA on Windows and Orca on Linux, in every direction:

| You sit at | Remote computer |
| --- | --- |
| Windows with NVDA | Windows with NVDA |
| Windows with NVDA | Linux with Orca |
| Linux with Orca | Windows with NVDA |
| Linux with Orca | Linux with Orca |

The screen reader in the remote session sends speech as text and braille as cells over
the remote desktop connection itself; no additional network connection is needed.

> **State:** there is no release yet. 0.7 is the development version; the first
> release will be 0.8.0. First sessions between real computers work; the full series of tests is
> still to be done.

## Requirements

Both computers need SilkThread in the same version.

**Windows:** NVDA 2026.3 or later. To open sessions: Remote Desktop Connection (`mstsc`).

**Linux:** Python 3.11 or later and Orca 52 or later. Orca 52 is not released yet, so no distribution
has it. The rest depends on what you want to use; the installer finds out what is missing and
installs it, for which your user needs the right to use `sudo`:

| Function | Needs |
| --- | --- |
| Speech of this computer when you connect to it | xrdp, Speech Dispatcher 0.12 or later |
| Braille of this computer when you connect to it | also BRLTTY with its AT-SPI2 driver, the Python bindings of BrlAPI, `silkthread-brltty` |
| Connecting from this computer to others | FreeRDP 3, `silkthread-freerdp` |

`silkthread-brltty` and `silkthread-freerdp` are small packages of SilkThread. The installer has
them for openSUSE and builds them elsewhere.

| System | State |
| --- | --- |
| openSUSE Leap 16.1, Tumbleweed (x86_64) | tested, ready-made packages |
| Fedora 44, Debian 13, Ubuntu 26.10, Arch Linux | installation tried in containers with a preview of Orca 52, no desktop test |
| RHEL 10 and its relatives | only connecting from this computer to others: there is no package of xrdp, and Speech Dispatcher is too old. Tried like the ones above. |
| Older releases, such as Debian 12 and Ubuntu 24.04 | not supported: their Speech Dispatcher is too old |
| Other distributions | the installer names what is missing; you install it yourself |
| Systems with a read-only `/usr` (MicroOS, Silverblue) | not supported |

## Installation

Files are on the [releases page](https://github.com/helmsaccess/SilkThread/releases).
`<version>` stands for the version in the file name.

### Windows, NVDA

1. Remove or disable RDAccess and RD Access Orca Mod; only one of these and SilkThread can run.
2. Open `SilkThread-NVDA-<version>.nvda-addon`, confirm, and restart NVDA.

### Linux, Orca

1. If you have Orca Remote, remove it with its own installer and `--uninstall`.
2. Prepare the system:

   | Distribution | Command |
   | --- | --- |
   | openSUSE, Fedora | nothing to do |
   | Debian, Ubuntu | `sudo apt update` |
   | Arch Linux | `sudo pacman -Syu`; to connect to this computer, also xrdp from the AUR, see below |
   | RHEL and relatives | `sudo dnf config-manager --set-enabled crb` |

3. In a terminal, as the user who works with Orca and without `sudo`, go to the folder with the file
   and start it:

   ```sh
   cd ~/Downloads
   python3 SilkThread-Orca-<version>.run
   ```

   It installs SilkThread, says for each function which packages are missing and asks whether to
   install them. Answer `y` or `n` and press Enter. Then `sudo` asks for your password (on openSUSE
   for the one of root, unless set up otherwise), and the
   package manager asks once more before it changes anything.
4. To connect to this computer, xrdp has to be switched on and a firewall has to let port 3389
   through. **On Debian and Ubuntu, installing xrdp switches it on at once**; to switch it off again:
   `sudo systemctl disable --now xrdp`. Elsewhere switch it on: `sudo systemctl enable --now xrdp`.
5. Log out and in again.

If a step fails, the installer says which one. Solve the reason and run
`~/.local/bin/silkthread-setup`; it goes on with what is missing.

**Debian and Ubuntu:** the braille driver is built with the source of BRLTTY. The installer takes it
from the distribution if its source packages are switched on, otherwise from brltty.app.

**Arch Linux:** xrdp is only in the AUR. Before step 3:

```sh
sudo pacman -S --needed base-devel git
git clone https://aur.archlinux.org/xrdp.git
git clone https://aur.archlinux.org/xorgxrdp.git
(cd xrdp && makepkg -si)
(cd xorgxrdp && makepkg -si)
```

Later, `~/.local/bin/silkthread-setup` does the same again, for example to add a function;
`--check` only reports, `--uninstall` removes SilkThread, `--help` lists the rest. Install a new
version like the first one.

More: user guide in [English](docs/user/en/guide.md) and [German](docs/user/de/guide.md),
[changelog](CHANGELOG.md). Both products contain them as web pages, and
`SilkThread-documentation-<version>.zip` has them without a product.

## Building

Python 3.11 or later with the package `markdown`, gettext, git, and podman or docker for the
native packages. From a checkout without changes:

```sh
python3 tools/check.py     # also needs ruff, mypy and PyGObject
python3 tools/build.py     # writes dist/
```

Versions, file names and releases: [releasing.md](docs/development/releasing.md).

## Repository

| Directory | Content |
| --- | --- |
| `core/` | code both add-ons use; copied into each at build time |
| `protocol/` | protocol specification and shared example data |
| `nvda/` | SilkThread for NVDA |
| `orca/` | SilkThread for Orca: extension, installer and native parts |
| `tools/` | build and check entry points |
| `tests/` | tests of the core and of the built packages |
| `docs/` | documentation |

See [CONTRIBUTING.md](CONTRIBUTING.md) and the [design](docs/development/design.md).

## Origin and thanks

SilkThread continues these projects:

- [RDAccess](https://github.com/leonardder/rdAccess) by Leonard de Ruijter. The remote
  desktop support on the NVDA side, the client and server architecture and the remote
  speech and braille drivers are his work.
- [RD Pipe](https://github.com/leonardder/rd_pipe-rs), also by Leonard de Ruijter,
  provides the virtual channel in the Windows remote desktop client.
- RD Access Orca Mod, the fork of RDAccess that added Orca as the other side, and
  Orca Remote, its counterpart for Orca.
- The protocol follows the message format of NVDA's Remote Access, which grew out of
  [NVDA Remote](https://github.com/NVDARemote/NVDARemote) by Tyler Spivey and
  Christopher Toth.

SilkThread is maintained by Emanuel Helms and is neither affiliated with nor endorsed by
the authors of these projects. Please report problems here, not to them.

## Licence

GNU General Public License, version 2 or later ([LICENSE](LICENSE)). RD Pipe, shipped
with the NVDA add-on, is under the GNU Affero General Public License, version 3. Details
in [NOTICE.md](NOTICE.md).
