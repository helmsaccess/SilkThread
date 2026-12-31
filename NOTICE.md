# Notices

SilkThread is free software: you can redistribute it and/or modify it under the terms of
the GNU General Public License as published by the Free Software Foundation, either
version 2 of the License, or (at your option) any later version. It comes without any
warranty. See `LICENSE`.

## Code taken over

| Origin | Copyright | Licence |
| --- | --- | --- |
| RDAccess and RD Access Orca Mod | 2023–2026 Leonard de Ruijter; 2026 Emanuel Helms | GPL-2.0-or-later |
| Orca Remote | 2026 Emanuel Helms | GPL-2.0-or-later |

Files taken over keep their copyright lines. Translations keep their translators' headers.

## Shipped with the NVDA add-on

RD Pipe (`rd_pipe.dll`), Leonard de Ruijter, GNU Affero General Public License version 3
(`LICENSES/AGPL-3.0.txt`), source at <https://github.com/leonardder/rd_pipe-rs>. It is a
separate program that the remote desktop client loads; the add-on talks to it through
named pipes. Unmodified binaries of release `v1.1.0` are in `nvda/third_party/rd_pipe/`
and in `dll/` of the add-on, each with its licence and origin.

## Used, not shipped

Orca (LGPL-2.1-or-later), NVDA (GPL), Speech Dispatcher, BRLTTY (LGPL-2.1-or-later),
FreeRDP and xrdp (Apache-2.0). The native parts are built against BRLTTY and FreeRDP
headers. A binary that links with Apache-2.0 code is distributed under GPL version 3 or
later, which "version 2 or later" permits.

`nvda/addon` and `nvda/tests` are taken from RD Access Orca Mod 2.0.5-orca.29 (commit
`4988693`).
`orca/src`, `orca/extension`, `orca/native` and `orca/tests` are taken from Orca Remote 0.6.3
(commit `8393af1`).
