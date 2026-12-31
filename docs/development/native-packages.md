# Packages of the native parts

SilkThread for Orca has two compiled parts, each in a package of its own. The
[installer](installer.md) has them ready-made for the tested distributions and builds them
elsewhere.

## What they are bound to

| | FreeRDP add-in `libsilkthread-client.so` | BRLTTY driver `libbrlttybst.so` |
| --- | --- | --- |
| Needed for | sessions opened from this computer | braille of sessions on this computer |
| Links against | `libwinpr3.so.3`, libc (2.34 or later in the RPMs) | libc only; uses functions of the BRLTTY that loads it |
| Interface | FreeRDP's public channel interface; the library version `.so.3` stands for all of FreeRDP 3 | BRLTTY's internal driver structures; no promise between versions |
| On a mismatch | the package manager refuses another major version | BRLTTY logs "driver version mismatch" and **loads the driver all the same** |
| Directory | `plugindir` in `freerdp3.pc`: `/usr/lib64/freerdp3`; Debian `/usr/lib/<triplet>/freerdp3`; Arch `/usr/lib/freerdp3` | `/usr/lib64/brltty`; Debian and Arch `/usr/lib/brltty` |

Measured on 31 December 2026 in containers:

- The add-in built on Leap 16.1, Tumbleweed or Fedora 44 was found and loaded by the
  FreeRDP of the others (3.34.1 and 3.34.2). One RPM for both families would work.
- The driver built for BRLTTY 6.9.1 passed the braille check with 6.8 and the other way
  round, after the package dependency was overridden. That is luck, not an interface: a
  changed structure would crash BRLTTY or give wrong output, and nothing would refuse it.

## Decision

Every ready-made package is built on the distribution release it is for, and the driver's
package requires exactly the BRLTTY version it was built with. What serves all families are the
recipes (RPM, Debian, Arch), which only wrap the meson build of one source. `build_packages.py`
runs them, in the containers of the release build and on the user's computer alike.

| Level | Distributions |
| --- | --- |
| Ready-made in the installer, tested | openSUSE Leap 16.1, Tumbleweed (x86_64) |
| Recipe built in a container by the check workflow | also Fedora 44, Debian 13, Arch |
| meson by hand | everything else, see `orca/native/README.md` |

None of these distributions has Orca 52 yet (31 December 2026: Leap, Tumbleweed and Arch
51.2, Fedora 50.3). The ready-made packages have to move to the openSUSE releases that do.

A project in the Open Build Service could rebuild the packages on each update of BRLTTY and offer
a signed repository. It needs an account and somebody who watches it, so it is not part of 0.8.0.

## Building

`python3 tools/build.py` builds the ready-made ones with everything else.
`python3 tools/build_native.py fc44` (or `leap16.1`, `tumbleweed`, `deb13`, `arch`) builds one into
`build/packages/`. Both start `tools/native_package.sh` in a fresh container of the distribution.
It takes BRLTTY's headers from the distribution's packages as
[described for the installer](installer.md#brlttys-headers). The time compiled into the driver is
fixed: two builds on the same system give identical libraries.

## Checked in containers

31 December 2026. "Loads": `freerdp_load_channel_addin_entry` finds the add-in at its place.
"Braille": `orca/tests/container/check_braille.py` through the real BRLTTY and BrlAPI: size of
the display, cells and every input action.

| Distribution | FreeRDP | BRLTTY | Built as | Add-in | Driver |
| --- | --- | --- | --- | --- | --- |
| openSUSE Leap 16.1 | 3.34.1 | 6.9.1 | RPM | loads | braille passes |
| openSUSE Tumbleweed | 3.34.1 | 6.9.1 | RPM | loads | braille passes |
| Fedora 44 | 3.34.2 | 6.8 | RPM | loads | braille passes |
| Debian 13 | 3.15.0 | 6.7 | deb | loads | braille passes |
| Arch | 3.35.0 | 6.9.1 | meson | loads | braille passes |

Only x86_64 was built. A whole session through the add-in ran on Tumbleweed only.
