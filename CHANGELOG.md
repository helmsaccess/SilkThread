# Changelog

What users notice, by version; the rules are in
[Versions and releases](docs/development/releasing.md). German: [CHANGELOG.de.md](CHANGELOG.de.md).

## Unreleased

Will be released as 0.8.0.

- First version of SilkThread. It replaces RDAccess, RD Access Orca Mod and Orca Remote, whose
  settings are not taken over. Remove or disable them first.
- SilkThread for Orca is one extension for both directions. Its installer is one `.run` file for
  all distributions. It asks which functions you want, installs the packages they need and builds
  SilkThread's own packages where it has none ready.
- SilkThread for Orca can reconnect an outgoing session after a network interruption ("Reconnect
  automatically", off by default). Orca says when the connection is interrupted and when it is back.
- NVDA: speech and braille of a remote session come back by themselves after NVDA's configuration was
  reverted (NVDA+Ctrl+R).
- NVDA: the setting "Enable Microsoft Remote Desktop support" is gone. Outgoing remote sessions are
  switched on and off only in the list at the top of SilkThread's settings.
- NVDA: in SilkThread's settings, the button for the connection component's log no longer covers the
  check box for switching to remote speech.
- NVDA: the letters for the Alt key in SilkThread's settings no longer clash with those of NVDA's
  settings dialog. The page fits into the dialog without scrolling sideways.
- User guide and changelog come with both products, in English and German. NVDA: Help in the add-on
  store and a button on the settings page. Orca: buttons in the list of remote connections.
