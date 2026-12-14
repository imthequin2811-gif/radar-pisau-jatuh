"""Refresh CMC Basic Daily Close reference quotes for approved CMC instruments.

Uses GET /v3/cryptocurrency/quotes/historical, which is available on CMC Basic
for up to one year of daily history. The request is anchored at 23:59 UTC with
interval=24h to retrieve the last quote of each UTC day.

This is a price-reference series, NOT OHLCV. volume_24h is retained as a
rolling 24-hour metric and must not be treated as daily candle volume.
The CMC Pro key is read only from CMC_PRO_API_KEY (GitHub Actions Secret).
"""
import csv
import json
import os
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "data" / "cmc"
API_URL = "https://pro-api.coinmarketcap.com/v3/cryptocurrency/quotes/historical"
UTC = timezone.utc
DAY = timedelta(days=1)
USD_TETHER_ID = 825
INITIAL_COUNT = 365
INCREMENTAL_COUNT = 30
MAX_CLOSE_LAG_SECONDS = 900
CLOSE_ANCHOR = "23:59:00.000Z"
COLUMNS = (
    "provider", "asset_id", "symbol", "instrument_name", "instrument_class",
    "quote_currency", "convert_id", "interval", "quote_date_utc",
    "period_timestamp_utc", "quote_timestamp_utc", "close_time_utc",
    "close_price", "volume_24h", "market_cap", "close_lag_seconds",
    "status", "fetched_at_utc",
)
ASSETS = (
    {
        "file": "BTC_1_1D_close_reference.csv",
        "id": 1,
        "symbol": "BTC",
        "name": "Bitcoin",
        "class": "CRYPTO_REFERENCE",
    },
    {
        "file": "TQQQ_40560_1D_close_reference.csv",
        "id": 40560,
        "symbol": "TQQQ",
        "name": "ProShares UltraPro QQQ (Derivatives)",
        "class": "SYNTHETIC_DERIVATIVE_REFERENCE",
    },
    {
        "file": "XAU_39344_1D_close_reference.csv",
        "id": 39344,
        "symbol": "XAU",
        "name": "Gold (Derivatives)",
        "class": "SYNTHETIC_DERIVATIVE_REFERENCE",
    },
    {
        "file": "BZ_39804_1D_close_reference.csv",
        "id": 39804,
        "symbol": "BZ",
        "name": "Brent Oil (Derivatives)",
        "class": "SYNTHETIC_DERIVATIVE_REFERENCE",
    },
)


def parse_utc(value):
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.utcoffset() != timedelta(0):
        raise ValueError("CMC timestamp must be explicit UTC")
    return stamp.astimezone(UTC)


def utc_text(value):
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def close_time_for(day):
    return datetime.combine(day, time(23, 59, 59, 999000), tzinfo=UTC)


def decimal_or_none(value, field):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"Invalid CMC {field}") from error
    if not number.is_finite():
        raise ValueError(f"Non-finite CMC {field}")
    return number


def read_history(path, asset):
    if not path.exists():
        return {}
    rows = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Unexpected CMC Daily Close reference schema: {path}")
        for row in reader:
            if row["provider"] != "COINMARKETCAP" or int(row["asset_id"]) != asset["id"]:
                raise ValueError(f"CMC source identity mismatch: {path}")
            if (
                row["symbol"] != asset["symbol"]
                or row["instrument_name"] != asset["name"]
                or row["instrument_class"] != asset["class"]
                or row["status"] != "CLOSED_REFERENCE"
                or row["quote_currency"] != "USDT"
                or int(row["convert_id"]) != USD_TETHER_ID
                or row["interval"] != "24h"
            ):
                raise ValueError(f"CMC source metadata/status mismatch: {path}")

            day = date.fromisoformat(row["quote_date_utc"])
            period_stamp = parse_utc(row["period_timestamp_utc"])
            quote_stamp = parse_utc(row["quote_timestamp_utc"])
            close_stamp = parse_utc(row["close_time_utc"])
            price = decimal_or_none(row["close_price"], "close price")
            lag = decimal_or_none(row["close_lag_seconds"], "close lag")

            if period_stamp.date() != day or quote_stamp.date() != day:
                raise ValueError("CMC Daily Close reference crossed UTC day")
            if close_stamp != close_time_for(day) or quote_stamp > close_stamp:
                raise ValueError("Invalid CMC UTC daily close boundary")
            if price is None or price <= 0:
                raise ValueError("CMC close reference price must be positive")
            if lag is None or lag < 0 or lag > Decimal(MAX_CLOSE_LAG_SECONDS):
                raise ValueError("Invalid CMC close reference lag")
            if row["volume_24h"]:
                volume = decimal_or_none(row["volume_24h"], "rolling 24h volume")
                if volume is None or volume < 0:
                    raise ValueError("Invalid CMC rolling 24h volume")
            if day.isoformat() in rows:
                raise ValueError(f"Duplicate cached CMC daily reference: {day}")
            rows[day.isoformat()] = dict(row)
    return rows


def request_quotes(asset, api_key, history, now):
    if history:
        start_day = date.fromisoformat(max(history))
        count = INCREMENTAL_COUNT
    else:
        latest_closed_day = (now - DAY).date()
        start_day = latest_closed_day - timedelta(days=INITIAL_COUNT - 1)
        count = INITIAL_COUNT

    params = {
        "id": str(asset["id"]),
        "interval": "24h",
        "time_start": f"{start_day.isoformat()}T{CLOSE_ANCHOR}",
        "count": str(count),
        "convert": "USDT",
        "skip_invalid": "false",
    }
    request = Request(
        API_URL + "?" + urlencode(params),
        headers={
            "Accept": "application/json",
            "X-CMC_PRO_API_KEY": api_key,
            "User-Agent": "Radar-CMC-Basic-Daily-Close/1.0",
        },
    )
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)

    status = payload.get("status", {})
    if str(status.get("error_code", "")) != "0":
        raise ValueError(
            "CMC API error "
            + str(status.get("error_code"))
            + ": "
            + str(status.get("error_message", "unspecified"))
        )

    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("CMC Historical Quotes returned an unexpected data map")
    entry = data.get(str(asset["id"]))
    if not isinstance(entry, dict):
        raise ValueError(f"CMC Historical Quotes omitted asset id {asset['id']}")
    if int(entry.get("id", -1)) != asset["id"] or entry.get("symbol") != asset["symbol"]:
        raise ValueError(f"CMC asset identity mismatch for {asset['symbol']}")

    quotes = entry.get("quotes")
    if not isinstance(quotes, list):
        raise ValueError(f"CMC returned no historical quote array for {asset['symbol']}")

    parsed = {}
    previous_day = None
    for raw in quotes:
        period_stamp = parse_utc(raw["timestamp"])
        day = period_stamp.date()
        day_text = day.isoformat()
        close_stamp = close_time_for(day)

        quote_map = raw.get("quote")
        if not isinstance(quote_map, dict):
            raise ValueError(f"{asset['symbol']}: CMC quote payload is not a currency map")
        currency_key = next((key for key in quote_map if str(key).upper() == "USDT"), None)
        if currency_key is None:
            raise ValueError(f"{asset['symbol']}: CMC USDT conversion is missing; returned currencies={list(quote_map.keys())}")
        quote = quote_map[currency_key]
        quote_stamp_value = quote.get("timestamp") or quote.get("last_updated") or raw["timestamp"]
        quote_stamp = parse_utc(quote_stamp_value)
        if quote_stamp.date() != day or quote_stamp > close_stamp:
            raise ValueError(f"{asset['symbol']}: quote is outside its UTC daily close")
        if close_stamp >= now:
            continue

        price = decimal_or_none(quote.get("price"), "price")
        volume_24h = decimal_or_none(
            quote.get("volume_24h", quote.get("volume_24hr", quote.get("volume"))),
            "rolling 24h volume",
        )
        market_cap = decimal_or_none(quote.get("market_cap"), "market cap")
        if price is None or price <= 0:
            raise ValueError(f"{asset['symbol']}: CMC close price must be positive")
        if volume_24h is not None and volume_24h < 0:
            raise ValueError(f"{asset['symbol']}: negative rolling 24h volume")
        if market_cap is not None and market_cap < 0:
            raise ValueError(f"{asset['symbol']}: negative market cap")
        if previous_day is not None and day <= previous_day:
            raise ValueError(f"{asset['symbol']}: CMC quotes are duplicate or out of order")
        previous_day = day

        lag_seconds = Decimal(str((close_stamp - quote_stamp).total_seconds()))
        if lag_seconds < 0 or lag_seconds > Decimal(MAX_CLOSE_LAG_SECONDS):
            raise ValueError(f"{asset['symbol']}: last UTC-day quote is too delayed ({lag_seconds}s)")
        parsed[day_text] = {
            "quote_date_utc": day_text,
            "period_timestamp_utc": utc_text(period_stamp),
            "quote_timestamp_utc": utc_text(quote_stamp),
            "close_time_utc": utc_text(close_stamp),
            "close_price": str(price),
            "volume_24h": "" if volume_24h is None else str(volume_24h),
            "market_cap": "" if market_cap is None else str(market_cap),
            "close_lag_seconds": str(lag_seconds.quantize(Decimal("0.001"))),
        }

    if history and parsed and max(history) not in parsed:
        raise ValueError(f"{asset['symbol']}: CMC incremental overlap missing")
    if not parsed:
        raise ValueError(f"{asset['symbol']}: CMC returned no completed UTC daily close references")
    return parsed


def merge_history(history, fetched):
    merged = dict(history)
    for day, quote in fetched.items():
        previous = history.get(day)
        if previous:
            if Decimal(previous["close_price"]) != Decimal(quote["close_price"]):
                raise ValueError(f"Previously CLOSED CMC reference price changed: {day}")
            continue
        merged[day] = quote
    return merged


def output_row(asset, quote, fetched_at):
    return {
        "provider": "COINMARKETCAP",
        "asset_id": asset["id"],
        "symbol": asset["symbol"],
        "instrument_name": asset["name"],
        "instrument_class": asset["class"],
        "quote_currency": "USDT",
        "convert_id": USD_TETHER_ID,
        "interval": "24h",
        "quote_date_utc": quote["quote_date_utc"],
        "period_timestamp_utc": quote["period_timestamp_utc"],
        "quote_timestamp_utc": quote["quote_timestamp_utc"],
        "close_time_utc": quote["close_time_utc"],
        "close_price": quote["close_price"],
        "volume_24h": quote["volume_24h"],
        "market_cap": quote["market_cap"],
        "close_lag_seconds": quote["close_lag_seconds"],
        "status": "CLOSED_REFERENCE",
        "fetched_at_utc": quote.get("fetched_at_utc") or fetched_at,
    }


def main():
    api_key = os.environ.get("CMC_PRO_API_KEY", "").strip()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    snapshots = {}
    now = datetime.now(UTC)
    fetched_at = utc_text(now)
    cutoff = (now - timedelta(days=INITIAL_COUNT)).date().isoformat()

    for asset in ASSETS:
        path = OUTPUT_DIR / asset["file"]
        history = read_history(path, asset)
        if not api_key:
            if not history:
                raise RuntimeError("CMC_PRO_API_KEY GitHub Secret is missing and no CLOSED reference cache exists")
            print(f"{asset['symbol']}: CMC key unavailable; retaining {len(history)} cached CLOSED reference rows")
            snapshots[asset["symbol"]] = history
            continue

        try:
            fetched = request_quotes(asset, api_key, history, now)
            merged = merge_history(history, fetched)
            merged = {day: row for day, row in merged.items() if day >= cutoff}
            snapshots[asset["symbol"]] = merged
            print(
                f"{asset['symbol']} id={asset['id']}: "
                f"{len(fetched)} CMC Daily Close references fetched; "
                f"{len(merged)} retained; latest CLOSED reference {max(merged)}",
                flush=True,
            )
        except (HTTPError, URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as error:
            if not history:
                raise RuntimeError(
                    f"{asset['symbol']}: no valid CMC Daily Close reference or cache: {error}"
                ) from error
            print(
                f"{asset['symbol']}: CMC unavailable/delayed ({error}); "
                f"using {len(history)} cached CLOSED reference rows; latest {max(history)}",
                flush=True,
            )
            snapshots[asset["symbol"]] = history

    # Replace files only after all four assets have a validated snapshot or valid cache.
    for asset in ASSETS:
        path = OUTPUT_DIR / asset["file"]
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            for day in sorted(snapshots[asset["symbol"]]):
                writer.writerow(output_row(asset, snapshots[asset["symbol"]][day], fetched_at))
        temporary.replace(path)


if __name__ == "__main__":
    main()
