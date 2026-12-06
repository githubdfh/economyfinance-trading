"""交易所日历测试（无网络依赖）。

运行：
    python test_exchange_calendar.py
"""
import unittest
from datetime import date, datetime

from utils.exchange_calendar import (
    calendar_info,
    load_non_trading_days,
    non_trading_days_for,
    parse_latest_year,
)
from utils.trading_calendar import (
    CST, calc_batch_window, get_previous_trading_day, is_trading_day,
)


class ExchangeCalendarTest(unittest.TestCase):
    def setUp(self):
        self.holidays = load_non_trading_days([2026, 2027])

    def test_2026_national_day(self):
        self.assertIn(date(2026, 10, 1), self.holidays)
        self.assertNotIn(date(2026, 9, 30), self.holidays)
        self.assertFalse(is_trading_day(datetime(2026, 10, 1, tzinfo=CST), self.holidays))
        self.assertTrue(is_trading_day(datetime(2026, 9, 30, tzinfo=CST), self.holidays))

    def test_2027_spring_festival(self):
        self.assertIn(date(2027, 2, 8), non_trading_days_for(2027))
        self.assertFalse(is_trading_day(datetime(2027, 2, 8, tzinfo=CST), self.holidays))
        self.assertEqual(calendar_info(2027)["status"], "provisional")

    def test_parse_latest_official_year(self):
        html = "<h2>2026年休市安排</h2><h2>2027年休市安排</h2>"
        self.assertEqual(parse_latest_year(html), 2027)
        self.assertIsNone(parse_latest_year("无年度安排"))

    def test_previous_trading_day_across_holiday(self):
        prev = get_previous_trading_day(datetime(2026, 10, 8, tzinfo=CST), self.holidays)
        self.assertEqual(prev.date().isoformat(), "2026-09-30")

    def test_batch_window_on_first_day_after_holiday(self):
        start, end = calc_batch_window(
            close_time="15:00", open_time="09:30",
            now=datetime(2026, 10, 8, 9, 0, tzinfo=CST),
            non_trading_days=self.holidays,
        )
        self.assertEqual(datetime.fromtimestamp(start, CST).strftime("%Y-%m-%d %H:%M"), "2026-09-30 15:00")
        self.assertEqual(datetime.fromtimestamp(end, CST).strftime("%Y-%m-%d %H:%M"), "2026-10-08 09:30")

    def test_batch_window_on_holiday(self):
        start, end = calc_batch_window(
            close_time="15:00", open_time="09:30",
            now=datetime(2026, 10, 5, 12, 0, tzinfo=CST),
            non_trading_days=self.holidays,
        )
        self.assertEqual(datetime.fromtimestamp(start, CST).strftime("%Y-%m-%d %H:%M"), "2026-09-30 15:00")
        self.assertEqual(datetime.fromtimestamp(end, CST).strftime("%Y-%m-%d %H:%M"), "2026-10-05 12:00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
