# SilkThread user guide

> **Draft.** SilkThread is not released yet. 0.7 is the development version; the first
> release will be 0.8.0.

SilkThread connects the screen readers NVDA and Orca across remote desktop. Speech and
braille of the remote session come out of the screen reader of the computer in front of
you, with your voices and your braille display. The keyboard goes to the session.

The remote computer is called the **server** here, the computer in front of you the
**client**.

## What to install where

| You sit at | Remote computer | On your computer | On the remote computer |
| --- | --- | --- | --- |
| Windows with NVDA | Windows with NVDA | SilkThread for NVDA | SilkThread for NVDA |
| Windows with NVDA | Linux with Orca | SilkThread for NVDA | SilkThread for Orca, incoming sessions |
| Linux with Orca | Windows with NVDA | SilkThread for Orca, outgoing sessions | SilkThread for NVDA |
| Linux with Orca | Linux with Orca | SilkThread for Orca, outgoing sessions | SilkThread for Orca, incoming sessions |

"Outgoing" and "incoming sessions" are functions that the installer for Orca asks for.
Requirements: NVDA 2026.3 or later; Orca 52 or later and Python 3.11 or later. Update both sides together: if
the versions do not fit, no speech comes from the session, and the announcement names
both versions.

## Installing SilkThread for NVDA

1. Remove or disable RDAccess and RD Access Orca Mod in NVDA's add-on store. Only one
   of these add-ons and SilkThread may be active; SilkThread says so and stays inactive
   otherwise. Settings of the old add-ons are not taken over.
2. Open `SilkThread-NVDA-<version>.nvda-addon` with NVDA and confirm.
3. Restart NVDA.

The settings page of SilkThread names the exact version. If NVDA says that a version "appears to
be already installed" while you install a development build, answer yes.

## Orca 52

`orca --version` says which Orca you have. SilkThread needs 52 or later, which is not released yet.
When your distribution offers it, update the system. Until then Orca has to be built from its
[source](https://gitlab.gnome.org/GNOME/orca).

## Installing SilkThread for Orca

1. If you have Orca Remote, remove it first: run its installer with `--uninstall`. Its settings
   and connections are not taken over.
2. Prepare the system. Debian and Ubuntu: `sudo apt update`. Arch Linux: `sudo pacman -Syu`. RHEL and
   its relatives: `sudo dnf config-manager --set-enabled crb`. openSUSE and Fedora need nothing.
3. Open a terminal in the graphical desktop, as the user who uses Orca. This user needs the right to use
   `sudo`. Go to the folder with the installer, for example `cd ~/Downloads`, and start it without
   `sudo`:
   `python3 SilkThread-Orca-<version>.run`

4. It installs SilkThread. Then it names, for each function that lacks something, the packages it would
   install and asks. Answer `y` or `n` and press Enter; Enter alone means no.

   | Function | Needs |
   | --- | --- |
   | Speech in incoming sessions (from another computer to this one) | Speech Dispatcher 0.12, xrdp |
   | Braille in incoming sessions | also BRLTTY with its AT-SPI2 driver, the Python bindings of BrlAPI, `silkthread-brltty` |
   | Outgoing sessions (from this computer to another) | FreeRDP 3, `silkthread-freerdp` |

   `sudo` asks for your password, on openSUSE for the one of root unless set up otherwise. Each command that needs administrator rights is shown before it
   starts, and the package manager asks once more before it changes anything. The packages
   `silkthread-freerdp` and `silkthread-brltty` are part of SilkThread. For openSUSE they are ready-made
   in the installer; for other systems it builds them, which takes some minutes and installs a
   compiler and other tools.

5. At the end the installer says for each function whether it is available.
6. If others are to connect to this computer, xrdp has to be switched on. On Debian and Ubuntu,
   installing xrdp switches it on at once, and it listens on port 3389;
   `sudo systemctl disable --now xrdp` switches it off. On other systems switch it on yourself:
   `sudo systemctl enable --now xrdp`. A firewall has to let port 3389 through.
7. Log out and in again.

If a step fails, the installer says which one, goes on with the other functions and ends with an
error. Solve the reason and run `~/.local/bin/silkthread-setup`; it goes on with what is missing.

The installer leaves a copy of itself. With it you can add a function later or repair one:

| Command | Effect |
| --- | --- |
| `~/.local/bin/silkthread-setup` | the same as the installer: asks about what is still missing |
| … `--check` | only says what is installed, with versions, what works and which commands would add the rest; changes nothing |
| … `--uninstall` | removes SilkThread and restores your speech settings; asks whether to remove its packages too |
| … `--orca PROGRAM` | also installs SilkThread for an Orca with a program name of its own |
| … `--help` | all options |

A newer version is installed like the first one.

**Arch Linux** has xrdp only in the AUR. For incoming sessions build it first, then run the installer:

```sh
sudo pacman -S --needed base-devel git
git clone https://aur.archlinux.org/xrdp.git
git clone https://aur.archlinux.org/xorgxrdp.git
(cd xrdp && makepkg -si)
(cd xorgxrdp && makepkg -si)
```

**RHEL 10** and its relatives have no package of xrdp and only Speech Dispatcher 0.11: this computer can
connect to others, but not the other way round.

**Debian and Ubuntu**: the braille driver is built with the source of BRLTTY. The installer takes it from
the distribution if its source packages are switched on, otherwise from brltty.app. Debian 12, Ubuntu 24.04
and older releases are not supported.

**Other distributions**: the installer names the missing programs, which you install with your package
manager, and how to build SilkThread's two parts. Package names can have changed since the release;
if one is not found, search for it with the package manager. Systems with a read-only `/usr`, such as
MicroOS or Silverblue, are not supported.

SilkThread is tested on openSUSE Leap 16.1 and Tumbleweed. On Fedora 44, Debian 13, Ubuntu 26.10, RHEL 10
(Rocky Linux) and Arch Linux only the installation was tried.

## This guide and the changelog

Both are on your computer, in German if your screen reader or session is German, otherwise in
English:

- **NVDA:** NVDA menu, Tools, Add-on store, installed add-ons, SilkThread for NVDA, Actions, Help
  opens this guide. "Open changelog" on SilkThread's settings page opens the changelog.
- **Orca:** the list of remote connections (Orca+Ctrl+R) has the buttons "User guide" and "Changelog".

## The four directions

### NVDA to NVDA, NVDA to Orca (from Windows)

1. In NVDA's settings, category SilkThread, "Outgoing remote sessions" is enabled
   (default).
2. Connect with Remote Desktop Connection (mstsc) as usual.
3. As soon as the screen reader in the session is ready, it speaks through NVDA, and
   braille appears on NVDA's display. NVDA reports the connection if notifications are on.
   Without a braille display, NVDA's Braille Viewer shows it, also with "No braille"
   selected. Its dots are those of the session; the line of text below them still
   shows the last text of this computer.
4. Keys go to the session while the mstsc window has the focus. With Orca in the
   session, Orca+Shift+F12 switches it back to its local speech.

On the remote Windows computer, "Incoming remote sessions" must be enabled; NVDA there
switches to the remote speech by itself if "Switch to remote speech automatically when
available" is on.

### Orca to NVDA, Orca to Orca (from Linux)

1. **Orca+Ctrl+R** opens the list of remote connections.
2. Add a connection (name, computer, port, user, domain, optionally "start in a
   window", password). "Check certificate" fetches the computer's fingerprint and asks
   whether to accept it.
3. Select the connection and press Enter.
4. Orca says the name of the session and the keys to leave and end it. After that Orca
   is silent in the session window and the screen reader of the remote computer speaks
   through your Orca.

| Key | Effect |
| --- | --- |
| Shift+Alt+Page Down | Leave the session: the window is minimised, Orca speaks locally again. Alt+Tab goes back. |
| Shift+Alt+Backspace | End the session. Works in every state, also without speech. The session on the remote computer stays, as after a disconnect. |
| Shift+Alt+Enter | Switch between full screen and window; with "No picture", show or hide the picture |
| Shift+Alt+S | Say the state of the session |
| Right Ctrl alone | Release the keyboard |

All other keys go to the session, including the screen reader key (Insert or Caps Lock).
The first four can be changed in Orca's key bindings.

A session without speech ends by itself: after a version mismatch within a few seconds,
otherwise after a warning when the remote computer sent no speech for a minute.

## Voice in the session

The session sounds like your own screen reader, with your voices and values per
language. Speed, pitch and volume set on the remote computer count only as a difference
to its global voice setting, so Orca's keys for faster and slower speech work there as
well. With NVDA on the remote computer the keys that change the rate work only from an
NVDA on this computer, and only if you turn on *Allow the remote computer to change speech
and braille settings, including the voice* here (off by default); they then change the
settings of this computer.
Punctuation and capital letters are decided by the remote screen reader.

## Settings

### SilkThread for NVDA

NVDA menu, Preferences, Settings, category **SilkThread**.

- **Enable SilkThread for**: incoming remote sessions (this computer is the remote
  one), outgoing remote sessions (this computer connects).
- **Synchronize the caps lock key with the remote computer.** Between two NVDA the
  lock state is shared in both directions. A session with NVDA also tells it to an Orca
  client, which follows it inside the window and restores its own state on leaving. With
  an Orca session NVDA follows the lock of the session: when you leave its window and when
  the session ends.
- **Incoming**: *Switch to remote speech automatically when available*.
- **Outgoing**:
   - *Allow the remote computer to change speech and braille settings, including the
     voice.* An Orca server then chooses among NVDA's voices; without it the current
     voice speaks everything.
   - *Keep support for outgoing remote sessions after NVDA exits.*
   - *Enable Microsoft Remote Desktop support.*
   - *Notify of connection changes with*: off, messages, sounds or both.
   - *Pitch change for speech from the remote computer (percent)*: tells remote from
     local speech.
   - *Connection component log level*, its log and the diagnostics report.

### SilkThread for Orca

In Orca's preferences, among the extensions, on one page:

- **Incoming sessions** (this computer is the remote one): use the speech of the connected
  computer automatically; use its braille display automatically; announce connection
  changes.
- **Outgoing sessions** (this computer connects): what is missing to open sessions, the
  picture quality, and whether to reconnect automatically.

The keys are in Orca's key bindings under SilkThread. In an incoming session there are also
commands to use the speech of the connected computer, to turn its braille display on or off
and to report both; only Orca+Shift+F12 (return to local speech) has a key from the start.

Orca's own braille setting also applies to the display of the connected computer: turned off
in a session, the display stays empty; turned on again, it shows the session again. The
command for the display instead gives it back to the connected computer, and SilkThread
remembers this for later sessions. If you want it often, give it a key.

#### Picture of the remote session

Applies to all connections from the next session on. Speech, braille and keys do not
change.

| Level | Effect |
| --- | --- |
| Full (default) | the picture as usual |
| Lowest | coarser colours, readable for a sighted helper; Windows leaves out wallpaper, themes, font smoothing and animations |
| No picture (Linux only) | the picture is hidden; a Linux remote computer stops sending it once its speech is connected |

"Linux only" refers to saving data: a Windows computer is not asked to stop, because it
would stop updating its user interface and NVDA would fall silent; it sends the picture
as with "Lowest". In both cases nothing of the remote screen is visible on your
computer, also not in screenshots. Shift+Alt+Enter shows and hides it for the running
session. The remote computer itself keeps showing its screen.

#### Reconnecting after an interruption

With *Reconnect automatically* (off by default) a session from this computer survives an
interrupted network; it applies from the next session on. The other computer needs no
setting. Without it, the session ends when the connection is lost.

- Orca says "Connection to the remote computer interrupted, reconnecting." about ten
  seconds after the network went away, and "Connected to the remote computer again." when
  the speech of the session is back. What you type in between is lost.
- The keys to leave the session, end it and say its state work meanwhile.
- After five minutes without success the session ends.

If the remote computer was restarted, you get a new session there.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| No speech from the session | Check that both sides have SilkThread in the same version and that it is enabled for this direction. A refusal is announced with both versions. RDAccess, RD Access Orca Mod and Orca Remote do not work with SilkThread: install SilkThread on both sides. |
| SilkThread's settings category is missing | An old add-on is active; NVDA showed a message naming it. Disable it and restart NVDA. |
| NVDA in the session does not switch to remote speech | Choose "SilkThread remote speech" in NVDA's synthesizer list and "SilkThread remote braille" in the braille display list, or enable the automatic switch. |
| Outgoing sessions from Windows do not connect | In the SilkThread settings: outgoing sessions and Microsoft Remote Desktop support enabled; then close mstsc and connect again. Open the diagnostics report. |
| The voice sounds wrong | Give the command "Report speech and braille of the connected computer" a key in Orca and use it in the session; it names every difference in effect. |
| SilkThread for Orca says that something is missing | Run `~/.local/bin/silkthread-setup` in a terminal and answer yes for the function. Everything else works without it. |
| "FreeRDP cannot load the SilkThread add-in" | Remove the package `silkthread-freerdp` and update the system, then run `~/.local/bin/silkthread-setup`. |
| Building a package failed | The reason is at the end of `build.log` in `~/.cache/silkthread`; the installer names the whole path. Include it in a report. |
| The package manager holds BRLTTY back or wants to remove `silkthread-brltty` | The driver fits one version of BRLTTY only. Let it remove `silkthread-brltty`, update, then run `~/.local/bin/silkthread-setup`. |
| No braille in a session on Linux | Run `~/.local/bin/silkthread-setup --check`; it names what is missing. |
| Caps Lock is on after leaving a session | Note both screen readers, the direction and whether Caps Lock is your screen reader key, and report it. |

## Limits

- The Windows sign-in screen and secure desktop are not transmitted.
- Connections from Linux are tested under X11, not Wayland.
- A braille display whose size changes during a session from Linux is taken over in the
  next session.
