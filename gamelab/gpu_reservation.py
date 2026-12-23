"""Cooperative GPU lease using an existing flock and a fixed markdown slot.

This coordinates participating jobs; it neither stops processes nor prevents
uncooperative GPU use. Callers own their bounded retry policy.
"""
from __future__ import annotations

import fcntl
import json
import os
import stat
import tempfile
from datetime import datetime, timezone
from pathlib import Path


class ReservationError(RuntimeError):
    """Reservation could not be released or its shared state changed."""


def _existing_regular(path: Path, *, writable: bool):
    flags = (os.O_RDWR if writable else os.O_RDONLY) | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
    fd = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ReservationError("Reservation paths must be existing regular files")
        handle = os.fdopen(fd, "r+b" if writable else "rb")
    except BaseException:
        os.close(fd)
        raise
    return handle


def _same_file(handle, path: Path):
    actual, named = os.fstat(handle.fileno()), path.lstat()
    if not stat.S_ISREG(named.st_mode) or (actual.st_dev, actual.st_ino) != (named.st_dev, named.st_ino):
        raise ReservationError("Reservation file identity changed")


class Reservation:
    """Book ``- OWNER`` at markdown line 22 while retaining the GPU flock.

    ``try_acquire`` is nonblocking and returns False for either busy lock or
    booked owner slot. ``release`` is a no-op if unheld. A busy queue during
    release raises ReservationError and retains our GPU FD for caller retry;
    an ownership/format change preserves the queue and closes only our GPU FD.
    """

    EMPTY = {"- (none booked)", "(none booked)"}

    def __init__(self, gpu_lock, queue_file, owner: str, journal_path=None):
        if not isinstance(owner, str) or not owner.strip() or len(owner) > 180 or owner != owner.strip() or len(owner.splitlines()) != 1 or "\0" in owner or owner in self.EMPTY:
            raise ValueError("Use a nonempty single-line owner of at most 180 characters")
        self.gpu_lock, self.queue_file = Path(gpu_lock), Path(queue_file)
        self.owner, self.slot = owner, "- " + owner
        self.journal_path = Path(journal_path) if journal_path is not None else None
        if self.gpu_lock.absolute() == self.queue_file.absolute():
            raise ValueError("GPU lock and markdown queue must be separate files")
        if self.journal_path is not None and self.journal_path.absolute() in {self.gpu_lock.absolute(), self.queue_file.absolute()}:
            raise ValueError("The journal must not replace a reservation file")
        self._gpu = None
        self._empty = None
        self.last_state = {}

    @property
    def held(self):
        return self._gpu is not None

    def _record(self, status):
        value = {"status": status, "owner": self.owner, "held": self.held,
                 "updated_utc": datetime.now(timezone.utc).isoformat()}
        self.last_state = value
        if self.journal_path is None:
            return
        if self.journal_path.is_symlink():
            raise ReservationError("Refuse a symlink journal")
        fd, name = tempfile.mkstemp(prefix="." + self.journal_path.name + ".", dir=self.journal_path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as target:
                json.dump(value, target, indent=2)
                target.write("\n")
                target.flush()
                os.fsync(target.fileno())
            os.replace(name, self.journal_path)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def _read(self, handle):
        _same_file(handle, self.queue_file)
        handle.seek(0)
        lines = handle.read().decode("utf-8").splitlines(keepends=True)
        if len(lines) < 22 or "GPU allocation" not in lines[19]:
            raise ReservationError("Markdown GPU allocation slot has an unexpected format")
        return lines, lines[21].rstrip("\r\n")

    def _replace(self, handle, expected, replacement):
        lines, actual = self._read(handle)
        if actual != expected:
            raise ReservationError("GPU owner changed; leave the other reservation untouched")
        ending = lines[21][len(actual):]
        lines[21] = replacement + ending
        _same_file(handle, self.queue_file)
        handle.seek(0)
        handle.write("".join(lines).encode("utf-8"))
        handle.truncate()
        handle.flush()
        os.fsync(handle.fileno())

    def _close_gpu(self):
        if self._gpu is not None:
            handle, self._gpu = self._gpu, None
            try:
                fcntl.flock(handle, fcntl.LOCK_UN)
            finally:
                handle.close()

    def try_acquire(self):
        if self.held:
            raise ReservationError("This reservation is already held")
        gpu = _existing_regular(self.gpu_lock, writable=False)
        try:
            try:
                fcntl.flock(gpu, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                self._record("gpu_lock_busy")
                return False
            _same_file(gpu, self.gpu_lock)
            with _existing_regular(self.queue_file, writable=True) as queue:
                if os.path.samestat(os.fstat(gpu.fileno()), os.fstat(queue.fileno())):
                    raise ReservationError("GPU lock and markdown queue must be separate files")
                try:
                    fcntl.flock(queue, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    self._record("queue_lock_busy")
                    return False
                _, slot = self._read(queue)
                if slot not in self.EMPTY:
                    self._record("owner_slot_busy")
                    return False
                _same_file(gpu, self.gpu_lock)
                self._replace(queue, slot, self.slot)
                self._gpu, gpu, self._empty = gpu, None, slot
                try:
                    self._record("acquired")
                except BaseException:
                    try:
                        self._replace(queue, self.slot, slot)
                    finally:
                        self._close_gpu()
                    raise
            return True
        finally:
            if gpu is not None:
                gpu.close()

    def release(self):
        if not self.held:
            return
        try:
            queue = _existing_regular(self.queue_file, writable=True)
        except BaseException:
            self._close_gpu()
            self._record("release_file_changed")
            raise
        with queue:
            try:
                fcntl.flock(queue, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                self._record("release_deferred_queue_busy")
                raise ReservationError("Queue writer is busy; GPU lease retained for release retry") from exc
            try:
                self._replace(queue, self.slot, self._empty)
            except BaseException:
                self._close_gpu()
                self._record("release_ownership_or_format_changed")
                raise
            self._close_gpu()
            self._record("released")

    def __enter__(self):
        if not self.try_acquire():
            raise ReservationError("GPU reservation is busy")
        return self

    def __exit__(self, kind, value, traceback):
        try:
            self.release()
        except BaseException as exc:
            if value is None:
                raise
            value.add_note("Reservation release failed: " + str(exc))
        return False
