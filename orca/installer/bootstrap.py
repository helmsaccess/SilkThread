#!/usr/bin/env python3
"""The installer of SilkThread for Orca @VERSION@.

One file for every distribution. This part unpacks the payload;
silkthread_installer/install.py in it does the work.
"""

import base64
import hashlib
import io
import sys
import tempfile
import zipfile
from pathlib import Path

ARCHIVE_SHA256 = "@SHA256@"
PAYLOAD = b"@PAYLOAD@"


def main() -> int:
    if sys.version_info < (3, 11):  # noqa: UP036 - checked here for whoever starts it
        print("SilkThread needs Python 3.11 or later.", file=sys.stderr)
        return 1
    data = base64.b64decode(PAYLOAD)
    if hashlib.sha256(data).hexdigest() != ARCHIVE_SHA256:
        print("This file is damaged. Download it again.", file=sys.stderr)
        return 1
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        with tempfile.TemporaryDirectory(prefix="silkthread-") as directory:
            archive.extractall(directory)
            # The payload is copied as it is.
            sys.dont_write_bytecode = True
            for name in ("native", "silkthread/_backend", "."):
                sys.path.insert(0, str(Path(directory, name)))
            from silkthread_installer import install

            return install.main("@VERSION@", Path(__file__))


if __name__ == "__main__":
    raise SystemExit(main())
