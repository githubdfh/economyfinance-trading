"""临时产物清理测试。"""
import os
import tempfile
import time
import unittest
from pathlib import Path

from utils.cleanup_artifacts import archive, cleanup, find_artifacts, find_stale_locks
from utils.jsonl_io import file_lock


class CleanupTest(unittest.TestCase):
    def test_only_old_artifacts_are_found(self):
        root = Path(tempfile.mkdtemp())
        old = root / "news_locked_20260101.xlsx"
        new = root / "news_partial_20261212.xlsx"
        keep = root / "news.xlsx"
        for p in (old, new, keep):
            p.write_text("x", encoding="utf-8")
        old_time = time.time() - 30 * 86400
        os.utime(old, (old_time, old_time))

        found = find_artifacts(root, days=7)
        self.assertIn(old, found)
        self.assertNotIn(new, found)
        self.assertNotIn(keep, found)

        result = cleanup(root, days=7, apply=True)
        self.assertEqual(result["removed"], 1)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertTrue(keep.exists())


class StaleLockTest(unittest.TestCase):
    def _make_lock(self, root: Path, age_seconds: float) -> Path:
        target = root / "news_20261214.jsonl"
        target.write_text("{}\n", encoding="utf-8")
        lock = target.with_name(target.name + ".lock")
        lock.write_bytes(b"")
        stamp = time.time() - age_seconds
        os.utime(lock, (stamp, stamp))
        return lock

    def test_old_free_lock_is_removed(self):
        root = Path(tempfile.mkdtemp())
        lock = self._make_lock(root, 3600)

        self.assertEqual(find_stale_locks(root), [lock])
        result = cleanup(root, days=7, apply=True)
        self.assertEqual(result["locks_removed"], 1)
        self.assertFalse(lock.exists())

    def test_recent_lock_is_kept(self):
        root = Path(tempfile.mkdtemp())
        lock = self._make_lock(root, 0)

        self.assertEqual(find_stale_locks(root), [])
        result = cleanup(root, days=7, apply=True)
        self.assertEqual(result["locks_found"], 0)
        self.assertTrue(lock.exists())

    def test_held_lock_is_kept(self):
        root = Path(tempfile.mkdtemp())
        lock = self._make_lock(root, 3600)
        target = root / "news_20261214.jsonl"
        with file_lock(target):
            os.utime(lock, (time.time() - 3600, time.time() - 3600))
            self.assertEqual(find_stale_locks(root), [])
            result = cleanup(root, days=7, apply=True)
            self.assertEqual(result["locks_removed"], 0)
            self.assertTrue(lock.exists())

    def test_no_locks_flag_skips_them(self):
        root = Path(tempfile.mkdtemp())
        lock = self._make_lock(root, 3600)

        result = cleanup(root, days=7, apply=True, include_locks=False)
        self.assertEqual(result["locks_found"], 0)
        self.assertTrue(lock.exists())


class ArchiveTest(unittest.TestCase):
    def test_archive_moves_instead_of_deleting(self):
        root = Path(tempfile.mkdtemp())
        old = root / "news_20260101_partial_120000.xlsx"
        old.write_text("x", encoding="utf-8")
        stamp = time.time() - 30 * 86400
        os.utime(old, (stamp, stamp))

        result = archive(root, label="superseded", days=7, apply=True, stamp="20260101_000000")
        self.assertEqual(result["moved"], 1)
        self.assertFalse(old.exists())
        moved = root / "archive" / "superseded_20260101_000000" / old.name
        self.assertTrue(moved.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
