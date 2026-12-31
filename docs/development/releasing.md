# Versions and releases

The rules for versions, file names, the changelog and releases. The build and
`tools/check_release.py`, which `tools/check.py` runs, enforce what is marked with "enforced".

## Version

`VERSION` is the only place where a version is maintained. It holds one line:

| Channel | `VERSION` | `updateChannel` in NVDA's manifest | Meaning |
| --- | --- | --- | --- |
| Development | `X.Y.Z-dev.N`, `Y` odd | `dev` | build `N` on the way to the release `X.(Y+1).0` |
| Release | `X.Y.Z`, `Y` even | `None` | exists only in the commit that is tagged `vX.Y.Z` |

- An odd `Y` (0.7, 0.9, 0.11) is a development line: always with `-dev.N`, never released, never
  tagged. An even `Y` (0.8, 0.10) is a release line: never with `-dev.N` (both enforced).
- The first release is 0.8.0. The order is `0.7.0-dev.1`, `0.7.0-dev.2`, …, `0.8.0`,
  `0.9.0-dev.1`, …, `0.10.0`.
- A correction such as `0.8.1` has no development version of its own. How it is built and tested
  is the maintainer's decision when the first one is needed.
- The maintainer decides `X.Y.Z`, the change to a release and every tag.
- A development line starts with `-dev.1`. Raise `N` in the commit that makes another build for
  somebody to install; unchanged sources keep it. Package managers order builds by `N`, so a
  build with the same `N` and another commit may count as older.
- After a release, `VERSION` becomes the next odd line with `-dev.1`: after `0.8.0` it is
  `0.9.0-dev.1`.
- The build adds the commit: `X.Y.Z-dev.N+<commit>`, the first eight digits. This is the **build
  version** below. It tells any two builds apart.
- `tools/build.py` refuses a checkout with uncommitted or untracked files (enforced). The
  parts it is made of can be run on such a checkout for tests; they add `.dirty`.

There are no beta versions or release candidates: NVDA's add-on template knows only `None` and `dev`,
"beta" is a channel that is chosen when an add-on is submitted to NVDA's store, and in RPM and dpkg
`~beta.N` would sort before `~dev.N`. If the add-on goes to the store, decide on it again.

## Names

Example: release 0.8.0, and development build 2 of 0.7.0 from commit `1a2b3c4d`.

| What | Release | Development build | Value from |
| --- | --- | --- | --- |
| NVDA add-on, file | `SilkThread-NVDA-0.8.0.nvda-addon` | `SilkThread-NVDA-0.7.0-dev.2+1a2b3c4d.nvda-addon` | build version |
| NVDA add-on, `version` in `manifest.ini` | `0.8.0` | `0.7.0` | `X.Y.Z` |
| NVDA add-on, `updateChannel` in `manifest.ini` | `None` | `dev` | channel |
| NVDA add-on, settings page, log at start, diagnostics report | `0.8.0` | `0.7.0-dev.2+1a2b3c4d` | build version |
| Installer for Orca, file | `SilkThread-Orca-0.8.0.run` | `SilkThread-Orca-0.7.0-dev.2+1a2b3c4d.run` | build version |
| `silkthread-setup --version` | `SilkThread 0.8.0` | `SilkThread 0.7.0-dev.2+1a2b3c4d` | build version |
| Orca extension, `VERSION` in Orca's list of extensions | `0.8.0` | `0.7.0-dev.2+1a2b3c4d` | build version |
| Source of the native parts, file and directory in it | `SilkThread-native-0.8.0.tar.gz` | `SilkThread-native-0.7.0-dev.2+1a2b3c4d.tar.gz` | build version |
| Documentation, file and directory in it | `SilkThread-documentation-0.8.0.zip` | `SilkThread-documentation-0.7.0-dev.2+1a2b3c4d.zip` | build version |
| User guide and changelog, title and first line | `0.8.0` | `0.7.0-dev.2+1a2b3c4d` | build version |
| RPM (`silkthread-freerdp`, `silkthread-brltty`) | `silkthread-freerdp-0.8.0-1.leap16.1.x86_64.rpm` | `silkthread-freerdp-0.7.0~dev.2+1a2b3c4d-1.leap16.1.x86_64.rpm` | build version, `-` as `~` |
| deb | `silkthread-freerdp_0.8.0-1~local_amd64.deb` | `silkthread-freerdp_0.7.0~dev.2+1a2b3c4d-1~local_amd64.deb` | as RPM |
| Arch package | `silkthread-freerdp-0.8.0-1-x86_64.pkg.tar.zst` | `silkthread-freerdp-0.7.0~dev.2+1a2b3c4d-1-x86_64.pkg.tar.zst` | as RPM |
| Text a side names itself with to the other | `SilkThread NVDA 0.8.0` | `SilkThread NVDA 0.7.0-dev.2+1a2b3c4d` | build version |
| Git tag, title of the release | `v0.8.0`, `SilkThread 0.8.0` | none | `VERSION` |

The part after the release number `1` is the distribution: `leap16.1` and `tumbleweed` for the
packages in the installer, `local` for those it builds on the user's computer. 0.8.0 is higher than
every build of 0.7.0, so a release replaces the development builds before it.

### Why NVDA's manifest has no build

What NVDA itself requires (source of NVDA 2026.3):

| Rule | Source |
| --- | --- |
| `name`, `summary`, `author` and `version` must be there, or the add-on is refused. `version` is any text; `major.minor.patch` is a "suggested convention". | `addonHandler/__init__.py`, `AddonManifest.configspec` |
| `minimumNVDAVersion` and `lastTestedNVDAVersion` are API versions, the first not above the second. | same, `validate_apiVersionString`, `_validateApiVersionRange` |
| Unknown fields are ignored, `updateChannel` among them: it is not in the specification and nothing in NVDA reads it. | same, `AddonManifest.__init__` |
| An add-on installed from a file has the channel "External" in the store's list, whatever its manifest says. Only the store's own data names stable, beta or dev. | `addonStore/models/addon.py`, `_createGUIModelFromManifest`; `addonStore/dataManager.py` |
| The package is a zip file. Its name is not read; the extension `nvda-addon` ties it to NVDA. NVDA's own function for packing names it `<name>-<version>.nvda-addon`. | `AddonBundle.__init__`, `createAddonBundleFromPath`; `config/registry.py` |
| Installing never compares which version is newer. NVDA asks before it replaces an installed add-on; with equal text it says that the version "appears to be already installed". | `gui/addonGui.py`, `installAddon` |
| Strings in quotes, UTF-8, `doc/<language>/<docFileName>`, `locale/<language>/manifest.ini` | developer guide, "Packaging Code as NVDA Add-ons" |

What only the add-on store requires: `version` as `major.minor` or `major.minor.patch`, higher
than before and not shared between channels; `https://` in `url`; released API versions; a
download address that ends in `.nvda-addon` (developer guide, "Available Fields"; submission
guide of `nvaccess/addon-datastore`; `_validate/validate.py` of
`nvaccess/addon-datastore-validation`).

`0.7.0-dev.2+1a2b3c4d` would therefore load, but NVDA could no longer compare it with a version in
the store (`addonStore/models/status.py`: "unknown"). The plain number fits every rule and the
file name, the settings page and the log name the build. Its odd second number says that it is a
development version. Consequence: over an installed development build NVDA says "appears to be
already installed" for the next one of the same line; answer yes.

## Documents for users

`tools/build_docs.py` makes the web pages `guide.html` and `changelog.html` in `en` and `de` from
`docs/user` and the changelogs. They need no other file and no network. The tests build every
file below and fail if a page is missing or has another version (enforced).

| File | Pages | Opened by |
| --- | --- | --- |
| NVDA add-on | `doc/<language>/` | guide: Help in NVDA's add-on store, installed add-ons (`docFileName`). Changelog: button on SilkThread's settings page |
| Installer for Orca | `silkthread/doc/<language>/`, installed with the extension | buttons in the list of remote connections |
| Documentation ZIP | `<language>/` | the user |

NVDA chooses its own language, then the language without the country, then English
(`Addon.getDocFilePath`). The Orca side does the same with the languages of the session. NVDA's
store shows `changelog` of the manifest ("What's new") only for add-ons that it installed itself
(`gui/addonStoreGui/viewModels/store.py`), hence the button.

No other document of the repository is shipped, except licences, `NOTICE.md` and the notes that
belong to RD Pipe and to the source of the native parts.

### The update channel

`updateChannel` comes from NVDA's official add-on template (`manifest.ini.tpl`; `buildVars.py`: `None`
for stable, `dev` for development releases). The Add-on Updater add-on, which is no longer
maintained, read it. SilkThread sets it so that the manifest itself says what a build is; it also
appears in SilkThread's diagnostics report. Orca's extensions have no such field: the text in
`VERSION` contains `-dev.N`.

## Changelog

[CHANGELOG.md](../../CHANGELOG.md) in English and
[CHANGELOG.de.md](../../CHANGELOG.de.md) in German have the same sections and entries.

- The first section is `## Unreleased` (`## Unveröffentlicht`), then `## X.Y.Z (YYYY-MM-DD)`, the
  newest first (enforced).
- A change that users notice adds or changes an entry there, in both files and in the same
  commit. Entries say what is different for the user, one bullet each. Internal changes are left
  to git.
- For a release, the entries move into the section of the version, reduced to what changed since
  the release before; "Unreleased" stays as an empty section (enforced).
- A development build needs entries under "Unreleased", a release build its own section
  (enforced: the build fails without). That section becomes `changelog` in the add-on's
  manifest, English and German, and the English one the start of the text on GitHub
  (`tools/release_notes.py`).

## Release

Every step from 3 on needs the maintainer's explicit approval. The files of a release are exactly:

- `SilkThread-NVDA-X.Y.Z.nvda-addon`
- `SilkThread-Orca-X.Y.Z.run`, with the packages for the tested distributions
- `SilkThread-documentation-X.Y.Z.zip`
- `SilkThread-native-X.Y.Z.tar.gz`
- `SHA256SUMS`

1. On a branch: the [matrix](testing.md#the-matrix-before-a-release) has passed with files of one
   development build; what was not tested is written down.
2. In one commit: `VERSION` goes from `X.Y.Z-dev.N` with the odd `Y` to the next even one
   without `-dev.N`, such as from `0.7.0-dev.5` to `0.8.0`; the changelogs have the section of the
   release with the date, without the note which version it will be; the state in the README and in
   the user guides and the tested systems are right. The commit is merged into `main`.
3. From a clean `main`: `python3 tools/check.py` passes without skipped parts,
   `python3 tools/build.py` builds the five files. Install both products from them once.
4. Show the maintainer the text from `python3 tools/release_notes.py`.
5. The checks on GitHub are green for the commit. Tag it `vX.Y.Z` and push the tag.
6. The release workflow refuses a tag that does not fit `VERSION`, the changelogs or `main`, runs
   checks and build again and publishes the five files with the title `SilkThread X.Y.Z`. Versions
   below 1.0.0 are marked as pre-release and not as latest.
7. Check on GitHub: the tag's commit, title, pre-release mark, text, the five names; download
   the files and compare `SHA256SUMS`.
8. `VERSION` becomes the next odd line with `-dev.1`, such as `0.9.0-dev.1`.

A published tag or file is never replaced; a mistake is corrected with a new version.
