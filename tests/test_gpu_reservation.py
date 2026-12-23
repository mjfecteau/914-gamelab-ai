"""Actual local-file flock tests; no GPU or remote workload is touched."""
import fcntl
import json
import os
import stat
import tempfile
import unittest
from pathlib import Path

from gamelab.gpu_reservation import Reservation, ReservationError


def markdown(slot="- (none booked)", newline="\n"):
    lines = ["unchanged " + str(i) for i in range(26)]
    lines[19], lines[21] = "## GPU allocation", slot
    return newline.join(lines) + newline


class GpuReservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.gpu, self.queue = self.root / "gpu.lock", self.root / "queue.md"
        self.gpu.write_bytes(b"existing lock contents preserved\n")
        self.queue.write_bytes(markdown().encode())

    def lease(self, owner="GameLab run 001", **kwargs):
        return Reservation(self.gpu, self.queue, owner, **kwargs)

    def assert_gpu_free(self):
        with self.gpu.open("rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_books_only_owner_slot_and_restores_exact_markdown_and_private_journal(self):
        for empty in ["- (none booked)", "(none booked)"]:
            self.queue.write_bytes(markdown(empty, "\r\n").encode())
            original = self.queue.read_bytes()
            receipt = self.root / "receipt.json"
            lease = self.lease(journal_path=receipt)
            self.assertTrue(lease.try_acquire())
            self.assertTrue(lease.held)
            self.assertEqual(self.queue.read_bytes(), original.replace((empty + "\r\n").encode(), b"- GameLab run 001\r\n", 1))
            self.assertEqual(json.loads(receipt.read_text())["status"], "acquired")
            self.assertEqual(stat.S_IMODE(receipt.stat().st_mode), 0o600)
            with self.gpu.open("rb") as handle, self.assertRaises(BlockingIOError):
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            lease.release()
            self.assertFalse(lease.held)
            self.assertEqual(self.queue.read_bytes(), original)
            self.assertEqual(self.gpu.read_bytes(), b"existing lock contents preserved\n")
            self.assertEqual(json.loads(receipt.read_text())["status"], "released")
            self.assert_gpu_free()

    def test_busy_gpu_and_busy_queue_return_without_booking_or_retaining_gpu(self):
        for path in [self.gpu, self.queue]:
            with self.subTest(path=path), path.open("rb") as handle:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                original = self.queue.read_bytes()
                lease = self.lease()
                self.assertFalse(lease.try_acquire())
                self.assertFalse(lease.held)
                self.assertEqual(self.queue.read_bytes(), original)
                if path == self.queue:
                    self.assert_gpu_free()
            self.assert_gpu_free()

    def test_busy_owner_releases_gpu_and_never_takes_over_even_same_owner_text(self):
        for slot in ["- Other renderer", "- GameLab run 001"]:
            self.queue.write_text(markdown(slot))
            lease = self.lease()
            self.assertFalse(lease.try_acquire())
            self.assertFalse(lease.held)
            self.assertEqual(self.queue.read_text(), markdown(slot))
            self.assert_gpu_free()

    def test_competing_reservation_waits_until_our_actual_release(self):
        first, second = self.lease("first"), self.lease("second")
        self.assertTrue(first.try_acquire())
        self.assertFalse(second.try_acquire())
        first.release()
        self.assertTrue(second.try_acquire())
        second.release()
        self.assertEqual(self.queue.read_text(), markdown())

    def test_release_while_queue_writer_busy_retains_lease_for_retry(self):
        lease = self.lease()
        self.assertTrue(lease.try_acquire())
        with self.queue.open("rb") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(ReservationError, "retained"):
                lease.release()
            self.assertTrue(lease.held)
            self.assertFalse(self.lease("another").try_acquire())
        lease.release()
        self.assertFalse(lease.held)
        self.assert_gpu_free()

    def test_changed_owner_is_not_overwritten_and_only_our_gpu_fd_is_released(self):
        lease = self.lease()
        self.assertTrue(lease.try_acquire())
        changed = markdown("- Different owner")
        self.queue.write_text(changed)
        with self.assertRaisesRegex(ReservationError, "owner changed"):
            lease.release()
        self.assertEqual(self.queue.read_text(), changed)
        self.assertFalse(lease.held)
        self.assert_gpu_free()

    def test_unrelated_markdown_changes_survive_release(self):
        lease = self.lease()
        self.assertTrue(lease.try_acquire())
        with self.queue.open("r+") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            text = handle.read().replace("unchanged 25", "updated by cooperating writer")
            handle.seek(0); handle.write(text); handle.truncate()
        lease.release()
        self.assertEqual(self.queue.read_text(), markdown().replace("unchanged 25", "updated by cooperating writer"))

    def test_malformed_missing_nonregular_and_symlink_files_fail_closed(self):
        self.queue.write_text("wrong format\n")
        with self.assertRaises(ReservationError):
            self.lease().try_acquire()
        self.assert_gpu_free()
        self.queue.unlink()
        with self.assertRaises(FileNotFoundError):
            self.lease().try_acquire()
        self.assert_gpu_free()
        target = self.root / "real-queue.md"; target.write_text(markdown())
        self.queue.symlink_to(target)
        with self.assertRaises(OSError):
            self.lease().try_acquire()
        self.assertEqual(target.read_text(), markdown())
        self.assert_gpu_free()
        self.queue.unlink(); self.queue.mkdir()
        with self.assertRaises((OSError, ReservationError)):
            self.lease().try_acquire()
        self.assert_gpu_free()
        self.gpu.unlink(); self.gpu.symlink_to(target)
        with self.assertRaises(OSError):
            self.lease().try_acquire()

    def test_owner_validation_and_unacquired_release_make_no_changes(self):
        for owner in ["", " ", "x\ny", "x\ry", "x\u2028y", "x\0y", "x" * 181, "(none booked)"]:
            with self.subTest(owner=owner), self.assertRaises(ValueError):
                self.lease(owner)
        lease = self.lease()
        lease.release()
        self.assertEqual(self.queue.read_text(), markdown())
        self.assert_gpu_free()

    def test_context_exception_releases_our_slot_and_gpu(self):
        with self.assertRaisesRegex(RuntimeError, "test body failed"):
            with self.lease() as lease:
                self.assertTrue(lease.held)
                raise RuntimeError("test body failed")
        self.assertEqual(self.queue.read_text(), markdown())
        self.assert_gpu_free()


if __name__ == "__main__":
    unittest.main()
