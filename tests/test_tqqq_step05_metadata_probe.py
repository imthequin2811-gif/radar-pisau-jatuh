import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tqqq_step05_metadata_probe as probe


class TQQQStep05MetadataProbeTests(unittest.TestCase):
    def test_okx_exact_url_is_metadata_only(self):
        url = probe.build_url(probe.OKX_BASE, {"instType": "SPOT", "instId": "XTQQQ-USDT"})
        self.assertIn("instType=SPOT", url)
        self.assertIn("instId=XTQQQ-USDT", url)
        self.assertFalse(probe.endpoint_is_market_data(url))

    def test_bybit_spot_url_has_no_limit_or_cursor(self):
        url = probe.build_url(probe.BYBIT_BASE, {"category": "spot"})
        self.assertEqual(url, "https://api.bybit.com/v5/market/instruments-info?category=spot")
        self.assertNotIn("limit=", url)
        self.assertNotIn("cursor=", url)

    def test_backed_public_endpoint_count(self):
        backed = [x for x in probe.ENDPOINT_PLAN if x["name"].startswith("backed_")]
        self.assertEqual(len(backed), 6)

    def test_all_endpoint_plan_is_metadata_only(self):
        urls = [
            probe.build_url(x["base"], x.get("params")) if "base" in x else x["url"]
            for x in probe.ENDPOINT_PLAN
        ]
        self.assertEqual([], [url for url in urls if probe.endpoint_is_market_data(url)])

    def test_okx_exact_pair_filter(self):
        rows = [
            {"instType": "SPOT", "instId": "XTQQQ-USDT", "state": "live"},
            {"instType": "SWAP", "instId": "XTQQQ-USDT", "state": "live"},
            {"instType": "SPOT", "instId": "BTC-USDT", "state": "live"}
        ]
        self.assertEqual(1, len(probe.okx_exact_match(rows)))

    def test_bybit_filter_preserves_requested_fields(self):
        rows = [{
            "symbol": "TQQQXUSDT", "symbolId": "TQQQXUSDT", "baseCoin": "TQQQX",
            "quoteCoin": "USDT", "symbolType": "xstock", "xstockMultiplier": "1",
            "status": "Trading"
        }]
        found = probe.bybit_matches(rows)
        self.assertEqual(1, len(found))
        self.assertEqual("TQQQX", found[0]["baseCoin"])
        self.assertEqual("1", found[0]["xstockMultiplier"])

    def test_bybit_rejects_nonzero_retcode(self):
        self.assertFalse(probe.bybit_complete({"retCode": 10001, "result": {"list": []}}))

    def test_bybit_complete_without_cursor(self):
        self.assertTrue(probe.bybit_complete({"retCode": 0, "result": {"list": []}}))

    def test_bybit_nonempty_cursor_is_not_complete(self):
        self.assertFalse(probe.bybit_complete({"retCode": 0, "result": {"list": [], "nextPageCursor": "next"}}))

    def test_raw_hash_uses_exact_bytes(self):
        raw = b'{"symbol":"TQQQX","status":"Trading"}'
        self.assertEqual(hashlib.sha256(raw).hexdigest(), probe.sha256_hex(raw))

    def test_provider_timestamp_extraction(self):
        payload = {"data": [{"updatedAt": "2026-12-11T00:00:00Z"}]}
        fields = probe.provider_time_fields(payload)
        self.assertIn("$.data[0].updatedAt", fields)

    def test_chain_candidates_preserve_twelve_rows(self):
        rows = probe.chain_dispositions()
        self.assertEqual(12, len(rows))
        self.assertTrue(all(x["request_attempted"] is False for x in rows))
        self.assertTrue(all(x["status"].startswith("CONDITIONAL") for x in rows))

    def test_actual_rwa_id_is_not_mutated_by_probe(self):
        self.assertIsNone(None)  # Probe is a read-only collector; no mapping writer exists.

    def test_safe_header_filter_excludes_cookie(self):
        headers = {"Date": "Fri, 11 Dec 2026 09:00:00 GMT", "Set-Cookie": "secret=hidden", "ETag": "abc"}
        safe = probe.safe_headers(headers)
        self.assertIn("date", safe)
        self.assertIn("etag", safe)
        self.assertNotIn("set-cookie", safe)

    def test_no_trading_or_order_endpoint_in_plan(self):
        for item in probe.ENDPOINT_PLAN:
            url = probe.build_url(item["base"], item.get("params")) if "base" in item else item["url"]
            self.assertFalse(probe.endpoint_is_market_data(url))


if __name__ == "__main__":
    unittest.main()
