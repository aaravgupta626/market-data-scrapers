"""Tests for the market-data scrapers.

Run from the repo root::

    python -m pytest tests/ -q
    # or, with no pytest installed:
    python -m unittest discover -s tests -v

The Moneycontrol parse tests run against the real page saved on
2026-12-04 (``data/samples/moneycontrol_delta_2026-12-04.html``), so
they verify the fixed selectors against genuine markup, not a
hand-made fixture.
"""

import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.common import PriceNotFoundError, PriceRow, append_row, validate_price, WrongPageError
from src.moneycontrol import parse_moneycontrol_price

SAMPLE = Path(__file__).resolve().parents[1] / "data" / "samples" / "moneycontrol_delta_2026-12-04.html"


class TestMoneycontrolParse(unittest.TestCase):
    def test_saved_sample_parses(self):
        result = parse_moneycontrol_price(SAMPLE.read_text(encoding="utf-8"), "DELTACORP")
        self.assertEqual(result["price"], 77.24)
        self.assertEqual(result["exchange"], "NSE")
        self.assertIn("04 Dec, 2026", result["as_of"])

    def test_legacy_selector_is_detected_not_used(self):
        html = SAMPLE.read_text(encoding="utf-8").replace(
            'id="nsecp"', 'id="nsecp" class="pcnsb div_live_price_wrap"')
        # The legacy class string is now present: the parser must refuse
        # rather than silently trust a selector we believed dead.
        with self.assertRaises(PriceNotFoundError):
            parse_moneycontrol_price(html, "DELTACORP")

    def test_wrong_page_is_rejected(self):
        html = ("<html><head><title>Some unrelated news article</title></head>"
                "<body><p>Nothing about any stock here.</p></body></html>")
        with self.assertRaises(WrongPageError):
            parse_moneycontrol_price(html, "DELTACORP")

    def test_missing_price_elements_raise(self):
        html = ("<html><head><title>Delta Corp Share Price - Moneycontrol</title></head>"
                "<body><p>Delta Corp</p></body></html>")
        with self.assertRaises(PriceNotFoundError):
            parse_moneycontrol_price(html, "DELTACORP")


class TestValidatePrice(unittest.TestCase):
    def test_normal_and_formatted(self):
        self.assertEqual(validate_price("77.24"), 77.24)
        self.assertEqual(validate_price("1,207.40"), 1207.40)
        self.assertEqual(validate_price("₹ 11.94 "), 11.94)

    def test_junk_is_rejected(self):
        for bad in ("", "  ", "-", "N/A", "abc", "0", "-5"):
            with self.assertRaises(PriceNotFoundError, msg=bad):
                validate_price(bad)


class TestCsvAppend(unittest.TestCase):
    def test_real_rows_appended_and_duplicates_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.csv"
            row = PriceRow("2026-12-04T16:25:03+05:30", "DELTACORP", "Delta Corp",
                           77.24, "moneycontrol", "NSE", "As on 04 Dec, 2026 | 03:59")
            self.assertTrue(append_row(path, row))
            self.assertFalse(append_row(path, row))  # identical row
            later = PriceRow("2026-12-04T16:26:03+05:30", "DELTACORP", "Delta Corp",
                             77.24, "moneycontrol", "NSE", "As on 04 Dec, 2026 | 03:59")
            self.assertTrue(append_row(path, later))  # same price, new time: kept
            with open(path, newline="", encoding="utf-8") as fh:
                rows = list(csv.reader(fh))
            self.assertEqual(len(rows), 3)  # header + 2 rows
            self.assertEqual(rows[1][3], "77.24")

    def test_yahoo_daily_close_deduped_by_as_of(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.csv"
            r1 = PriceRow("2026-12-04T16:25:03+05:30", "IDEA", "Vodafone Idea",
                          11.94, "yahoo", "", "2026-12-04")
            r2 = PriceRow("2026-12-04T16:26:03+05:30", "IDEA", "Vodafone Idea",
                          11.94, "yahoo", "", "2026-12-04")
            self.assertTrue(append_row(path, r1))
            self.assertFalse(append_row(path, r2))  # same day, same close


if __name__ == "__main__":
    unittest.main()
