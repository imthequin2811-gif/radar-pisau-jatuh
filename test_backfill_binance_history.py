import io
import unittest
import zipfile
from datetime import datetime, timezone

from backfill_binance_history import month_sequence, normalize_timestamp, parse_archive_zip
from refresh_binance_spot import DAY_MS


class BinanceVisionArchiveTests(unittest.TestCase):
    def test_month_sequence_is_inclusive(self):
        self.assertEqual(
            month_sequence((2017, 11), (2018, 2)),
            [(2017, 11), (2017, 12), (2018, 1), (2018, 2)],
        )

    def test_normalizes_milliseconds_and_microseconds(self):
        self.assertEqual(normalize_timestamp("1499040000000"), 1499040000000)
        self.assertEqual(normalize_timestamp("1735689600000000"), 1735689600000)

    def test_parses_verified_month_csv_shape(self):
        start = int(datetime(2024, 3, 1, tzinfo=timezone.utc).timestamp() * 1000)
        end = start + DAY_MS - 1
        row = f"{start},100,110,90,105,123.4,{end},999,10,60,500,0\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("BTCUSDT-1d-2024-03.csv", row)
        parsed = parse_archive_zip(buffer.getvalue(), "BTCUSDT", 2024, 3)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0][0], start)
        self.assertEqual(parsed[0][6], end)
        self.assertEqual(parsed[0][1:6], ["100", "110", "90", "105", "123.4"])

    def test_rejects_wrong_month_content(self):
        start = int(datetime(2024, 2, 29, tzinfo=timezone.utc).timestamp() * 1000)
        end = start + DAY_MS - 1
        row = f"{start},100,110,90,105,123.4,{end},999,10,60,500,0\n"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("BTCUSDT-1d-2024-03.csv", row)
        with self.assertRaises(ValueError):
            parse_archive_zip(buffer.getvalue(), "BTCUSDT", 2024, 3)


if __name__ == "__main__":
    unittest.main()
