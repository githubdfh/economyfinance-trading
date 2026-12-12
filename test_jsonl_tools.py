"""JSONL 去重/回填工具的锁与原子写测试。"""
import json
import tempfile
import unittest
from pathlib import Path

from utils.backfill_importance import process_jsonl
from utils.dedupe_jsonl import dedupe_file


class JsonlToolsTest(unittest.TestCase):
    def test_dedupe_and_backfill_are_atomic(self):
        path = Path(tempfile.mkdtemp()) / "news_20261212.jsonl"
        rows = [
            {"id": "1", "source": "x", "title": "a", "importance": 2},
            {"id": "1", "source": "x", "title": "a", "importance": 2},
            {"id": "2", "source": "x", "title": "b", "importance": 2},
        ]
        path.write_text(
            "\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n",
            encoding="utf-8",
        )
        result = dedupe_file(path, apply=True)
        self.assertEqual(result["removed"], 1)
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)
        self.assertFalse(list(path.parent.glob("*.tmp")))

        result = process_jsonl(path, apply=True)
        self.assertEqual(result["records"], 2)
        self.assertFalse(list(path.parent.glob("*.tmp")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
