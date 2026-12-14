import unittest

from backfill_binance_history import paginate_candles
from refresh_binance_spot import DAY_MS


class BinanceHistoryBackfillTests(unittest.TestCase):
    def candle(self, start):
        return [start, "1", "2", "0.5", "1.5", "10", start + DAY_MS - 1]

    def test_paginates_oldest_first_without_overlap(self):
        start = (1_500_000_000_000 // DAY_MS) * DAY_MS
        candles = [self.candle(start + i * DAY_MS) for i in range(1001)]
        calls = []

        def page(cursor):
            calls.append(cursor)
            if cursor == 0:
                return candles[:1000]
            return candles[1000:]

        now_ms = candles[-1][6] + 1
        result = paginate_candles("BTCUSDT", now_ms, page)
        self.assertEqual(len(result), 1001)
        self.assertEqual(result[0][0], candles[0][0])
        self.assertEqual(result[-1][0], candles[-1][0])
        self.assertEqual(len(calls), 2)

    def test_running_last_candle_is_not_promoted(self):
        start = (1_700_000_000_000 // DAY_MS) * DAY_MS
        candles = [self.candle(start + i * DAY_MS) for i in range(3)]
        now_ms = candles[2][0] + 1000
        result = paginate_candles("ETHUSDT", now_ms, lambda _cursor: candles)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[-1][0], candles[1][0])

    def test_repeated_page_is_rejected(self):
        start = (1_600_000_000_000 // DAY_MS) * DAY_MS
        candles = [self.candle(start + i * DAY_MS) for i in range(1000)]
        with self.assertRaises(ValueError):
            paginate_candles("BTCUSDT", candles[-1][6] + 1, lambda _cursor: candles)


if __name__ == "__main__":
    unittest.main()
