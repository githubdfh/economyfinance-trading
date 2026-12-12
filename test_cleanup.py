"""临时产物清理测试。"""
import os
import tempfile
import time
import unittest
from pathlib import Path

from utils.cleanup_artifacts import cleanup, find_artifacts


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


if __name__ == "__main__":
    unittest.main(verbosity=2)
