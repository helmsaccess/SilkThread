# Native parts of SilkThread for Orca

Two small libraries in C. The `.run` installer brings or builds them as packages; this page is for
building by hand. Both are optional: without the FreeRDP add-in no sessions can be opened from this computer, without the BRLTTY driver
sessions on this computer have no braille; everything else works. Which packages exist and
why there is no single binary for all: [native packages](../../docs/development/native-packages.md).

## Building from source

Needs a C compiler, meson, pkg-config, the headers of FreeRDP 3 and, for the driver, those
of BRLTTY. From the release's `SilkThread-native-<version>.tar.gz` or `SilkThread-Orca-<version>.run --extract DIR` (a checkout
lacks `VERSION` and `LICENSE` in this directory; `tools/build_native.py` makes the archive):

```sh
meson setup build
meson compile -C build
sudo meson install -C build     # DESTDIR is respected
```

meson builds what it finds the headers for; `-Dfreerdp=enabled` or `-Dbrltty=enabled` makes a
missing part an error. The add-in goes to the `plugindir` of `freerdp3.pc`, the driver to
the `drivers_directory` of `brltty.pc` or `<libdir>/brltty`. `-Dfreerdp_plugin_dir` and
`-Dbrltty_driver_dir` override them (Debian and Ubuntu: `-Dbrltty_driver_dir=/usr/lib/brltty`).

Arch has BRLTTY's driver headers in `brltty`, Fedora in `brlapi-devel`; most distributions lack
them. There, take the source of exactly the installed BRLTTY version (`brltty -V`), best the
distribution's own source package, configure it, and name it:

```sh
(cd brltty-6.9.1 && ./configure --disable-api --disable-x --disable-gpm \
    --disable-speech-support --disable-i18n)          # needs tcl
meson setup build -Dbrltty_source=$PWD/brltty-6.9.1
```

Build the driver again when the distribution updates BRLTTY.

## `freerdp/`: channel add-in

`libsilkthread-client.so` (`xfreerdp /dvc:silkthread`) accepts the two channels of the
[protocol](../../protocol/README.md) in FreeRDP 3 and connects each with the socket of the
SilkThread client process of the same user (`$XDG_RUNTIME_DIR/silkthread/client-*.sock`).
Without that process it refuses the channel, so that the remote screen reader keeps its own
output. It passes the data through unread.

## `brltty/`: braille driver

`libbrlttybst.so` (code `st`) stands for the braille display of the connected computer in a
private BRLTTY of the session. Orca keeps using BrlAPI; translation, focus and routing stay
in Orca and BRLTTY. The braille bridge, a Python process in the session, offers a private
Unix socket once the size of the display is known. The driver checks path and peer
credentials for the same user and refuses root.

- Greeting: `STB1`, then columns and rows as little-endian `uint16`; at most 512 cells and
  16 rows.
- Output: `D`, the number of cells as `uint16`, then the dot patterns.
- Input: `K`, the number of the action (`uint8`), its argument (`uint16`). Only the actions
  of the protocol exist; arbitrary BRLTTY commands cannot be sent.

All operations have time limits. A changed channel or size restarts the driver.
