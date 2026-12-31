# Design

Why SilkThread is built as it is, and what is open. The protocol has its own
[specification](../../protocol/README.md), the installer its own [page](installer.md).

## Two products, one core

`core/silkthread_core/` holds what both sides need in the same way: framing, version check,
messages, limits, language matching, braille actions ([rules](../../core/README.md)). Everything
else depends on the screen reader or the system and exists once per side:

- **Output:** NVDA's speech sequences, synthesizer and braille drivers; for Orca Speech Dispatcher
  (SSIP), BrlAPI and BRLTTY.
- **Transport:** Windows named pipes, WTS channels and the registry; Unix sockets, xrdp and FreeRDP.
- **Settings:** NVDA's configuration, Orca's GSettings. **Translations:** one gettext domain each.
- **Connection watch:** the time limits are the same, the logic is not: Orca runs on GLib or
  threads, NVDA on its own I/O thread.

## Orca side

- One extension with two roles: `IncomingSessions` and `OutgoingSessions` behind one `Extension`,
  so there is one approval, one settings page and one gettext domain, which the installer shares.
  The client role looks for FreeRDP and the add-in only when it is used or its settings are shown.
- Orca 52 is not released. Its development states differ, so the client role checks Orca's code
  for the sleep mode fix (`orca_support`); remove that check with 52.0.
- Orca loads an extension below its own parent package. Modules import the core relatively
  (`..silkthread_core`), and child processes start as `-m _backend.silkthread.<module>`.
- Orca's settings dialog for extensions knows texts and values, but no buttons, and Orca has no
  help entry for extensions. The buttons for the user guide and the changelog are therefore in the
  list of remote connections.
- The server reconnects BrlAPI when the size of the display changes: Orca asks for it only when it
  connects.

### Reconnecting

xfreerdp reconnects (`+auto-reconnect`); without the option nothing of this runs. Its own answer to
FreeRDP's `RetryDialog` callback opens a window that takes the keyboard focus from the session, and
no option turns it off. The add-in therefore puts its own function there, which only logs the
attempt; the session host reads that from the log. The time limit is in `session_guard`. With an
add-in older than the option the session ends as without it.

### Braille of a session

BRLTTY shows its own texts ("no key bindings", the text of the focused field) while no BrlAPI
client fills the display. A thread of the bridge (`braille_filler`) stays connected for the whole
session and fills the display with blanks at the lowest priority; the bridge sends no cells before
that. The display is also without a client while braille is off in Orca, after Orca has ended and
after a restart of BRLTTY, and a filler that comes only then would come too late. It is not in Orca
because it has to outlast Orca's connection and must not hold up Orca's main loop.

The AT-SPI2 screen driver stays, because it types what the user enters on the display. BRLTTY's
driver `no` cannot type and has a text of its own. BRLTTY 6.9 removed its Virtual driver, so there
is no fallback for SilkThread's.

When the user turns braille off in Orca, SilkThread does not turn it on again. The command for the
remote display has no key: Orca's setting covers the usual case, and every default key can collide
with one of Orca's.

## NVDA side

- Python 3.13, NVDA 2026.3 or later. `lastTestedNVDAVersion` rises when a later version was tested.
- NVDA 2027.1 renames Windows constants; `lib/nvdaCompat.py` covers both forms.

### Caps Lock at an NVDA client

The remote desktop window has every press switch the local lock, also when Caps Lock is the screen
reader key of the session and switches nothing there. Windows switches the lock only by an
injected key, which would go into the session while its window has the focus. The client therefore
names `caps_lock` and gives the local lock the reported state when another window gets the focus
and one second after the session ended. The window hands the local state to the session on its
return, so a lock set there is kept. Limits: inside the window the local lock may differ from the
session's; if the window still has the focus one second after the end, the lock stays as it is.

An Orca client can set the local lock while its window is active, so it follows the session there and
restores the state from before on leaving. An NVDA client cannot: a restored local state would go into
the session on the next return and switch the lock there.

### RD Pipe

The add-on ships RD Pipe's released DLL unchanged ([origin](../../nvda/third_party/rd_pipe/README.md)).
Compiled into it are its COM class ID `{D1F74DC7-9FDE-45BE-9251-FA72D4064DA3}`, the registry key
`…\Terminal Server Client\Default\AddIns\RdPipe`, the pipe prefix `RdPipe_` and the log name
`RdPipe.log`. Two add-ons that ship it overwrite each other's registration, so SilkThread detects a
running RDAccess or RD Access Orca Mod, says so and stays inactive.

An own build under SilkThread's names, x64 and ARM64X, would end this restriction. It is AGPL-3.0:
its source has to be published with the release.

## Earlier products at the other end

RDAccess, RD Access Orca Mod and Orca Remote use the speech channel `NVDA-SPEECH`. The client
accepts it and the server tries it, for the first message only, to name the other product in the
refusal. No message of an old protocol is implemented. Not covered: an RDAccess client with a
SilkThread server, which cannot read the message and stays silent.

## Licences

[NOTICE](../../NOTICE.md) lists what is taken over and shipped. Files taken over keep their
copyright lines. FreeRDP, WinPR and xrdp are Apache-2.0, which does not fit GPL version 2 alone: the
binaries that link to them are distributed under version 3 or later.

## Open

1. The [matrix](testing.md#the-matrix-before-a-release) on real desktops.
2. Before the repository becomes public: check the history and every file for private names and
   paths. On GitHub: protect `main` (pull request, required checks, no force push) and `v*` tags,
   read-only default token, private vulnerability reporting. Neither workflow has run yet.
3. The ready-made packages have to move to the openSUSE releases that have Orca 52.
4. Later: the own build of RD Pipe.
