import unittest
from datetime import datetime, timedelta, timezone

from zhigeng.cron import CronError, CronExpression, describe_cron, validate_cron

CST = timezone(timedelta(hours=8))


class CronTests(unittest.TestCase):
    def test_every_fifteen_minutes(self):
        expr = CronExpression.parse("*/15 * * * *")
        now = datetime(2026, 1, 5, 10, 7, 30, tzinfo=CST)
        self.assertEqual(expr.next_after(now), datetime(2026, 1, 5, 10, 15, tzinfo=CST))
        self.assertTrue(expr.matches(datetime(2026, 1, 5, 10, 15, tzinfo=CST)))

    def test_workday_schedule_skips_weekend(self):
        expr = CronExpression.parse("10 15 * * 1-5")
        friday_evening = datetime(2026, 1, 9, 16, 0, tzinfo=CST)
        self.assertEqual(expr.next_after(friday_evening), datetime(2026, 1, 12, 15, 10, tzinfo=CST))

    def test_day_of_month_or_weekday_semantics(self):
        expr = CronExpression.parse("0 9 1 * 1")
        self.assertTrue(expr.matches(datetime(2026, 1, 1, 9, 0, tzinfo=CST)))  # day 1
        self.assertTrue(expr.matches(datetime(2026, 1, 5, 9, 0, tzinfo=CST)))  # Monday
        self.assertFalse(expr.matches(datetime(2026, 1, 6, 9, 0, tzinfo=CST)))

    def test_describe(self):
        self.assertEqual(describe_cron("*/15 * * * *"), "每 15 分钟")
        self.assertEqual(describe_cron("0 */6 * * *"), "每 6 小时")
        self.assertEqual(describe_cron("10 15 * * 1-5"), "工作日 15:10")
        self.assertEqual(describe_cron("0 9 * * 1"), "每周一 09:00")
        self.assertEqual(describe_cron("0 9 * * *"), "每天 09:00")

    def test_invalid_expressions(self):
        for bad in ("", "* * * *", "60 * * * *", "*/0 * * * *", "hello * * * *", "0 0 31 2 *"):
            with self.subTest(bad=bad):
                with self.assertRaises(CronError):
                    validate_cron(bad)

    def test_leap_day_can_be_found(self):
        expr = CronExpression.parse("0 0 29 2 *")
        nxt = expr.next_after(datetime(2026, 1, 1, tzinfo=CST))
        self.assertEqual(nxt, datetime(2028, 2, 29, 0, 0, tzinfo=CST))

    def test_sunday_aliases(self):
        expr = CronExpression.parse("0 9 * * 7")
        self.assertTrue(expr.matches(datetime(2026, 1, 4, 9, 0, tzinfo=CST)))
        self.assertEqual(expr.next_after(datetime(2026, 1, 5, 10, 0, tzinfo=CST)).date().isoformat(), "2026-01-11")


if __name__ == "__main__":
    unittest.main()
