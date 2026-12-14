# radar-pisau-jatuh
Scanner saham, crypto, forex dan komoditas menggunakan CCI20, WMA5, serta timeframe 4D/6D/12D/18D.

Dashboard default dan ZIP pemulihan tersedia di [indeks Master Lock Radar aktif](https://github.com/imthequin2811-gif/radar-pisau-jatuh-backup/blob/main/MASTER-AKTIF.md). Repositori ini menyediakan feed data dan kolektor yang dipakai Radar.

## Binance API documentation

The official Binance Spot API documentation and the existing read-only market-data integration are indexed in [docs/binance](docs/binance/README.md).
## Market-data source status

The active scheduled collector uses the official Binance Spot Daily CLOSED data pipeline only. The former CoinMarketCap API collector has been removed from the active workflow. CMC via GitHub is rejected by the owner (2026-12-14). Its CSV datasets are removed from the active tree; historical Git commits are provenance only and must not be restored or consumed. See [source rejection policy](docs/CMC_GITHUB_REJECTION.json). Independent authorized native CMC routes are unaffected.

## Global provider lock — 2026-12-14

Owner decision: OKX is permanently rejected for active operations, including default, fallback, recovery, REST/WS collectors, schedules, chart routing and active caches. CMC GitHub remains rejected; independent authorized CMC Native/Public/Historical/Keyless access is unaffected. Binance Spot via this GitHub pipeline and existing DeFiLlama remain authorized. Direct Binance API outside GitHub is forbidden; Coinalyze is excluded. Historical research and predecessor receipts are provenance only, not operational fallback. The disabled BONK CMC/Coinalyze workflow is removed; its research evidence is retained and must not be reactivated. The local R06 Master System still requires an authorized provider-binding migration; this repository policy is not a claim of runtime or chart acceptance. Canonical policy: https://docs.google.com/document/d/17eeC9RZ5axHf9mUKJVQ1_F0QpTvotZ1nFTVgCkMcTNY/edit


## Long-history research archives

The GitHub repository now includes the official Binance Vision 1D historical Spot backfill and separate research-only Gold/Brent references. The existing TQQQ Yahoo daily archive is extended to 2010-02-11. Source identity, licensing, timestamp/session and production boundaries are documented in [data/research_history/README.md](data/research_history/README.md). These additions do not promote research-only references into production or change the CMC GitHub rejection.
