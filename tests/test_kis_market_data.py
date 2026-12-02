import unittest
from datetime import date

from integrations.kis.kis_market_data import (
    KISError,
    normalize_output_row,
    validate_and_sort_rows,
)


def sample_row(**overrides):
    row = {
        "xymd": "20261130",
        "open": "50.10",
        "high": "52.00",
        "low": "49.50",
        "clos": "51.25",
        "tvol": "123456",
        "tamt": "6300000",
    }
    row.update(overrides)
    return row


class KISMarketDataTests(unittest.TestCase):
    def test_normalizes_dailyprice_output2(self):
        row = normalize_output_row(sample_row(), "NAS", "TQQQ", True)
        self.assertEqual(row["date"], "2026-11-30")
        self.assertEqual(row["symbol"], "TQQQ")
        self.assertEqual(row["exchange"], "NAS")
        self.assertEqual(row["close"], "51.25")
        self.assertEqual(row["adjusted_price_requested"], "true")

    def test_rejects_invalid_ohlc(self):
        with self.assertRaises(KISError):
            normalize_output_row(sample_row(low="53.00"), "NAS", "TQQQ", True)

    def test_rejects_invalid_date(self):
        with self.assertRaises(KISError):
            normalize_output_row(sample_row(xymd="20261340"), "NAS", "TQQQ", True)

    def test_sorts_and_deduplicates_identical_page_overlap(self):
        first = normalize_output_row(sample_row(xymd="20261130"), "NAS", "TQQQ", True)
        older = normalize_output_row(sample_row(xymd="20261127"), "NAS", "TQQQ", True)
        result = validate_and_sort_rows([first, older, first.copy()])
        self.assertEqual([row["date"] for row in result], ["2026-11-27", "2026-11-30"])

    def test_rejects_conflicting_duplicate_dates(self):
        first = normalize_output_row(sample_row(), "NAS", "TQQQ", True)
        changed = normalize_output_row(sample_row(clos="50.00"), "NAS", "TQQQ", True)
        with self.assertRaises(KISError):
            validate_and_sort_rows([first, changed])

    def test_rejects_negative_volume(self):
        with self.assertRaises(KISError):
            normalize_output_row(sample_row(tvol="-1"), "NAS", "TQQQ", True)


if __name__ == "__main__":
    unittest.main()
