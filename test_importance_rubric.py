"""W-rubric 映射与 RED 单列测试。"""
import unittest

from models import NewsItem
from utils.importance import label as importance_label
from utils.importance_rubric import (
    BAND_TO_IMPORTANCE, is_red_item, map_w_band_to_importance, sort_key,
)


class TestImportanceRubric(unittest.TestCase):
    def test_w_band_mapping(self):
        self.assertEqual(BAND_TO_IMPORTANCE,
                         {"W0": 1, "W1": 2, "W2": 3, "W3": 4, "W4": 5})
        for band, star in BAND_TO_IMPORTANCE.items():
            self.assertEqual(map_w_band_to_importance(band), star)
        self.assertEqual(map_w_band_to_importance("RED"), 0)
        self.assertEqual(map_w_band_to_importance(""), 0)

    def test_red_is_separate_and_sorted_first(self):
        red = NewsItem(id="r", title="RED", importance=0, importance_band="RED",
                       info_weight_band="RED", publish_time=10)
        w4 = NewsItem(id="4", title="W4", importance=5, importance_band="W4",
                      info_weight=80, publish_time=10)
        w3 = NewsItem(id="3", title="W3", importance=4, importance_band="W3",
                      info_weight=61, publish_time=20)
        self.assertTrue(is_red_item(red))
        self.assertFalse(is_red_item(w4))
        ordered = sorted([w3, w4, red], key=sort_key)
        self.assertEqual([x.id for x in ordered], ["r", "4", "3"])
        self.assertEqual(red.importance_label, "红旗")
        self.assertEqual(importance_label(0), "红旗")
        self.assertEqual(importance_label(4), "重大")


if __name__ == "__main__":
    unittest.main(verbosity=2)
