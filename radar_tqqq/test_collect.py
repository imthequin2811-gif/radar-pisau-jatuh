import datetime as dt
import json
import unittest
from unittest.mock import patch
import urllib.parse
from collect import coverage_time, daily_yahoo, parse_ndth, quote_yahoo, validate_row, yahoo, UTC

class DataSafetyTests(unittest.TestCase):
    def test_missing_monday_prevents_false_tuesday_close(self):
        now = dt.datetime(2026, 11, 17, 1, tzinfo=UTC)
        self.assertEqual(coverage_time('2026-11-13', now), '2026-11-16T00:00:00+00:00')
        self.assertEqual(coverage_time('2026-11-16', now), '2026-11-17T00:00:00+00:00')

    def test_weekend_can_finish_closed_calendar_bucket(self):
        now = dt.datetime(2026, 11, 15, 8, tzinfo=UTC)
        self.assertEqual(coverage_time('2026-11-13', now), '2026-11-15T08:00:00+00:00')

    def test_tqqq_max_history_accepts_pre_2020_rows_without_changing_default_cutoff(self):
        start = dt.datetime(2010, 2, 11, tzinfo=UTC)
        stamps = [int((start + dt.timedelta(days=i)).timestamp()) for i in range(300)]
        values = [5.0 + i / 100 for i in range(300)]
        fixture = {
            'meta': {
                'exchangeTimezoneName': 'UTC',
                'currentTradingPeriod': {'regular': {'start': 0, 'end': 0}},
            },
            'timestamp': stamps,
            'indicators': {'quote': [{
                'open': values, 'high': [v + 0.2 for v in values],
                'low': [v - 0.2 for v in values], 'close': values,
            }]},
        }
        now = dt.datetime(2026, 12, 14, tzinfo=UTC)
        with self.assertRaises(ValueError):
            daily_yahoo(fixture, now)
        rows = daily_yahoo(fixture, now, min_date=dt.date(2010, 1, 1))
        self.assertEqual(len(rows), 300)
        self.assertEqual(rows[0]['date'], '2010-02-11')

    def test_yahoo_history_request_uses_period_bounds_not_range_max(self):
        payload = json.dumps({'chart': {'result': [{'meta': {'symbol': 'TQQQ'}}]}})
        with patch('collect.download', return_value=payload) as mocked:
            yahoo('TQQQ', '1d', period1=1265846400, period2=1797206400)
        request_url = mocked.call_args.args[0]
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(request_url).query)
        self.assertEqual(query['period1'], ['1265846400'])
        self.assertEqual(query['period2'], ['1797206400'])
        self.assertNotIn('range', query)

    def test_future_and_invalid_quotes_rejected(self):
        now = dt.datetime(2026, 11, 17, tzinfo=UTC)
        with self.assertRaises(ValueError):
            quote_yahoo({'meta': {'symbol': '^VIX', 'regularMarketPrice': 25, 'regularMarketTime': now.timestamp()+600}}, now)
        with self.assertRaises(ValueError):
            validate_row({'date':'2026-11-16','open':20,'high':21,'low':19,'close':22})

    def test_quote_does_not_claim_verified_realtime(self):
        now = dt.datetime(2026, 11, 17, tzinfo=UTC)
        q = quote_yahoo({'meta':{'symbol':'DX-Y.NYB','regularMarketPrice':103.5,'regularMarketTime':now.timestamp()-30}}, now)
        self.assertFalse(q['liveVerified'])
        self.assertIsNone(q['delaySeconds'])
        self.assertEqual(q['asOf'],'2026-11-16T23:59:30+00:00')

    def test_ndth_current_session_is_not_automatically_final(self):
        page='Nasdaq 100 Stocks Above 200-Day Average<table><tr><td>16 Nov 26</td><td>52</td><td>55</td><td>48</td><td>49.5</td></tr><tr><td>13 Nov 26</td><td>54</td><td>56</td><td>52</td><td>55</td></tr></table>'
        during=dt.datetime(2026,11,16,19,tzinfo=UTC)
        after=dt.datetime(2026,11,17,1,tzinfo=UTC)
        self.assertEqual(parse_ndth(page,during)[-1]['date'],'2026-11-13')
        self.assertEqual(parse_ndth(page,after)[-1]['date'],'2026-11-16')

if __name__=='__main__':unittest.main()
