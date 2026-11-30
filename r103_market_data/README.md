# R103 STEP 02 — candidate market data

This directory is a candidate-only data pipeline. It does not modify R102 or the existing main-branch collector and does not place orders.

| Original symbol | Candidate provider symbol | Provider | Identity / limitation |
|---|---|---|---|
| GC1! | GC=F | Yahoo Finance | COMEX Gold futures candidate; rollover/back-adjustment not independently verified |
| SI1! | SI=F | Yahoo Finance | COMEX Silver futures candidate; rollover not independently verified |
| HG1! | HG=F | Yahoo Finance | COMEX Copper futures candidate; rollover not independently verified |
| CL1! | CL=F | Yahoo Finance | NYMEX WTI crude candidate; rollover not independently verified |
| BRN1! | BZ=F | Yahoo Finance | Brent last-day financial futures candidate; not assumed identical to ICE BRN1! |
| NG1! | NG=F | Yahoo Finance | NYMEX Henry Hub natural gas candidate; rollover not independently verified |
| VIX | Cboe VIX History CSV | Cboe | Official VIX daily OHLC source |
| NDTH | INDEX:NDTH / EODData | TradingView / EODData | Actual Nasdaq 100 Stocks Above 200-Day Average; EOD only |
| META | META | Yahoo Finance | Meta Platforms Inc. common stock |
| TQQQ / SQQQ | TQQQ / SQQQ | Yahoo Finance | Split-adjusted OHLC; adj_close and corporate-action events stored separately |

Rules:
- Yahoo continuous futures are candidates, not certified one-to-one replacements for TradingView continuous 1! series.
- Preserve raw close separately from adj_close.
- Preserve volume, dividend events and split ratios when supplied.
- Do not fabricate Open, High, Low, Volume, or missing sessions.
- Keep EOD candles separate from timestamped quotes.
- On provider failure, preserve prior data and original retrieval timestamps.
- The workflow writes only to this candidate branch and only to data/r103_market_data/market-data.json.
