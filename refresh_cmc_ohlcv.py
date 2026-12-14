"""Refresh CoinMarketCap Pro Daily CLOSED OHLCV for approved CMC reference assets.

Uses the documented /v5/cryptocurrency/ohlcv/historical endpoint.
The CMC Pro key is read only from CMC_PRO_API_KEY (GitHub Actions Secret).
All values are converted to USDT (CMC currency ID 825).
"""
import csv
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "data" / "cmc"
API_URL = "https://pro-api.coinmarketcap.com/v5/cryptocurrency/ohlcv/historical"
UTC = timezone.utc
DAY = timedelta(days=1)
DAY_MS = 86_400_000
USD_TETHER_ID = 825
INITIAL_COUNT = 1000
INCREMENTAL_COUNT = 30
COLUMNS = (
    "provider", "asset_id", "symbol", "instrument_name", "instrument_class",
    "quote_currency", "convert_id", "interval", "open_time_utc",
    "open", "high", "low", "close", "volume", "market_cap",
    "close_time_utc", "status", "fetched_at_utc",
)
ASSETS = (
    {
        "file": "BTC_1_1D_source.csv",
        "id": 1,
        "symbol": "BTC",
        "name": "Bitcoin",
        "class": "CRYPTO_REFERENCE",
    },
    {
        "file": "TQQQ_40560_1D_source.csv",
        "id": 40560,
        "symbol": "TQQQ",
        "name": "ProShares UltraPro QQQ (Derivatives)",
        "class": "SYNTHETIC_DERIVATIVE_REFERENCE",
    },
    {
        "file": "XAU_39344_1D_source.csv",
        "id": 39344,
        "symbol": "XAU",
        "name": "Gold (Derivatives)",
        "class": "SYNTHETIC_DERIVATIVE_REFERENCE",
    },
    {
        "file": "BZ_39804_1D_source.csv",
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
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"


def decimal_or_none(value, field):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"Invalid CMC {field}") from error
    if not number.is_finite():
        raise ValueError(f"Non-finite CMC {field}")
    return number


def validate_candle(raw, now):
    if not isinstance(raw, (list, tuple)) or len(raw) < 10:
        raise ValueError("Malformed CMC v5 OHLCV row")

    opening, high, low, close = [
        decimal_or_none(raw[i], name) for i, name in enumerate(("open", "high", "low", "close"))
    ]
    volume = decimal_or_none(raw[4], "volume")
    market_cap = decimal_or_none(raw[5], "market cap")
    opened = parse_utc(raw[6])
    closed = parse_utc(raw[9])

    if opened.hour or opened.minute or opened.second or opened.microsecond:
        raise ValueError("CMC 1D candle does not open at 00:00 UTC")
    expected_close = opened + DAY - timedelta(milliseconds=1)
    if closed != expected_close:
        raise ValueError("CMC 1D candle close boundary is invalid")
    if closed >= now:
        raise ValueError("CMC candle is not yet CLOSED")
    if not all(x is not None and x > 0 for x in (opening, high, low, close)):
        raise ValueError("CMC OHLC must be finite and positive")
    if not low <= min(opening, close) <= max(opening, close) <= high:
        raise ValueError("Invalid CMC OHLC ordering")
    if volume is not None and volume < 0:
        raise ValueError("Negative CMC volume")
    if market_cap is not None and market_cap < 0:
        raise ValueError("Negative CMC market cap")

    return {
        "date": opened.date().isoformat(),
        "open_time_utc": utc_text(opened),
        "close_time_utc": utc_text(closed),
        "open": str(opening),
        "high": str(high),
        "low": str(low),
        "close": str(close),
        "volume": "" if volume is None else str(volume),
        "market_cap": "" if market_cap is None else str(market_cap),
    }


def read_history(path, asset):
    if not path.exists():
        return {}
    rows = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Unexpected CMC CSV schema: {path}")
        for row in reader:
            if row["provider"] != "COINMARKETCAP" or int(row["asset_id"]) != asset["id"]:
                raise ValueError(f"CMC source identity mismatch: {path}")
            if (row["symbol"] != asset["symbol"] or row["instrument_name"] != asset["name"]
                or row["instrument_class"] != asset["class"] or row["status"] != "CLOSED"
                or row["quote_currency"] != "USDT" or int(row["convert_id"]) != USD_TETHER_ID
                or row["interval"] != "1d"):
                raise ValueError(f"CMC source metadata/finality mismatch: {path}")
            stamp = parse_utc(row["open_time_utc"])
            if stamp.hour or stamp.minute or stamp.second or stamp.microsecond:
                raise ValueError("Invalid cached CMC daily open boundary")
            close_stamp = parse_utc(row["close_time_utc"])
            if close_stamp != stamp + DAY - timedelta(milliseconds=1):
                raise ValueError("Invalid cached CMC daily close boundary")
            day = stamp.date().isoformat()
            if day in rows:
                raise ValueError(f"Duplicate cached CMC candle: {day}")
            for field in ("open", "high", "low", "close"):
                value = decimal_or_none(row[field], field)
                if value is None or value <= 0:
                    raise ValueError(f"Invalid cached CMC {field}")
            low = Decimal(row["low"])
            opening = Decimal(row["open"])
            high = Decimal(row["high"])
            close = Decimal(row["close"])
            if not low <= min(opening, close) <= max(opening, close) <= high:
                raise ValueError("Invalid cached CMC OHLC ordering")
            if row["volume"]:
                volume = decimal_or_none(row["volume"], "volume")
                if volume is None or volume < 0:
                    raise ValueError("Invalid cached CMC volume")
            rows[day] = dict(row)
    return rows


def request_candles(asset, api_key, history):
    if history:
        start_day = max(history)
        params = {
            "id": str(asset["id"]),
            "interval": "1d",
            "time_start": start_day,
            "count": INCREMENTAL_COUNT,
            "convert_id": str(USD_TETHER_ID),
        }
    else:
        params = {
            "id": str(asset["id"]),
            "interval": "1d",
            "count": INITIAL_COUNT,
            "convert_id": str(USD_TETHER_ID),
        }

    request = Request(
        API_URL + "?" + urlencode(params),
        headers={
            "Accept": "application/json",
            "X-CMC_PRO_API_KEY": api_key,
            "User-Agent": "Radar-CMC-Daily-Collector/1.0",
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
    if not isinstance(data, list):
        raise ValueError("CMC API returned no OHLCV array")

    now = datetime.now(UTC)
    parsed = {}
    previous_day = None
    for raw in data:
        candle = validate_candle(raw, now)
        day = candle["date"]
        if previous_day is not None and day <= previous_day:
            raise ValueError("CMC candles are duplicate or out of order")
        previous_day = day
        parsed[day] = candle

    if history and parsed and max(history) not in parsed:
        raise ValueError("CMC incremental overlap missing")
    if not parsed:
        raise ValueError("CMC returned no completed Daily CLOSED candles")
    return parsed


def merge_history(history, fetched):
    merged = dict(history)
    for day, candle in fetched.items():
        previous = history.get(day)
        if previous:
            for field in ("open", "high", "low", "close", "volume"):
                old_value, new_value = previous.get(field, ""), candle.get(field, "")
                if old_value and new_value and Decimal(old_value) != Decimal(new_value):
                    raise ValueError(f"Previously CLOSED CMC {field} changed: {day}")
            continue
        merged[day] = candle
    return merged


def output_row(asset, candle, fetched_at):
    return {
        "provider": "COINMARKETCAP",
        "asset_id": asset["id"],
        "symbol": asset["symbol"],
        "instrument_name": asset["name"],
        "instrument_class": asset["class"],
        "quote_currency": "USDT",
        "convert_id": USD_TETHER_ID,
        "interval": "1d",
        "open_time_utc": candle["open_time_utc"],
        "open": candle["open"],
        "high": candle["high"],
        "low": candle["low"],
        "close": candle["close"],
        "volume": candle["volume"],
        "market_cap": candle["market_cap"],
        "close_time_utc": candle["close_time_utc"],
        "status": "CLOSED",
        "fetched_at_utc": candle.get("fetched_at_utc") or fetched_at,
    }


def main():
    api_key = os.environ.get("CMC_PRO_API_KEY", "").strip()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    snapshots = {}
    fetched_at = utc_text(datetime.now(UTC))

    for asset in ASSETS:
        path = OUTPUT_DIR / asset["file"]
        history = read_history(path, asset)
        if not api_key:
            if not history:
                raise RuntimeError("CMC_PRO_API_KEY GitHub Secret is missing and no CLOSED cache exists")
            print(f"{asset['symbol']}: CMC key unavailable; retaining {len(history)} cached CLOSED rows")
            snapshots[asset["symbol"]] = history
            continue

        try:
            fetched = request_candles(asset, api_key, history)
            merged = merge_history(history, fetched)
            snapshots[asset["symbol"]] = merged
            print(
                f"{asset['symbol']} id={asset['id']}: "
                f"{len(fetched)} CMC CLOSED fetched; {len(merged)} retained; "
                f"latest CLOSED {max(merged)}",
                flush=True,
            )
        except (HTTPError, URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as error:
            if not history:
                raise RuntimeError(f"{asset['symbol']}: no valid CMC feed or CLOSED cache: {error}") from error
            print(
                f"{asset['symbol']}: CMC unavailable/delayed ({error}); "
                f"using {len(history)} cached CLOSED rows; latest {max(history)}",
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
