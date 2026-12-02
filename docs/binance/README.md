# Binance Spot API — Official Reference and Radar Integration

Status: DOCUMENTATION REGISTERED / MARKET-DATA PIPELINE ALREADY ACTIVE  
Last checked: 2026-12-02

## 1. Canonical official documentation

The older repository binance-exchange/binance-official-api-docs points users to the current official documentation repository:

- Official docs: https://github.com/binance/binance-spot-api-docs
- REST API: https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md
- WebSocket market-data streams: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md
- Market-data-only FAQ: https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md
- Official API announcements: https://t.me/binance_api_announcements

Do not mirror the old repository as the authoritative source. Keep this index and link to Binance's maintained documentation so endpoint changes remain traceable to the source.

## 2. Existing integration in this repository

The Binance Spot market-data collector already exists:

- Collector: refresh_binance_spot.py
- Indicator/radar builder: build_radar.py
- Scheduled workflow: .github/workflows/main.yml
- Daily OHLCV archive: data/binance/{BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT}_1D_source.csv
- Radar output: data/radar/

The collector uses public REST endpoints:

- GET /api/v3/time — Binance server clock.
- GET /api/v3/klines — daily Spot OHLCV.
- Primary host: https://data-api.binance.vision
- Fallback host: https://api.binance.com

These public market-data requests do not require a Binance API key or secret. Do not add trading credentials to this read-only data pipeline.

## 3. Current operating evidence

At the time of this registration, the repository's main branch had a recent automated commit:

- Commit: e16a1c41c8b7b6491bc90f543051383c6fc2b3ce
- Commit message: Auto update Binance Spot OHLCV
- Commit time: 2026-12-02 06:19:29 UTC (13:19:29 WIB)

The four daily source archives each contained 1,004 rows, from 2024-03-04 through the current 2026-12-02 RUNNING daily candle when checked. This demonstrates that the scheduled market-data collection has recently executed; it is not a guarantee that every future Actions run will succeed.

## 4. Important interval and timestamp limitations

Binance Spot REST Klines documents native intervals such as 1d and 3d; it does not expose native 4D, 6D, 12D, 24D, 36D, 48D, or 96D Kline intervals.

The current build_radar.py constructs annual-anchored UTC 4D/6D/12D/18D buckets from daily data. These are derived aggregation buckets, not proof of TradingView-native timeframe boundaries.

Therefore:

1. Do not label derived Binance buckets as TradingView-native 4D–96D candles.
2. Do not use this integration alone to resolve native time / time_close conflicts.
3. Keep source daily OHLCV separate from derived timeframe outputs.
4. For native timeframe validation, use verified TradingView native timestamps and compare the aggregated OHLC against them.
5. Do not silently change the anchor, timezone, WMA/CCI settings, or frozen strategy benchmarks.

## 5. Rate-limit and reliability rules

Follow Binance's current REST documentation:

- Treat HTTP 429 as a back-off instruction; honor Retry-After where supplied.
- Do not continue retrying aggressively after HTTP 429.
- HTTP 418 indicates an IP ban; stop requests until the ban expires.
- Keep request volume low; the current collector requests only the required daily data.
- Preserve previously CLOSED candles and reject conflicting historical OHLCV.
- Keep multi-symbol snapshots aligned to the same UTC day.

## 6. What this documentation change does — and does not do

This branch registers the canonical official documentation and records how the existing collector relates to it.

It does not:

- Copy Binance's entire documentation repository into this project.
- Change the existing Binance collector or schedule.
- Add trading, order, account, balance, or withdrawal permissions.
- Change any source archive, benchmark, indicator, or strategy DNA.
- Claim that derived 4D/6D/12D/18D bars are native TradingView bars.

## 7. Validation status

- Official documentation destination checked: PASS.
- Existing Binance collector and scheduled workflow located: PASS.
- Recent automated OHLCV update found: PASS.
- Native multi-day timestamp equivalence: NOT ESTABLISHED.
- Trading automation: NOT INCLUDED.
