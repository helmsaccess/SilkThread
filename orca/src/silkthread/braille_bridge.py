# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""User-session coordinator for the native Orca/BRLTTY to NVDA RDP bridge."""

from __future__ import annotations

import argparse
import os
import signal
import threading
from types import FrameType

from ..silkthread_core.wire import BRAILLE_CHANNEL
from .braille_engine import BrailleEngine
from .braille_runtime import BrailleStatus
from .brltty_service import BrlttyService
from .native_braille import NativeEndpoint
from .transport import XrdpChannel


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-pid", type=int)
    args = parser.parse_args()
    if args.parent_pid is not None and (args.parent_pid <= 0 or args.parent_pid != os.getppid()):
        parser.error("Expected the launching Orca process as parent")
    # BrlAPI derives the terminal of a client from it. An empty path is the root, below all others.
    os.environ["WINDOWPATH"] = ""
    status = BrailleStatus()
    native = NativeEndpoint(status.health.directory, status.health.display)
    service: BrlttyService | None = None
    engine: BrailleEngine | None = None
    stopped = threading.Event()

    def stop(_signal: int, _frame: FrameType | None) -> None:
        stopped.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        service = BrlttyService(status, native.path)
        engine = BrailleEngine(
            lambda: XrdpChannel(BRAILLE_CHANNEL),
            native,
            status=service.publish,
            service=service.tick,
        )
        engine.start()
        while not stopped.wait(0.2):
            if args.parent_pid is not None and os.getppid() != args.parent_pid:
                break
            if not engine.thread.is_alive():
                raise RuntimeError("Braille transport stopped")
    finally:
        if engine is not None:
            engine.close()
        else:
            native.shutdown()
        if service is not None:
            service.close()
        status.publish(None)


if __name__ == "__main__":
    main()
