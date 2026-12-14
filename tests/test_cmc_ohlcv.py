import unittest
from datetime import datetime, timezone

from refresh_cmc_ohlcv import (
    OHLCV_FINALITY_BASIS,
    USD_TETHER_ID,
    parse_ohlcv_payload,
)


ASSET = {"id": 1, "symbol": "BTC", "name": "Bitcoin"}
NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)


def candle(day, volume=1000.0, high_time="12:00:00.000", low_time="02:00:00.000"):
    return [
        100.0,
        110.0,
        90.0,
        105.0,
        volume,
        500000.0,
        f"{day}T00:00:00.000Z",
        (f"{high_time}Z" if "T" in high_time else f"{day}T{high_time}Z") if high_time else None,
        f"{day}T{low_time}Z" if low_time else None,
        f"{day}T23:59:59.999Z",
    ]


def payload(rows):
    return {"status": {"error_code": "0", "error_message": ""}, "data": rows}


class CmcV5DailyOhlcvTests(unittest.TestCase):
    def test_valid_closed_daily_rows_keep_identity_and_quote_basis(self):
        rows = parse_ohlcv_payload(
            payload([candle("2026-12-12"), candle("2026-12-13")]),
            ASSET,
            NOW,
        )
        self.assertEqual(list(rows), ["2026-12-12", "2026-12-13"])
        latest = rows["2026-12-13"]
        self.assertEqual(latest["status"], "CLOSED")
        self.assertEqual(latest["finality_basis"], OHLCV_FINALITY_BASIS)
        self.assertEqual(latest["convert_id"], USD_TETHER_ID)
        self.assertEqual(latest["quote_currency"], "USDT")
        self.assertEqual(latest["volume_unit"], "USDT")
        self.assertEqual(latest["volume_status"], "AVAILABLE")
        self.assertEqual(latest["close_time_utc"], "2026-12-13T23:59:59.999Z")

    def test_provider_null_volume_is_preserved_not_fabricated(self):
        rows = parse_ohlcv_payload(payload([candle("2026-12-13", volume=None)]), ASSET, NOW)
        latest = rows["2026-12-13"]
        self.assertEqual(latest["volume"], "")
        self.assertEqual(latest["volume_status"], "UNAVAILABLE_PROVIDER_NULL")

    def test_open_current_day_is_not_promoted_to_closed(self):
        rows = parse_ohlcv_payload(
            payload([candle("2026-12-13"), candle("2026-12-14")]),
            ASSET,
            NOW,
        )
        self.assertEqual(list(rows), ["2026-12-13"])

    def test_open_only_payload_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "no completed Daily OHLCV"):
            parse_ohlcv_payload(payload([candle("2026-12-14")]), ASSET, NOW)

    def test_invalid_ohlc_bounds_are_rejected(self):
        bad = candle("2026-12-13")
        bad[2] = 106.0
        with self.assertRaisesRegex(ValueError, "invalid CMC OHLC bounds"):
            parse_ohlcv_payload(payload([bad]), ASSET, NOW)

    def test_duplicate_daily_candle_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate or unordered"):
            parse_ohlcv_payload(
                payload([candle("2026-12-12"), candle("2026-12-12")]),
                ASSET,
                NOW,
            )

    def test_high_time_outside_candle_is_rejected(self):
        bad = candle("2026-12-13", high_time="2026-12-14T00:00:00.000")
        with self.assertRaisesRegex(ValueError, "high time outside candle interval"):
            parse_ohlcv_payload(payload([bad]), ASSET, NOW)


if __name__ == "__main__":
    unittest.main()
