import datetime as dt
import unittest
from collect import HISTORY_START, SYMBOLS, UTC, coverage_time, daily_yahoo, parse_ndth, quote_yahoo, rows_sha256, validate_row


class R103MarketDataTests(unittest.TestCase):
    def test_required_symbols_are_mapped_without_aliasing_brent_to_wti(self):
        self.assertEqual(SYMBOLS["GC1!"], "GC=F")
        self.assertEqual(SYMBOLS["SI1!"], "SI=F")
        self.assertEqual(SYMBOLS["HG1!"], "HG=F")
        self.assertEqual(SYMBOLS["CL1!"], "CL=F")
        self.assertEqual(SYMBOLS["BRN1!"], "BZ=F")
        self.assertNotEqual(SYMBOLS["BRN1!"], SYMBOLS["CL1!"])
        self.assertEqual(SYMBOLS["NG1!"], "NG=F")
        self.assertEqual(SYMBOLS["META"], "META")
        self.assertEqual(SYMBOLS["SQQQ"], "SQQQ")
        self.assertIn("VIX", SYMBOLS)
        self.assertNotIn("NDTH", SYMBOLS)

    def test_history_start_dates_are_explicit(self):
        self.assertEqual(HISTORY_START["TQQQ"], dt.date(2010, 2, 11))
        self.assertEqual(HISTORY_START["SQQQ"], dt.date(2010, 2, 11))
        self.assertEqual(HISTORY_START["META"], dt.date(2012, 5, 18))

    def test_rows_checksum_is_deterministic_and_order_sensitive(self):
        rows = [{"date": "2026-11-27", "open": 10, "high": 12, "low": 9, "close": 11}]
        self.assertEqual(rows_sha256(rows), rows_sha256(rows))
        self.assertNotEqual(rows_sha256(rows), rows_sha256(rows + [{"date": "2026-11-28"}]))

    def test_invalid_ohlc_rejected(self):
        with self.assertRaises(ValueError):
            validate_row({"date": "2026-11-16", "open": 20, "high": 21, "low": 19, "close": 22})

    def test_negative_wti_futures_prices_are_preserved_when_explicitly_allowed(self):
        row = {"date": "2020-04-20", "open": 18.27, "high": 18.27, "low": -40.32, "close": -37.63}
        self.assertEqual(validate_row(row, allow_negative=True)["close"], -37.63)
        with self.assertRaises(ValueError):
            validate_row(row)

    def test_optional_volume_and_adjusted_close_validation(self):
        row = {"date": "2026-11-16", "open": 20, "high": 22, "low": 19, "close": 21,
               "volume": 1000, "adj_close": 20.8, "dividend": 0, "split": 0}
        self.assertEqual(validate_row(row)["volume"], 1000)
        with self.assertRaises(ValueError):
            validate_row(dict(row, volume=-1))

    def test_daily_yahoo_keeps_close_adjclose_volume_dividend_and_split_separate(self):
        t1 = int(dt.datetime(2024, 1, 2, 5, tzinfo=UTC).timestamp())
        t2 = int(dt.datetime(2024, 1, 3, 5, tzinfo=UTC).timestamp())
        payload = {
            "meta": {"symbol": "TQQQ", "exchangeTimezoneName": "America/New_York",
                     "currentTradingPeriod": {"regular": {"start": t2 + 3600, "end": t2 + 8 * 3600}}},
            "timestamp": [t1, t2],
            "indicators": {
                "quote": [{"open": [10.0, 11.0], "high": [12.0, 13.0], "low": [9.0, 10.0],
                           "close": [11.0, 12.0], "volume": [1000, 2000]}],
                "adjclose": [{"adjclose": [10.5, 11.4]}],
            },
            "events": {
                "dividends": {str(t2): {"date": t2, "amount": 0.1}},
                "splits": {str(t1): {"date": t1, "numerator": 2, "denominator": 1}},
            },
        }
        result = daily_yahoo(payload, dt.datetime(2024, 1, 4, 22, tzinfo=UTC), "TQQQ", min_rows=1)
        rows = result["rows"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["close"], 11.0)
        self.assertEqual(rows[0]["adj_close"], 10.5)
        self.assertEqual(rows[0]["volume"], 1000)
        self.assertEqual(rows[0]["split"], 2.0)
        self.assertEqual(rows[1]["dividend"], 0.1)
        self.assertEqual(result["audit"]["rejectedRows"], 0)

    def test_current_session_daily_bar_is_not_final(self):
        t1 = int(dt.datetime(2024, 1, 2, 5, tzinfo=UTC).timestamp())
        t2 = int(dt.datetime(2024, 1, 3, 5, tzinfo=UTC).timestamp())
        payload = {
            "meta": {"symbol": "TQQQ", "exchangeTimezoneName": "America/New_York",
                     "currentTradingPeriod": {"regular": {"start": t2, "end": t2 + 16 * 3600}}},
            "timestamp": [t1, t2],
            "indicators": {"quote": [{"open": [10.0, 11.0], "high": [12.0, 13.0], "low": [9.0, 10.0],
                                      "close": [11.0, 12.0], "volume": [1000, 2000]}]},
        }
        result = daily_yahoo(payload, dt.datetime(2024, 1, 3, 16, tzinfo=UTC), "TQQQ", min_rows=1)
        self.assertEqual([r["date"] for r in result["rows"]], ["2024-01-02"])

    def test_quote_does_not_claim_verified_realtime(self):
        now = dt.datetime(2026, 11, 17, tzinfo=UTC)
        q = quote_yahoo({"meta": {"symbol": "DX-Y.NYB", "regularMarketPrice": 103.5,
                                  "regularMarketTime": now.timestamp() - 30,
                                  "currentTradingPeriod": {"regular": {"start": now.timestamp() - 3600,
                                                                       "end": now.timestamp() + 3600}}}}, now)
        self.assertFalse(q["liveVerified"])
        self.assertIsNone(q["delaySeconds"])

    def test_future_quote_rejected(self):
        now = dt.datetime(2026, 11, 17, tzinfo=UTC)
        with self.assertRaises(ValueError):
            quote_yahoo({"meta": {"symbol": "^VIX", "regularMarketPrice": 25,
                                  "regularMarketTime": now.timestamp() + 600}}, now)

    def test_weekend_coverage_does_not_claim_next_weekday_close(self):
        now = dt.datetime(2026, 11, 15, 8, tzinfo=UTC)
        self.assertEqual(coverage_time("2026-11-13", now), "2026-11-15T08:00:00+00:00")

    def test_ndth_current_session_is_not_automatically_final(self):
        page = ("Nasdaq 100 Stocks Above 200-Day Average"
                "<table><tr><td>16 Nov 26</td><td>52</td><td>55</td><td>48</td><td>49.5</td></tr>"
                "<tr><td>13 Nov 26</td><td>54</td><td>56</td><td>52</td><td>55</td></tr></table>")
        during = dt.datetime(2026, 11, 16, 19, tzinfo=UTC)
        after = dt.datetime(2026, 11, 17, 1, tzinfo=UTC)
        self.assertEqual(parse_ndth(page, during)["rows"][-1]["date"], "2026-11-13")
        self.assertEqual(parse_ndth(page, after)["rows"][-1]["date"], "2026-11-16")


if __name__ == "__main__":
    unittest.main()
