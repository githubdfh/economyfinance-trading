import tempfile
import unittest
from pathlib import Path

import numpy as np

from utils.rubric_semantic import SemanticRubric


class TestSemanticRubric(unittest.TestCase):
    def test_missing_weights_degrades_silently(self):
        with tempfile.TemporaryDirectory() as d:
            missing = str(Path(d) / "no-such-weights.json")
            sem = SemanticRubric(weights_path=missing)
            self.assertFalse(sem.available)
            self.assertIsNone(sem.predict_proba("标题", "正文"))
            self.assertIsNone(sem.classify("标题", "正文"))

    def test_rule_boost_can_flip_an_uncertain_semantic_prediction(self):
        sem = SemanticRubric.__new__(SemanticRubric)
        sem.rule_weight = 0.2
        sem.predict_proba = lambda title, content: np.array(
            [0.30, 0.20, 0.20, 0.20, 0.10], dtype=np.float32
        )
        # 纯语义会判 1；规则 4 档 +0.2 后 4 档 0.4 最高
        self.assertEqual(sem.classify("x", "", rule_level=None).level, 1)
        self.assertEqual(sem.classify("x", "", rule_level=4).level, 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
