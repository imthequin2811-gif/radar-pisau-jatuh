# Research-only long-history reference archives

These files extend historical research coverage. They are not automatically promoted to Master Candle, canonical CLOSED, scoring, or production sources.

## Gold — daily OHLC research reference

- Local archive: `GOLD_D1_PUBLIC_DOMAIN.csv`
- Upstream: `tohaitrieu/market-history`, `data/commodities/GOLD/GOLD-D1.csv`
- Upstream blob SHA: `e60b297a4c1daf54aaee2855d232c19ccc5d2d76`
- Declared license: Public domain (as stated by the upstream repository README).
- Coverage: 6,420 rows, 2001-06-03 21:00 through 2026-02-05 21:00.
- Fields: Asset, TimeFrame, Time, Open, High, Low, Close, Year, Quarter, Month, Week.
- Basic checks: zero duplicate date labels; zero OHLC-bound violations; every timestamp is the naive wall-clock label 21:00; 1,303 weekend rows.
- Critical limitation: the upstream README does not identify the original market-data provider, venue, or timezone. Preserve the timestamp exactly; do not relabel it UTC or treat it as an exchange-native closed candle. It is a provisional GOLD/XAUUSD-style OHLC research proxy only.
- Independent sanity check: against the separate FRED LBMA AM gold-fix mirror (1969-01-02 to 2019-12-31), 3,731 overlapping date labels had close correlation 0.99944 and mean absolute close divergence 1.018%. This supports broad gold-price alignment only; it does not prove identical instrument, fixing time, session, or source lineage.
- FRED mirror inspected but not copied: `robintux/Datasets4StackOverFlowQuestions/GOLDAMGBD228NLBM_1969-2020.csv`. Its redistribution rights were not verified, and it contains 411 blank observations among 13,305 rows. Do not merge it into the OHLC proxy.

## Brent — EIA daily spot-price reference

- Local archive: `BRENT_EIA_SPOT_DAILY_CLOSE.csv`
- Upstream: `datasets/oil-prices`, `data/brent-daily.csv`
- Upstream blob SHA: `9f31f51f765dda53693a1336ad27001f4c18a353`
- Underlying series: U.S. Energy Information Administration, Europe Brent Spot Price FOB, USD per barrel.
- Coverage: 9,147 daily observations, 1987-05-20 through 2026-12-08.
- Fields: Date, Price. Basic checks: zero duplicate dates, zero invalid/non-positive prices, zero weekend observations.
- Critical limitation: this is close/reference-price-only data. It has no open, high, low, or volume. Do not manufacture OHLC, candle colour, wick geometry, or volume. It can support close-only CCI/WMA and price-pivot research, not candle-colour entry rules.
- Attribution: Source: U.S. Energy Information Administration, Europe Brent Spot Price FOB (retrieved 2026-12-14). The upstream package documents EIA source data and public-domain terms for its additional work.

## Integration boundaries

- Keep each series in its own instrument/source identity. Do not merge Gold proxy rows with PAXG/XAUt token rows, or Brent EIA spot closes with Brent futures/derivative/token rows.
- Calendar/session, publication time, source timezone, and finality remain UNKNOWN unless the provider documents them.
- Research-only files are not inputs to automated production signals until source identity, rights, timestamp/session contract, continuity, and CLOSED eligibility are independently accepted.
- CMC GitHub remains REJECTED and is not restored, read, or used by this extension.
- Binance Spot history remains sourced only through the authorized GitHub Actions workflow; no direct Binance calls are made from ChatGPT.


## Binance Spot — full historical CLOSED archive

- Local canonical raw files remain under `data/binance/`: BTCUSDT, ETHUSDT, SOLUSDT and BNBUSDT, 1D Spot OHLCV.
- Backfill transport: the official Binance Vision monthly ZIP archive at `data.binance.vision`, executed only in GitHub Actions by `.github/workflows/binance-history-backfill.yml`.
- Each monthly ZIP's published SHA256 checksum was downloaded and verified before parsing. The monthly archive overlaps March 2024 with the pre-existing cache; existing overlapping OHLCV was preserved and matched before merge.
- Binance Spot source rows: BTCUSDT 3,406 rows (2017-08-17 to 2026-12-13); ETHUSDT 3,406 rows (2017-08-17 to 2026-12-13); BNBUSDT 3,325 rows (2017-11-06 to 2026-12-13); SOLUSDT 2,316 rows (2020-08-11 to 2026-12-13).
- Readback checks: zero duplicate timestamps, zero calendar gaps, zero OHLC-bound failures, all rows explicitly marked CLOSED. Timestamp parser handles the Binance Spot archive's switch from milliseconds to microseconds on 2025-01-01.
- Official source terms: Binance Vision Dataset Terms v1.0 (last updated 2026-08-26) apply CC BY-NC-SA 4.0 and limit use to non-commercial personal research/backtesting. They prohibit live proprietary trading execution, commercial order generation and paid signal distribution. Keep this archive research-only and retain Binance Vision attribution and the same license on redistributed derivatives.
- The active incremental collector remains the existing GitHub Actions route. No direct Binance call was made by ChatGPT. The full-history backfill does not itself rebuild Radar outputs.

## TQQQ — extended daily OHLC archive

- Existing archive: `data/tqqq_radar/market-data.json`; existing GitHub collector now requests Yahoo Finance from 2010-02-11 using explicit period bounds.
- Readback: 4,235 daily rows, 2010-02-11 through 2026-12-11; zero duplicate dates, zero OHLC-bound violations, zero weekend rows. The 920 date gaps are expected NASDAQ non-trading days (weekends/holidays), not filled or interpolated.
- Yahoo OHLC is split-adjusted, not dividend-adjusted; no volume is present. The dashboard display start is now 2010-02-11.
- Keep as a research archive only: provider redistribution rights and a native Nasdaq feed receipt are not certified. Do not merge this series with CMC tokenized TQQQ or TQQQx/xTQQQ representations.
