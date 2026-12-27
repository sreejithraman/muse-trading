#!/usr/bin/env python3
"""Tests for market_calendar + its trigger wiring (rule 2026-12-24).

Run: /usr/bin/python3 packages/ops/test_market_calendar.py
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_calendar as mc  # noqa: E402
import triggers  # noqa: E402


class Calendar(unittest.TestCase):
    def test_christmas_2026(self):
        self.assertEqual(mc.session_close_hhmm("2026-12-24"), 1300)
        self.assertFalse(mc.is_trading_day("2026-12-25"))
        self.assertIsNone(mc.session_close_hhmm("2026-12-25"))
        self.assertIn("Christmas", mc.closed_reason("2026-12-25"))

    def test_new_year_and_weekend(self):
        self.assertFalse(mc.is_trading_day(date(2027, 1, 1)))
        self.assertFalse(mc.is_trading_day(date(2026, 12, 26)))  # Saturday
        self.assertTrue(mc.is_trading_day(date(2026, 12, 28)))   # Monday
        self.assertEqual(mc.session_close_hhmm("2026-12-28"), 1600)
        self.assertIsNone(mc.closed_reason("2026-12-28"))

    def test_observed_holidays_2027(self):
        for d in ("2027-06-18", "2027-07-05", "2027-12-24"):
            self.assertFalse(mc.is_trading_day(d), d)
        # Dec 31 2027 is a full session (Jan 1 2028 is a Saturday;
        # NYSE observes no holiday for it).
        self.assertEqual(mc.session_close_hhmm("2027-12-31"), 1600)

    def test_add_sessions_skips_holiday_and_weekend(self):
        # Wed Dec 23 2026 + 1 session = Thu Dec 24 (early close, still
        # a session); + 2 = Mon Dec 28 (Fri closed, weekend).
        self.assertEqual(mc.add_sessions(date(2026, 12, 23), 1),
                         date(2026, 12, 24))
        self.assertEqual(mc.add_sessions(date(2026, 12, 23), 2),
                         date(2026, 12, 28))


def _trig():
    return {"washout_low": 90.0, "reference_close": 95.0,
            "max_price": 110.0, "expires": "2027-01-15"}


class TriggerCalendarGate(unittest.TestCase):
    def test_no_fire_on_holiday(self):
        fired, why = triggers.evaluate_trigger(
            _trig(), 100.0, 99.0, 98.0, 99.0, 1100, today="2026-12-25")
        self.assertFalse(fired)
        self.assertIn("market closed", why)

    def test_no_fire_after_early_close(self):
        # 14:00 on Christmas Eve: inside the old 16:00 bound, past the
        # actual 13:00 close — extended session, no fire.
        fired, why = triggers.evaluate_trigger(
            _trig(), 100.0, 99.0, 98.0, 99.0, 1400, today="2026-12-24")
        self.assertFalse(fired)
        self.assertIn("13:00", why)

    def test_fires_inside_early_close_session(self):
        fired, _ = triggers.evaluate_trigger(
            _trig(), 100.0, 99.0, 98.0, 99.0, 1200, today="2026-12-24")
        self.assertTrue(fired)

    def test_normal_day_unchanged(self):
        fired, _ = triggers.evaluate_trigger(
            _trig(), 100.0, 99.0, 98.0, 99.0, 1500, today="2026-12-28")
        self.assertTrue(fired)
        fired, why = triggers.evaluate_trigger(
            _trig(), 100.0, 99.0, 98.0, 99.0, 1600, today="2026-12-28")
        self.assertFalse(fired)
        self.assertIn("16:00", why)


if __name__ == "__main__":
    unittest.main()
