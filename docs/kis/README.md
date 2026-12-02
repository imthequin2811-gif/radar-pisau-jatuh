# Korea Investment & Securities (KIS) Open Trading API — Instrument Coverage

Status: SOURCE REVIEWED / INSTRUMENT UNIVERSE REFERENCE ONLY  
Repository: https://github.com/koreainvestment/open-trading-api  
Last checked: 2026-12-02  
Latest repository commit observed: `f098dc73cd418042d74f3c09c8dc6b80ee50f6a0` (2026-11-30)

## 1. What KIS provides

The official KIS Open Trading API sample repository documents these product categories:

- Domestic stocks
- Overseas stocks
- Domestic bonds
- Domestic futures and options
- Overseas futures and options
- ELW
- ETF/ETN
- Authentication and account functions

This is a securities-broker API, not a crypto exchange API. The reviewed repository does not document crypto Spot or perpetual trading-pair endpoints such as BTCUSDT, ETHUSDT or SOLUSDT. Do not treat KIS as a replacement for Binance crypto market data.

## 2. Domestic stock markets

The repository's domestic-stock master mapping includes:

- KOSPI
- KOSDAQ
- KONEX

The current domestic quote example documents market selectors:

- `J`: KRX
- `NX`: NXT
- `UN`: unified market

These are market selectors, not crypto pairs.

## 3. Overseas stock market codes

The official `stocks_info/overseas_stock_code.py` sample downloads these 11 overseas master-code files:

| Code | Market / venue |
|---|---|
| `NAS` | NASDAQ |
| `NYS` | New York Stock Exchange |
| `AMS` | NYSE American / AMEX |
| `SHS` | Shanghai |
| `SHI` | Shanghai Index |
| `SZS` | Shenzhen |
| `SZI` | Shenzhen Index |
| `TSE` | Tokyo |
| `HKS` | Hong Kong |
| `HNX` | Hanoi |
| `HSX` | Ho Chi Minh |

Additional US daytime session codes referenced by the overseas intraday-chart example:

- `BAY`: NYSE daytime session
- `BAQ`: NASDAQ daytime session
- `BAA`: AMEX daytime session

`BAY`, `BAQ` and `BAA` are session selectors for certain intraday requests, not three additional exchanges or separate instrument universes.

The overseas master files contain instrument metadata including exchange identifiers/codes/names, symbol, real-time symbol, local and English names, security type and currency. Security type is documented as 1=index, 2=stock, 3=ETP and 4=warrant. Therefore, a downloaded master list must be filtered by security type and current tradability before treating every row as a tradable stock.

Official source files:

- Master-code downloader: https://github.com/koreainvestment/open-trading-api/blob/main/stocks_info/overseas_stock_code.py
- Overseas stock API examples: https://github.com/koreainvestment/open-trading-api/tree/main/examples_user/overseas_stock
- Overseas stock function definitions: https://github.com/koreainvestment/open-trading-api/blob/main/examples_user/overseas_stock/overseas_stock_functions.py

The downloader fetches the current master files from KIS's public master-data host and can export a combined Excel workbook. The actual symbol universe is dynamic; do not hardcode a static ticker list as complete.

## 4. Futures and options coverage

The official repository's master-file mapping includes:

### Domestic futures/options
- Stock futures master
- Index futures master
- CME-linked futures master
- Commodity futures master
- Eurex options master

### Overseas futures/options
- Overseas futures master
- Overseas index master

These are product families, not a fixed list of quote-currency pairs. The exact contract universe must be refreshed from the relevant KIS master files and checked for expiry, contract month, exchange and tradability before use.

## 5. ETF/ETN, ELW and bonds

The repository also documents:

- ETF/ETN APIs
- ELW quote APIs
- Domestic bond APIs

The README notes that ETF/ETN is an API category but does not use a separate master file in the MCP master mapping.

## 6. Connection and credential boundaries

KIS API calls require the user's own KIS Developers registration and application credentials for authenticated requests. The repository's setup guide describes App Key, App Secret, account configuration and separate paper/production settings.

Do not place App Keys, App Secrets, account numbers or other credentials in this repository, HTML source, public issues or this documentation.

This file records instrument coverage only. It does not enable account access, order placement or live trading.

## 7. Recommended use in the Radar project

- Keep Binance Spot as the crypto OHLCV source for BTCUSDT, ETHUSDT, SOLUSDT and BNBUSDT.
- Treat KIS as an optional additional source for listed equities, ETFs/ETNs, bonds, indices and futures/options.
- Download KIS master files dynamically when a KIS instrument universe is needed.
- Preserve each instrument's exchange, symbol, currency, security type, contract expiry and source timestamp.
- Do not mix KIS instruments with Binance crypto pairs or combine their candles without explicit market/session normalization.
- Keep this integration read-only until the user separately approves a specific KIS data connection and scope.
