#!/usr/bin/env python3
"""Tests for triggers.converted_red_line (rule 2026-12-23).

Run: /usr/bin/python3 -m unittest packages.ops.test_triggers
or:  /usr/bin/python3 packages/ops/test_triggers.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triggers  # noqa: E402


class ConvertedRedLine(unittest.TestCase):
    def test_nvda_postmortem_case(self):
        # 2026-12-22 fire: entry 135.78, pullback low 133.89, ATR 9.07,
        # registered kill 124.50. Raw anchor was ~0.2x ATR and fired at
        # the next open; floored line is entry - 1x ATR.
        self.assertEqual(
            triggers.converted_red_line(135.78, 133.89, 9.07, 124.50),
            126.71)

    def test_structural_low_already_wide_enough(self):
        # Pullback low more than 1 ATR below entry: keep the structure.
        self.assertEqual(
            triggers.converted_red_line(100.0, 90.0, 5.0, 85.0), 90.0)

    def test_never_widens_past_registered_kill(self):
        # entry - ATR below the kill: the kill bounds the widening.
        self.assertEqual(
            triggers.converted_red_line(100.0, 99.0, 20.0, 92.0), 92.0)

    def test_no_registered_line(self):
        self.assertEqual(
            triggers.converted_red_line(100.0, 99.0, 5.0), 95.0)

    def test_rounding_never_tightens(self):
        # 100 - 3.333 = 96.667 -> floored to 96.66, not rounded to 96.67.
        self.assertEqual(
            triggers.converted_red_line(100.0, 99.0, 3.333), 96.66)

    def test_missing_atr_stands_down(self):
        for atr in (None, 0, -1.0):
            with self.assertRaises(ValueError):
                triggers.converted_red_line(100.0, 99.0, atr, 90.0)

    def test_pullback_at_or_below_kill_stands_down(self):
        with self.assertRaises(ValueError):
            triggers.converted_red_line(100.0, 90.0, 5.0, 90.0)
        with self.assertRaises(ValueError):
            triggers.converted_red_line(100.0, 89.0, 5.0, 90.0)


if __name__ == "__main__":
    unittest.main()
