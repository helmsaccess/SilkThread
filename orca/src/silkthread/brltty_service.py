# SilkThread
# Copyright 2026 Emanuel Helms <emanuel@helmsaccess.de>
# SPDX-License-Identifier: GPL-2.0-or-later
"""Own only the user's private BRLTTY child, never the system service/devices."""

from __future__ import annotations

import os
import secrets
import socket
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from .braille_engine import Geometry
from .braille_filler import BrailleFiller
from .braille_runtime import BrailleStatus, EndpointInfo


class BrlttyService:
    def __init__(
        self,
        status: BrailleStatus,
        device: Path,
    ) -> None:
        if os.geteuid() == 0:
            raise PermissionError("User-session BRLTTY service required")
        self.status = status
        self.device = device
        self.process: subprocess.Popen[bytes] | None = None
        self.filler: BrailleFiller | None = None
        self.geometry: Geometry | None = None
        self.port = 0
        self.ready = False
        self.stop_deadline: float | None = None
        self.next_filler = 0.0
        self.retry_at = 0.0
        self.startup_deadline = 0.0
        self.last_error = ""
        self._prepare_directory()

    def _prepare_directory(self) -> None:
        self.status.work.mkdir(mode=0o700, exist_ok=True)
        info = self.status.work.stat(follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise PermissionError("Unsafe private BRLTTY directory")

    def _spawn(self, geometry: Geometry) -> None:
        temporary: str | None = None
        try:
            fd, temporary = tempfile.mkstemp(prefix="key-", dir=self.status.work)
            with os.fdopen(fd, "wb") as stream:
                stream.write(secrets.token_bytes(32))
            os.replace(temporary, self.status.auth)
        finally:
            if temporary:
                try:
                    os.unlink(temporary)
                except FileNotFoundError:
                    pass
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            self.port = reservation.getsockname()[1]
        if self.port <= 4101:
            raise RuntimeError("Unexpected private BrlAPI port")
        host = "127.0.0.1:" + str(self.port - 4101)
        work = self.status.work
        command = [
            "brltty",
            "-n",
            "-q",
            "-e",
            "-f",
            "/dev/null",
            "-b",
            "st",
            "-x",
            "a2",
            "-s",
            "no",
            "-d",
            str(self.device),
            "-A",
            "host=" + host + ",auth=keyfile:" + str(self.status.auth),
            "-W",
            str(work),
            "-U",
            str(work),
            "-P",
            str(work / "pid"),
            "-F",
            str(work / "preferences"),
            "-t",
            "auto",
            "-M",
            "1",
        ]
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.geometry = geometry
        self.ready = False
        self.next_filler = 0.0
        self.startup_deadline = time.monotonic() + 8
        self.last_error = ""

    def _stop_filler(self) -> None:
        if self.filler is not None:
            self.filler.stopped.set()
            self.filler = None

    def tick(self, geometry: Geometry | None, connected: bool) -> bool:
        now = time.monotonic()
        if self.process is not None and geometry is not None and geometry != self.geometry:
            # BRLTTY's regular driver restart handles resized native displays.
            # Keep its authenticated API endpoint stable for Orca's size poller.
            self.geometry = geometry
            self.ready = False
            self._stop_filler()
            self.next_filler = now
            self.startup_deadline = now + 8
        if self.process is not None and (
            geometry is None
            or self.stop_deadline is not None
            or (not self.ready and now > self.startup_deadline)
        ):
            self.ready = False
            self._stop_filler()
            if self.stop_deadline is None:
                self.process.terminate()
                self.stop_deadline = now + 1
            if self.process.poll() is None and now >= self.stop_deadline:
                self.process.kill()
        if self.process is not None and self.process.poll() is not None:
            code = self.process.returncode
            self._stop_filler()
            self.process = None
            self.geometry = None
            self.ready = False
            if self.stop_deadline is None:
                self.last_error = "BRLTTY exited (" + str(code) + ")"
                self.retry_at = now + 2
            self.stop_deadline = None
        if geometry is None:
            return False
        if self.process is None and now >= self.retry_at:
            self._spawn(geometry)
        if self.process is None or self.stop_deadline is not None or not connected:
            return False
        if self.filler is not None:
            was_ready, self.ready = self.ready, self.filler.answers(now)
            if was_ready and not self.ready:
                self.startup_deadline = now + 8
            if not self.filler.is_alive():
                self.filler = None
                self.next_filler = now + 0.5
        if self.filler is None and now >= self.next_filler:
            self.filler = BrailleFiller(self.port, self.status.auth, geometry[0] * geometry[1])
            self.filler.start()
        return self.ready

    def publish(self, ready: bool) -> None:
        process = self.process
        if ready and process is not None and process.poll() is None and self.geometry is not None:
            self.status.publish(
                EndpointInfo(self.port, process.pid, *self.geometry, self.status.auth)
            )
        else:
            self.status.publish(None)

    def close(self) -> None:
        self.status.publish(None)
        self._stop_filler()
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=1)
            self.process = None
        try:
            self.status.auth.unlink()
        except FileNotFoundError:
            pass
