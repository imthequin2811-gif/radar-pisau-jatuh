# radar-pisau-jatuh
Scanner saham, crypto, forex dan komoditas menggunakan CCI20, WMA5, serta timeframe 4D/6D/12D/18D.

Dashboard default dan ZIP pemulihan tersedia di [indeks Master Lock Radar aktif](https://github.com/imthequin2811-gif/radar-pisau-jatuh-backup/blob/main/MASTER-AKTIF.md). Repositori ini menyediakan feed data dan kolektor yang dipakai Radar.

## Binance API documentation

The official Binance Spot API documentation and the existing read-only market-data integration are indexed in [docs/binance](docs/binance/README.md).
## Market-data source status

The active scheduled collector uses the official Binance Spot Daily CLOSED data pipeline only. The former CoinMarketCap API collector has been removed from the active workflow. CMC via GitHub is rejected by the owner (2026-12-14). Its CSV datasets are removed from the active tree; historical Git commits are provenance only and must not be restored or consumed. See [source rejection policy](docs/CMC_GITHUB_REJECTION.json). Independent authorized native CMC routes are unaffected.
