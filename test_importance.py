"""重要性等级规则测试（无网络依赖）。

运行：
    python test_importance.py
"""
import unittest

from utils.importance import (
    color,
    label,
    score_cls,
    score_eastmoney,
    score_gelonghui,
    score_jin10,
    score_stcn,
    score_ths,
    to_int,
)
from utils.rubric_v1 import classify as rubric_classify


class ImportanceRuleTest(unittest.TestCase):
    def test_labels_are_low_to_high(self):
        self.assertEqual([label(i) for i in range(1, 6)],
                         ["普通", "一般", "重要", "重大", "超级"])
        self.assertNotEqual(color(1), color(5))

    def test_to_int(self):
        self.assertEqual(to_int("3"), 3)
        self.assertEqual(to_int("3.0"), 3)
        self.assertEqual(to_int(True), 1)
        self.assertEqual(to_int("true"), 1)
        self.assertEqual(to_int("bad", 7), 7)

    def test_jin10(self):
        self.assertEqual([score_jin10(i).level for i in range(4)], [2, 3, 4, 5])
        self.assertIn("important", score_jin10(2).reason)

    def test_cls(self):
        self.assertEqual(score_cls(0).level, 2)
        self.assertEqual(score_cls(1).level, 3)
        self.assertEqual(score_cls("A").level, 4)
        self.assertEqual(score_cls("B").level, 3)
        self.assertEqual(score_cls("C").level, 2)
        self.assertEqual(score_cls("C", is_top=True).level, 4)

    def test_eastmoney(self):
        self.assertEqual(score_eastmoney(1, "普通").level, 2)
        self.assertEqual(score_eastmoney(3, "普通").level, 3)
        self.assertEqual(score_eastmoney(1, "央行重磅政策").level, 3)

    def test_gelonghui(self):
        self.assertEqual([score_gelonghui(i).level for i in range(5)],
                         [2, 2, 3, 4, 5])

    def test_ths(self):
        self.assertEqual([score_ths(i).level for i in range(5)],
                         [2, 2, 3, 4, 5])
        self.assertEqual(score_ths(True).level, 4)

    def test_stcn(self):
        self.assertEqual(score_stcn(0, 0, "普通").level, 2)
        self.assertEqual(score_stcn(1, 0, "普通").level, 3)
        self.assertEqual(score_stcn(0, 1, "普通").level, 4)
        self.assertEqual(score_stcn(0, 0, "央行发布").level, 3)

    def test_reason_is_readable(self):
        decision = score_jin10(2)
        self.assertIn("金十数据", decision.reason)
        self.assertIn("4星", decision.reason)
        self.assertIn("重大", decision.reason)

    def test_intraday_stock_move_is_not_important(self):
        text = (
            "A股存储芯片概念盘初走低，创益通跌超6%，微导纳米、诚邦股份、"
            "盛合晶微跌超5%，中科飞测、上海贝岭跟跌。"
        )
        result = rubric_classify(text)
        self.assertEqual(result.level, 1)
        self.assertEqual(result.rule, "个股涨跌幅快讯")

    def test_price_move_with_company_event_keeps_company_level(self):
        result = rubric_classify(
            "某公司：发布公告，拟回购股份，股价跌超6%"
        )
        self.assertGreaterEqual(result.level, 3)

    def test_foreign_product_price_is_not_intraday_stock_move(self):
        result = rubric_classify(
            "11月英伟达B200现货报价涨28%，行业价格出现变化"
        )
        self.assertNotEqual(result.level, 1)

    def test_industry_price_index_is_not_intraday_stock_move(self):
        result = rubric_classify(
            "11月中国工业品价格指数同比上涨15.5%"
        )
        self.assertNotEqual(result.level, 1)

    def test_hk_us_stock_moves_are_also_pure_market(self):
        hk = rubric_classify("港股开盘：恒生指数跌0.59%，恒生科技指数跌0.62%")
        us = rubric_classify("美股三大指数均涨超1%")
        apple = rubric_classify("苹果、谷歌股价均涨超2%")
        self.assertEqual(hk.level, 1)
        self.assertEqual(us.level, 1)
        self.assertEqual(apple.level, 1)

    def test_price_move_with_fda_event_is_not_pure_market(self):
        result = rubric_classify(
            "生物科技公司Capricor盘后股价下跌75%",
            "FDA对Capricor的检查发现Deramiocel研究存在严重缺陷。",
        )
        self.assertGreaterEqual(result.level, 2)

    def test_price_move_with_regulatory_letter_is_not_pure_market(self):
        result = rubric_classify(
            "11天6涨停、年内翻倍！东方海洋及相关责任人因未及时披露关联交易收监管函"
        )
        self.assertGreaterEqual(result.level, 2)

    def test_yidong_earnings_guidance_is_pure_market(self):
        result = rubric_classify(
            "美股异动｜Navan盘前大涨13% 上调全年业绩指引"
        )
        self.assertEqual(result.level, 1)

    def test_yidong_with_defect_or_target_price_is_not_pure(self):
        defect = rubric_classify(
            "美股异动丨英伟达盘前跌4%，内控现重大缺陷推迟提交10-Q季报"
        )
        target = rubric_classify(
            "美股异动丨英伟达盘前涨2.5%，遭花旗下调目标价"
        )
        self.assertGreaterEqual(defect.level, 2)
        self.assertGreaterEqual(target.level, 2)

    def test_yidong_with_rating_is_not_pure(self):
        result = rubric_classify(
            "A股异动丨英维克收跌3.25% 遭小摩下调盈测并予\"减持\"评级"
        )
        self.assertGreaterEqual(result.level, 2)

    def test_summary_with_company_event_is_not_one(self):
        result = rubric_classify(
            "美股盘前要闻一览：英伟达压线提交10-Q季报，Nscale叫停数据中心建设"
        )
        self.assertGreaterEqual(result.level, 2)

    def test_national_ministry_full_name_policy_is_five(self):
        result = rubric_classify(
            "工业和信息化部办公厅印发关于规范互联网数据中心业务计费管理工作的通知"
        )
        self.assertEqual(result.level, 5)

    def test_company_regulated_by_csrc_is_three_not_five(self):
        result = rubric_classify("新亚强：涉嫌信息披露违法违规 被证监会立案")
        self.assertEqual(result.level, 3)

    def test_cb_commentary_one_but_formal_decision_four(self):
        comment = rubric_classify("美联储主席沃什：通胀源于多重冲击与过往政策决定的叠加。")
        decision = rubric_classify("美联储宣布降息25个基点")
        self.assertEqual(comment.level, 1)
        self.assertEqual(decision.level, 4)

    def test_dot_plot_counts_as_formal_cb_decision(self):
        result = rubric_classify("美联储点阵图中值预测2027年将再加息50个基点")
        self.assertEqual(result.level, 4)

    def test_analyst_target_price_comment_is_one(self):
        result = rubric_classify(
            "财联社12月10日电，汇丰将博通目标价从560美元下调至500美元。"
        )
        self.assertEqual(result.level, 1)

    def test_local_industry_policy_is_four(self):
        result = rubric_classify(
            "上海：引导保险资金、公募基金等加大入市力度 "
            "加快推出各类适配长期投资的产品和风险管理工具"
        )
        self.assertEqual(result.level, 4)

    def test_plain_market_quote_is_one(self):
        result = rubric_classify("标普500指数和纳斯达克指数期货走高")
        self.assertEqual(result.level, 1)

    def test_industry_word_alone_is_not_four(self):
        result = rubric_classify("世界最快高铁列车完成设计定型")
        self.assertEqual(result.level, 2)

    def test_ceo_general_statement_is_one(self):
        result = rubric_classify(
            "诺和诺德(NVO.N)首席执行官对员工表示，公司今年做出了艰难的选择。"
        )
        self.assertEqual(result.level, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
