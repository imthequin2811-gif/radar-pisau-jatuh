# Binance Spot API — Official Reference and Radar Integration

Status: DOCUMENTATION REGISTERED / READ-ONLY MARKET-DATA PIPELINE ACTIVE  
Last checked: 2026-12-02  
Official documentation changelog last updated: 2026-11-30

## 1. Canonical official documentation

The older repository `binance-exchange/binance-official-api-docs` states that Binance API documentation has moved. The canonical maintained repository is:

- Official docs: https://github.com/binance/binance-spot-api-docs
- REST API: https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md
- WebSocket API: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-api.md
- WebSocket market-data streams: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md
- Filters: https://github.com/binance/binance-spot-api-docs/blob/master/filters.md
- Errors: https://github.com/binance/binance-spot-api-docs/blob/master/errors.md
- Change log: https://github.com/binance/binance-spot-api-docs/blob/master/CHANGELOG.md
- Market-data-only FAQ: https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md
- Official API announcements: https://t.me/binance_api_announcements

Do not treat the old repository as the authoritative source and do not mirror the full documentation repository. Keep this index and link to Binance's maintained documentation so endpoint changes remain traceable.

## 2. Existing integration in this repository

The Binance Spot market-data collector already exists:

- Collector: `refresh_binance_spot.py`
- Indicator/radar builder: `build_radar.py`
- Scheduled workflow: `.github/workflows/main.yml`
- Daily OHLCV archive: `data/binance/{BTCUSDT,ETHUSDT,SOLUSDT,BNBUSDT}_1D_source.csv`
- Radar output: `data/radar/`

The collector uses public REST endpoints:

- `GET /api/v3/time` — Binance server clock.
- `GET /api/v3/klines` — daily Spot OHLCV.
- Primary host: `https://data-api.binance.vision`
- Fallback host: `https://api.binance.com`

These public market-data requests do not require a Binance API key or secret. Do not add trading credentials to this read-only data pipeline.

`GET /api/v3/exchangeInfo` is the official dynamic source for currently listed symbols, trading status, base/quote assets and symbol filters. It is a useful future validation/discovery endpoint; the current daily collector does not need it to fetch the four configured symbols.

## 3. Current operating evidence

The repository main branch has a recent automated OHLCV update:

- Commit: `e16a1c41c8b7b6491bc90f543051383c6fc2b3ce`
- Commit message: `Auto update Binance Spot OHLCV`
- Commit time: 2026-12-02 06:19:29 UTC (13:19:29 WIB)

The four daily source archives each contained 1,004 rows when checked, from 2024-03-04 through the 2026-12-02 RUNNING daily candle. This demonstrates a recent scheduled collection; it does not guarantee every future workflow run will succeed.

## 4. Official Kline interval and timestamp contract

Binance Spot REST `GET /api/v3/klines` documents these case-sensitive intervals:

- Seconds: `1s`
- Minutes: `1m`, `3m`, `5m`, `15m`, `30m`
- Hours: `1h`, `2h`, `4h`, `6h`, `8h`, `12h`
- Days: `1d`, `3d`
- Weeks: `1w`
- Months: `1M`

There is no native Binance Spot Kline interval for 4D, 6D, 12D, 18D, 24D, 36D, 48D or 96D. Those bars must be derived from lower-timeframe data.

Timestamp rules:

1. Binance timestamps are milliseconds by default.
2. Kline response element `0` is the candle open time.
3. Kline response element `6` is the candle close time, inclusive.
4. Kline `timeZone` defaults to `0` (UTC). If supplied, it changes the timezone used to interpret interval boundaries; `startTime` and `endTime` remain UTC.
5. The repository collector converts Binance's inclusive daily close time to an exclusive next-day boundary before storing `close_time_utc` in CSV. Thus a daily row opened at 2026-12-01 00:00 UTC stores 2026-12-02 00:00 UTC as its exclusive close boundary. Do not compare that CSV value directly to the raw API inclusive closeTime without accounting for the 1 ms difference.

For this repository's BTC/ETH/SOL/BNB daily source, keep `interval=1d` and UTC boundaries. Do not introduce a timezone offset silently.

## 5. Annual-reset 36D calendar contract

The requested 36D calendar is a custom annual aggregation, not a native Binance interval and not yet proven identical to TradingView's native 36D bars.

Approved calendar rule:

- Reset the anchor every January 1 at 00:00:00 UTC.
- Bucket start = January 1 + `36 × bucket_index` calendar days.
- Bucket end = the earlier of start + 36 days or January 1 of the next year.
- Store the bucket end as an exclusive UTC boundary.
- Aggregate OHLCV from the underlying daily rows only.
- Require every expected daily source row and CLOSED status before a full 36D bucket can be marked CLOSED.
- A current bucket remains RUNNING until all 36 daily candles have closed.
- The final 5-day remainder in a common year or 6-day remainder in a leap year is `YEAR_TAIL_PARTIAL`; it is informational only and must not be treated as a full 36D candle or used for 36D CCI/WMA/strategy decisions.

2026 full-bucket boundaries include:

`2026-01-01 → 2026-02-06 → 2026-03-14 → 2026-04-19 → 2026-05-25 → 2026-06-30 → 2026-08-05 → 2026-09-10 → 2026-10-16 → 2026-11-21 → 2026-12-27`

The final 2026 remainder is `2026-12-27 → 2027-01-01` (5 days), not another full 36D candle.

The independent OHLC/calendar audit is generated by `scripts/audit_annual_36d.py` and written to `data/radar/ANNUAL_36D_CALENDAR_AUDIT.csv`. It includes exact Unix-millisecond start/end boundaries so they can be compared directly with TradingView `time` and `time_close`. It does not calculate indicators or create trading signals.

Do not label derived Binance bars as TradingView-native. To establish native equivalence, compare at least 10 consecutive TradingView `time` / `time_close` values and OHLC against these UTC daily aggregates. Keep any unresolved native timestamp conflict quarantined.

## 6. Rate-limit and reliability rules

Follow Binance's current REST documentation:

- Treat HTTP 429 as a back-off instruction and honor `Retry-After` when supplied.
- Do not continue retrying aggressively after HTTP 429.
- HTTP 418 indicates an IP ban; stop requests until the ban expires.
- Keep request volume low; the current collector requests only the required daily data.
- Preserve previously CLOSED candles and reject conflicting historical OHLCV.
- Keep multi-symbol snapshots aligned to the same UTC day.
- Use WebSocket streams for live updates rather than excessive REST polling.

## 7. Recent official documentation changes checked

The official changelog is dated 2026-11-30. The recent entries include:

- 2026-11-30: planned SBE diff-depth/FIX SBE update-speed change from 20 ms to 10 ms on 2026-12-15 around 07:00 UTC.
- 2026-11-24: additional supported order-book depth levels.
- 2026-11-11: error-code documentation corrections, including `-1018 PARAM_OVERFLOW` and `-1108 BAD_ASSET`.

These changes do not create a native 36D Kline interval and do not alter the annual-reset 36D calendar contract above.

## 8. What this integration does — and does not do

It does:

- Register Binance's canonical official documentation.
- Retain read-only daily Spot OHLCV collection for BTCUSDT, ETHUSDT, SOLUSDT and BNBUSDT.
- Preserve source timestamps and commit provenance.
- Produce an independent annual-reset 36D OHLC/calendar audit.

It does not:

- Copy Binance's entire documentation repository into this project.
- Add account, order, withdrawal or trading permissions.
- Change frozen strategy benchmarks, indicator settings or strategy DNA.
- Claim that custom 4D–96D bars are native Binance or TradingView bars.
- Use the partial year-end remainder as a complete 36D candle.

## 9. Validation status

- Canonical official documentation destination: PASS.
- Existing Binance collector and scheduled workflow: PASS.
- Recent automated OHLCV update observed: PASS.
- Annual-reset 36D boundary self-check: PASS in the audit script.
- Annual-reset 36D source OHLC audit: generated by the scheduled workflow.
- Native TradingView `time` / `time_close` equivalence: NOT ESTABLISHED until native chart timestamps are supplied and matched.
- Automated trading: NOT INCLUDED.
