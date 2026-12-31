# Testing

## Automated

`python3 tools/check.py` runs the tests of the core and the packages, lint and types. With
Python 3.13, pyserial and a checkout of NVDA's source it also runs the tests of SilkThread
for NVDA (`nvda/tests`):

```sh
NVDA_SOURCE=/path/to/nvda/source NVDA_MINIMUM_SOURCE=/path/to/nvda-2026.3/source \
    python3 tools/check.py
```

Without them it says that they were skipped. The tests use NVDA's real `baseObject`,
`extensionPoints` and a few other modules and stand-ins for the rest. On Linux,
`nvda/tests/_win32.py` lets those modules be imported; the tests of overlapped I/O on real
named pipes run on Windows only.

### Types

With NVDA's source and mypy, `tools/check.py` also checks the types of the add-on, on a
staged copy with the core in place (`nvda/mypy.ini`). The check is not strict. It does not
see: what is loaded with `addon.loadModule` and the parent-relative imports of the plugin
and driver folders (both `Any`), wx, comtypes and pyserial (no sources), and the bodies of
unannotated functions. ruff runs over the whole tree without NVDA.

## In a container with a real Orca

Scripts in `orca/tests/container`, for a throwaway container without network that has Orca 52.
Each says at the top what it needs and prints `PASS` or what failed.

| Script | Run as | Checks |
| --- | --- | --- |
| `check_load.py <.run>` | ordinary user | installs, Orca loads the extension, both settings sections are read through AT-SPI, uninstalls, restores the speech settings of the profile |
| `check_client_role.py <.run>` | root | opens RDP sessions through the connection list; keys, focus, state, leaving, ending, speech of the session |
| … `--quality none` | root | the same without a picture; compares screens and counts received bytes |
| … `--problems` | root | missing and unusable FreeRDP add-in |
| … `--orca` | root | Orca at both ends: the Orca in the session switches to the remote speech and is heard here |
| `check_braille.py <staged extension>` | ordinary user | BRLTTY with SilkThread's driver: size, cells, every input action, none of BRLTTY's own texts |
| `check_braille_orca.py <staged extension> <.run>` | ordinary user | the extension in a real Orca switches to the display: dots typed at the client reach a text field, Orca's braille switch off and on |

`SILKTHREAD_TEST_DISPLAY=:9 python3 -m unittest tests.test_session_chain tests.test_x11_focus` in
`orca/` runs the tests that need an X display with a window manager; without it they are
skipped. `python3 tools/build_native.py TAG` builds the [native packages](native-packages.md).

### The installer on a fresh system

In a throwaway container of the distribution with network, an ordinary user with `sudo` rights,
Python 3.11 and Orca 52 (until distributions have it: the `orca` module directory and program of
a build of Orca's main branch copied over the distribution's), and the `.run` file:

1. `python3 SilkThread-Orca-<version>.run --check` changes nothing, names what is missing for each
   of the three functions, prints the commands, and returns 0.
2. `python3 SilkThread-Orca-<version>.run`, all questions answered with yes, returns 0 and reports
   each function as available. Exceptions: Arch without xrdp from the AUR and RHEL 10 do not offer
   the incoming functions.
3. `~/.local/bin/silkthread-setup` asks nothing more and returns 0.
4. `~/.local/bin/silkthread-setup --uninstall` leaves neither the extension nor, after yes, the
   packages.
5. As a user without `sudo` rights, and without network: the failed step is named, and it returns 1.

A container has no session bus, like a login with `su`. On openSUSE add
`gsettings-backend-dconf` and `dbus-1-daemon`: without the first, Orca's settings go to a file that
no desktop session uses, and without the second the installer has to end with 1. Images: `registry.opensuse.org/opensuse/leap:16.1`,
`registry.opensuse.org/opensuse/tumbleweed`, `registry.fedoraproject.org/fedora:44`,
`docker.io/library/debian:trixie`, `docker.io/library/ubuntu:26.10`,
`docker.io/library/archlinux`, `docker.io/rockylinux/rockylinux:10`.

## The matrix before a release

Real desktops or virtual machines with a full desktop session, not containers. All files come
from one build of one commit (`python3 tools/build.py`). Record per
combination: versions of Windows, NVDA, the distribution, Orca, FreeRDP, xrdp and BRLTTY, the
result of every row, and the logs of a failure. Press keys from outside the guest (console of
the virtual machine), because injected keys take another path than a keyboard. Without a
braille display say so; do not count braille as passed.

### Set-up

| Side | Set-up |
| --- | --- |
| NVDA, either role | NVDA 2026.3 or later, `SilkThread-NVDA-<version>.nvda-addon`, restart. RDAccess and RD Access Orca Mod disabled. Settings, SilkThread: incoming and outgoing sessions on (default). Log level debug. |
| NVDA as client | Connect with `mstsc`. |
| NVDA as server | Remote Desktop allowed; NVDA starts in the session of the user who connects. |
| Orca, either role | Orca 52, `SilkThread-Orca-<version>.run` as the desktop user, log out and in. Start Orca with `--debug-file`. `--check` lists no missing part for the role. |
| Orca as client | Outgoing sessions chosen in the installer. X11 session. Orca+Ctrl+R opens the list; add the server. |
| Orca as server | Both incoming functions chosen in the installer, xrdp running; Orca starts in the xrdp session. |

### Combinations

| | Client | Server | Special to it |
| --- | --- | --- | --- |
| A | NVDA | NVDA | "Synchronize the caps lock key" on and off |
| B | NVDA | Orca | Orca+Shift+F12 in the session returns to its local speech and back; Caps Lock as Orca's modifier |
| C | Orca | NVDA | session keys; picture settings; laptop layout with Caps Lock as NVDA's modifier |
| D | Orca | Orca | as C; the session's desktop shortcuts reach the session |

### Steps and what counts as passed

Every step in every combination, unless it names one.

| Step | Passed when |
| --- | --- |
| 1. Connect | The session's screen reader speaks through the local one within 10 seconds after its desktop is ready, without any setting changed by hand. |
| 2. Read by line, word, character; type a sentence; hold an arrow key, then stop | Every text is spoken once and completely by the local voice. Speech stops with the key; nothing old is spoken afterwards. |
| 3. Say all over at least three pages | It goes on without gaps in the text and the cursor stops where speech was interrupted. |
| 4. Faster, slower, another language in the text (A: allow the change of settings at the client; C: language only) | The change is audible; after the session the local voice is as before. |
| 5. Braille: read, pan, routing key, dot input | The display shows the session's text; the cursor goes to the routed cell; typed dots arrive. |
| 6. Switch to a local window and back, three times; full screen and window | The local screen reader speaks local windows only and is silent in the session; no key goes to the wrong side. |
| 7. Caps Lock in the session: as the screen reader's modifier (ten presses), then as an ordinary key; switch to a local window; end the session | As modifier it changes no lock. As ordinary key the session's lock changes once per press. In a local window and after the end no lock is on that the user did not set. |
| 8. Disconnect, connect again | Speech and braille return by themselves. |
| 9. End the session; restart the local screen reader | Local speech and braille as before the first connection. |
| 9a. Restart the local screen reader during a session, then move the focus in the session | Speech of the session returns without connecting again. |
| 10. Stop the screen reader in the session and start it again | Speech returns by itself. |
| 11. C, D: all session keys of the user guide, also without speech | Each does what the guide says; its result is said once. |
| 12. C, D: each picture level | As the guide's table says; with "No picture" a screenshot shows nothing of the session. |

Once per side: update over the previous build, uninstall (the former speech and braille
settings are back), a peer with another protocol version (change `PROTOCOL_VERSION` in
`core/silkthread_core/wire.py` for a test
build: the refusal is said once and names both versions), Orca without the native packages
(speech of incoming sessions works, the list of connections names the missing package).

## Known limits

- NVDA as client: the first announcement of the session waits until NVDA has spoken the title
  of the session window. A cancel from the session does not stop the title: when a minimised
  session window is restored, it arrives before a syllable of the title was heard.
- NVDA as client: after NVDA was restarted while the session window has the focus, keys can go
  to the local NVDA until the user switches to another window and back. SilkThread does not
  handle these keys. Probable cause: Windows asks the keyboard hook installed last first, and
  that is NVDA's until the remote desktop client installs its own again. Not yet compared with
  SilkThread disabled.
- Orca in the session: if somebody ends SilkThread's BRLTTY alone with SIGTERM, its message
  that it stopped is on the display for about three seconds, until the replacement runs.
- NVDA: SilkThread does not start when `operatingMode` in section `[silkThread]` of `nvda.ini`
  was set by hand to a value above 3; SilkThread itself never stores one.

## Points to check on real NVDA

Not covered by the automated tests; they come on top of the matrix.

| Subject | Check | Expected |
| --- | --- | --- |
| Installation | Install the built add-on file in NVDA 2026.3 and restart. | Installs and loads without an error in the log; settings panel opens. |
| Registration | Open a session with Microsoft Remote Desktop, leave NVDA, start it again, uninstall the add-on. Settings panel and diagnostics report. | Registration under the current user is made and removed; the report opens. |
| Names | Settings dialog, synthesizer list, braille display list, a new configuration file. | Category "SilkThread"; "SilkThread remote speech" and "SilkThread remote braille"; section `[silkThread]`; old `[rdAccess]` settings are not read. |
| Names | Sessions in both directions with the other side on the same version. | Pipes `RdPipe_SILKTHREAD-*`; speech, braille, routing, Caps Lock and the connection messages work. Whether RD Pipe and xrdp carry the longer channel names is untested. |
| Old add-ons | Start NVDA with RDAccess or RD Access Orca Mod active next to SilkThread; install SilkThread while one of them is active; then remove the old one and restart. | A message names the old add-on and says only one may run; SilkThread's settings category, drivers and registration are absent; after the restart it works. |
| Other version | Connect to a computer whose side has another protocol version. | The refusal is announced once, naming both sides' software. |
| Old products | NVDA with SilkThread at one end; RD Access Orca Mod, RDAccess or Orca Remote at the other, in both roles. | The client's side says which product the other computer has, once; no repeated "connected" and "disconnected". A server with SilkThread keeps its local speech. An RDAccess client says nothing (known limit). |
| Translations | NVDA in German and in English: settings category, messages, drivers, diagnostics, add-on store entry. | All texts in the language of NVDA, none names an old add-on except the notice about it; accelerator keys in the settings panel do not collide. |
| Documents | NVDA in German, in English and in a third language: add-on store, installed add-ons, SilkThread, Help; settings page of SilkThread, "Open changelog". | The guide and the changelog open in the browser, in German for a German NVDA, otherwise in English. |
| Package | On x64 and ARM64 Windows: install the built `.nvda-addon` in NVDA 2026.3, open a session with outgoing support, then uninstall. | NVDA accepts the package; RD Pipe registers and loads in the remote desktop client; after removal its registration is gone. |
| Caps Lock | NVDA in the session, Orca client with Caps Lock synchronisation on: toggle Caps Lock in the session (desktop and laptop layout, also as NVDA modifier), then switch between windows and to full screen. | The local lock follows while the session window is active and returns to its former state on leaving; the session state does not flip on focus changes. |
| Caps Lock | The same with the synchronisation off in the session's NVDA. | No state is sent; local and session lock are independent as before. |
| Caps Lock | Orca in the session, NVDA client, mstsc started once from the Explorer and once from the program whose window is used next (a console, a file manager): Caps Lock as Orca's modifier and as an ordinary key; then go to a local window; end the session with and without going to a local window first. | In a local window and one second after the end the local lock has the state of the session. If the session window still has the focus then, the lock stays as it is (known limit). |
