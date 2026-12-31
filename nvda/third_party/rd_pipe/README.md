# RD Pipe

RD Pipe (`rd_pipe.dll`) is the library the remote desktop client loads to connect the
virtual channels with NVDA. It is written by Leonard de Ruijter and licensed under the
GNU Affero General Public License version 3.

| | |
| --- | --- |
| Source | <https://github.com/leonardder/rd_pipe-rs> |
| Version | release `v1.1.0` |
| `x64/rd_pipe.dll` | the release's x64 build |
| `arm64/rd_pipe.dll` | the release's ARM64X build, for ARM64 Windows |

The files are unmodified copies taken from RD Access 2.0.5-orca.29; `SHA256SUMS` names
their digests. The build refuses a file that does not match. The add-on contains these
files, this note and the licence text in `dll/`.

To update, take `x64/rd_pipe.dll` and `arm64x/rd_pipe.dll` from the upstream release
archive, then change the version above and `SHA256SUMS`.
