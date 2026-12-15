import unittest

from utils.information_weight import SYSTEM_PROMPT, compute_weight


def _rec(**kw):
    base = dict(p=0, m=0, i=0, f=0, d=0, e=4, k=4,
                has_new_fact=True, micro_anchor=True, red_flag=False, why="")
    base.update(kw)
    return base


class TestInformationWeightV02(unittest.TestCase):
    def test_base_formula_and_band(self):
        w = compute_weight(_rec(p=4, m=3, i=2, f=1, d=3))
        self.assertEqual(w["base"], 65.0)
        self.assertEqual(w["band"], "W3")

    def test_no_new_fact_is_w0(self):
        self.assertEqual(compute_weight(_rec(p=4, m=4, i=4, f=4, d=4, has_new_fact=False))["band"], "W0")

    def test_evidence_le_1_caps_w1(self):
        self.assertEqual(compute_weight(_rec(p=4, m=4, i=4, f=4, d=4, e=1))["band"], "W1")

    def test_durability_le_1_caps_w1(self):
        self.assertEqual(compute_weight(_rec(p=4, m=4, i=4, f=4, d=1, e=4))["band"], "W1")

    def test_no_micro_anchor_caps_w2(self):
        self.assertEqual(compute_weight(_rec(p=4, m=4, i=4, f=4, d=4, micro_anchor=False))["band"], "W2")

    def test_red_flag_is_separate(self):
        self.assertEqual(compute_weight(_rec(p=4, m=4, i=4, f=4, d=4, red_flag=True))["band"], "RED")

    def test_k_does_not_change_general_w_but_is_personal_fit(self):
        a = compute_weight(_rec(p=3, m=2, i=2, f=2, d=2, k=4))
        b = compute_weight(_rec(p=3, m=2, i=2, f=2, d=2, k=0))
        self.assertEqual(a["base"], b["base"])
        self.assertEqual(a["band"], b["band"])
        self.assertEqual(b["personal_fit_k"], 0)

    def test_scoring_prompt_has_no_pilot_examples(self):
        for token in ("R068", "R088", "R160", "R299", "## 11."):
            self.assertNotIn(token, SYSTEM_PROMPT)


if __name__ == "__main__":
    unittest.main(verbosity=2)
