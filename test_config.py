"""配置样例必须是合法 YAML。"""
import unittest
from pathlib import Path

import yaml


class ConfigTest(unittest.TestCase):
    def test_config_files_are_valid_yaml(self):
        root = Path(__file__).resolve().parent
        for name in ("config.example.yaml", "config.yaml"):
            path = root / name
            if not path.exists():
                continue
            with self.subTest(name=name):
                data = yaml.safe_load(path.read_text(encoding="utf-8"))
                self.assertIsInstance(data, dict)
                self.assertIn("llm", data)


if __name__ == "__main__":
    unittest.main(verbosity=2)
