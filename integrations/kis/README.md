# KIS Read-Only Market-Data Integration

Status: **PROVISIONAL**. This branch is isolated from main and is not yet approved as a production data source.

## Scope

This adapter uses the official Korea Investment & Securities (KIS) overseas-stock daily-price endpoint:

- Upstream sample repository: https://github.com/koreainvestment/open-trading-api
- Official API portal: https://apiportal.koreainvestment.com
- Daily price endpoint: /uapi/overseas-price/v1/quotations/dailyprice
- Transaction ID: HHDFS76240000
- Daily interval: GUBN=0
- Adjusted-price request: MODP=1 by default

Only market quotations are requested. There are no order, account, balance, position, or trading functions in this integration.

## Credentials

Set these environment variables locally or as GitHub Actions Secrets:

- KIS_APP_KEY
- KIS_APP_SECRET

Do not place credentials, access tokens, account numbers, or token cache files in the repository. The adapter obtains a short-lived access token in memory and does not persist it.

## Run a TQQQ daily-price collection

    export KIS_APP_KEY="..."
    export KIS_APP_SECRET="..."

    python integrations/kis/kis_market_data.py \
      --symbol TQQQ \
      --exchange NAS \
      --start-date 2020-02-11 \
      --end-date 2026-12-01 \
      --max-pages 10 \
      --output data/kis/TQQQ_daily_kis.csv

The start date above is an example only. Actual coverage depends on KIS symbol support, API history limits, and continuation responses. If the API does not reach the requested start date, the collector refuses to write an archive unless --allow-partial is explicitly supplied.

The collector writes:

- A normalized CSV containing exchange trading date, OHLCV, turnover, symbol, exchange, and the requested adjustment flag.
- A .meta.json sidecar recording endpoint, parameters, coverage, page count, retrieval time, adjustment caveat, and validation status.

Existing files are protected. Use a new output path, or explicitly pass --overwrite when replacement is intended.

## Offline tests

    python -m unittest discover -s tests -p "test_kis_market_data.py" -v

The tests validate row normalization, OHLC relationships, date parsing, page-overlap deduplication, conflicting duplicates, and non-negative volume. They do not require KIS credentials or make network calls.

## Data-quality and R63 limitations

1. KIS returns a trading date, not native intraday time and time_close. It cannot independently prove TradingView-native 4D/6D/12D/24D/36D/48D/96D candle boundaries.
2. MODP=1 requests KIS adjusted-price mode. Do not assume it is identical to total-return/dividend-adjusted prices or another vendor's split-adjustment basis.
3. Confirm that KIS supports TQQQ on NAS, inspect the actual response schema, and verify pagination before treating a collection as complete.
4. Cross-check at least 10 overlapping closed sessions against an independent source, including corporate-action periods where possible.
5. Keep the frozen R59 BTC and TQQQ archives unchanged. KIS data remains a separate validation copy until all promotion gates in source_registry.json pass.
6. No strategy, indicator, timeframe aggregation, or benchmark is changed by this adapter.

## Promotion status

This branch contains the adapter, offline tests, and source registry only. Live API validation is pending user-provided KIS credentials. No scheduled workflow has been enabled.
