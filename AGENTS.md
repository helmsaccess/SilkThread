# Working in SilkThread

Rules for contributors and agents. Each rule has one place; this file links the others.

## Map

- `core/`: the only copy of code both add-ons use. Read `core/README.md` before changing it.
- `protocol/`: specification and example data. A protocol change updates the specification,
  the examples, both sides and the protocol version in one change.
- `nvda/`: SilkThread for NVDA; NVDA conventions (tabs, camelCase), Python 3.13.
- `orca/`: SilkThread for Orca (extension, installer, native parts); PEP 8, Python 3.11 syntax.
- `tools/`, `tests/`: build and check entry points, core and package tests; the tests of each
  side are in its directory.

## Documentation

| Subject | Place |
| --- | --- |
| Requirements and installation | `README.md`; details in the user guide `docs/user/{en,de}/guide.md` |
| **Versions, file names, changelog, releases** | [docs/development/releasing.md](docs/development/releasing.md) |
| Tests, containers, the matrix on real desktops | [docs/development/testing.md](docs/development/testing.md) |
| The `.run` installer | [docs/development/installer.md](docs/development/installer.md) |
| FreeRDP add-in, BRLTTY driver, their packages | [docs/development/native-packages.md](docs/development/native-packages.md) |
| Design decisions, open work | [docs/development/design.md](docs/development/design.md) |
| Protocol | `protocol/README.md` |

Documentation is in English; the user guide and the changelog are also in German. UI texts are
English in the source and translated into German. German is only for these translations; names of
files, directories, identifiers, keys, channels and versions, log and build output are English, and
a file per language has the code `de` or `en` in its path or name. Update what a change makes wrong
in the same commit. Documents describe the present state; plans that are done and logs are deleted,
git keeps them. Users get only `docs/user` and the changelogs, as web pages that the build makes.

## Rules

- Supported are Orca 52 or later and NVDA 2026.3 or later; no code for older versions.
- Write the smallest change that covers real use; no code for cases nobody can reach.
- Something both sides need goes into `core/`; never keep two copies of it.
- No compatibility code and no settings migration for other or earlier products: detect a
  peer or add-on that does not fit and say so.
- The product is called SilkThread wherever a user sees a name.
- Peer data is untrusted: validate a message completely before using it, never log its content.
- Never block NVDA's or Orca's main loop. Keep output accessible by speech and braille.
- Never commit credentials, private paths, or names of private hosts, networks and users.
- Text and code carry no remark about AI tools or assistance: not in commits, code,
  documentation, pull requests, issues or release texts.

## Versions and changelog

Read [releasing.md](docs/development/releasing.md) before touching `VERSION`, a file name or a
changelog; do not invent a form. In short: the version is only in `VERSION`; an odd second number
(0.7, 0.9) is a development version, always with `-dev.N` and never released, an even one (0.8,
0.10) a release; the first release is 0.8.0; a change that users
notice has an entry under "Unreleased" in `CHANGELOG.md` and `CHANGELOG.de.md` in the same commit;
files to pass on come from `python3 tools/build.py` on a clean commit.

## Checks

- `python3 tools/check.py` before every commit; name what it reports as skipped.
- `python3 tools/build.py` after changes to packaging, the installer or the native parts.
- Changes that a user can hear or feel need the affected directions of the matrix in
  `docs/development/testing.md` on real desktops. State what was not tested.
- Wait for a job by its process ID (`tail --pid=<pid> -f /dev/null`) or a file it writes last, with
  a time limit; never with `pgrep -f <text>`, which finds itself. End only processes and
  containers of your own, and remove them when done.

## Changes and approval

- Work on a branch; `main` changes only by pull request with passing checks. Commits and pull
  requests in English, one topic each. Never rewrite pushed history.
- These need the maintainer's explicit instruction, each time: a new `X.Y.Z`, setting `VERSION` to
  a release, tags, releases, pushes to GitHub, any other publication, and texts for other
  projects. Show the exact text of whatever is to be published before.
