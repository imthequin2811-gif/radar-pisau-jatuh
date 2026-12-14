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



OHLCV_API_URL = "https://pro-api.coinmarketcap.com/v5/cryptocurrency/ohlcv/historical"
OHLCV_START_DATE = date(2024, 3, 4)
OHLCV_INITIAL_COUNT = 1200
OHLCV_INCREMENTAL_COUNT = 30
OHLCV_FINALITY_BASIS = "CMC_V5_HISTORICAL_COMPLETED_PERIOD_ONLY"
OHLCV_COLUMNS = (
    "provider", "source_endpoint", "asset_id", "symbol", "instrument_name",
    "instrument_class", "quote_currency", "convert_id", "interval",
    "open_time_utc", "high_time_utc", "low_time_utc", "close_time_utc",
    "open", "high", "low", "close", "volume", "volume_unit",
    "volume_status", "market_cap", "status", "finality_basis", "fetched_at_utc",
)
CRYPTO_OHLCV_ASSETS = (
    {"file": "BTC_1D_ohlcv.csv", "id": 1, "symbol": "BTC", "name": "Bitcoin"},
    {"file": "ETH_1D_ohlcv.csv", "id": 1027, "symbol": "ETH", "name": "Ethereum"},
    {"file": "SOL_1D_ohlcv.csv", "id": 5426, "symbol": "SOL", "name": "Solana"},
    {"file": "BNB_1D_ohlcv.csv", "id": 1839, "symbol": "BNB", "name": "BNB"},
)


def parse_ohlcv_payload(payload, asset, now):
    status = payload.get("status", {})
    if str(status.get("error_code", "")) != "0":
        raise ValueError(
            "CMC OHLCV API error "
            + str(status.get("error_code"))
            + ": "
            + str(status.get("error_message", "unspecified"))
        )
    data = payload.get("data")
    if not isinstance(data, list):
        raise ValueError("CMC V5 OHLCV returned an unexpected data array")

    parsed = {}
    previous_open = None
    fetched_at = utc_text(now)
    for candle in data:
        if not isinstance(candle, (list, tuple)) or len(candle) != 10:
            raise ValueError("CMC V5 OHLCV candle must contain exactly 10 values")
        open_raw, high_raw, low_raw, close_raw, volume_raw, market_cap_raw, open_raw_ts, high_raw_ts, low_raw_ts, close_raw_ts = candle
        open_stamp = parse_utc(open_raw_ts)
        close_stamp = parse_utc(close_raw_ts)
        day = open_stamp.date()
        day_text = day.isoformat()

        if (
            open_stamp.hour != 0 or open_stamp.minute != 0
            or open_stamp.second != 0 or open_stamp.microsecond != 0
            or close_stamp != close_time_for(day)
        ):
            raise ValueError(f"{asset['symbol']}: invalid CMC UTC daily candle boundary")
        if close_stamp >= now:
            # The endpoint normally excludes open periods; never promote one if returned.
            continue
        if previous_open is not None and open_stamp <= previous_open:
            raise ValueError(f"{asset['symbol']}: duplicate or unordered CMC OHLCV candle")
        previous_open = open_stamp

        opening = decimal_or_none(open_raw, "open")
        high = decimal_or_none(high_raw, "high")
        low = decimal_or_none(low_raw, "low")
        close = decimal_or_none(close_raw, "close")
        volume = decimal_or_none(volume_raw, "volume")
        market_cap = decimal_or_none(market_cap_raw, "market cap")
        if (
            any(value is None or value <= 0 for value in (opening, high, low, close))
            or not (low <= min(opening, close) <= max(opening, close) <= high)
        ):
            raise ValueError(f"{asset['symbol']}: invalid CMC OHLC bounds")
        if volume is not None and volume < 0:
            raise ValueError(f"{asset['symbol']}: negative CMC volume")
        if market_cap is not None and market_cap < 0:
            raise ValueError(f"{asset['symbol']}: negative CMC market cap")

        def optional_time(raw_time, field):
            if raw_time in (None, ""):
                return ""
            stamp = parse_utc(raw_time)
            if stamp < open_stamp or stamp > close_stamp:
                raise ValueError(f"{asset['symbol']}: {field} outside candle interval")
            return utc_text(stamp)

        high_time = optional_time(high_raw_ts, "high time")
        low_time = optional_time(low_raw_ts, "low time")
        if day_text in parsed:
            raise ValueError(f"{asset['symbol']}: duplicate CMC UTC daily candle")

        parsed[day_text] = {
            "provider": "COINMARKETCAP",
            "source_endpoint": "/v5/cryptocurrency/ohlcv/historical",
            "asset_id": asset["id"],
            "symbol": asset["symbol"],
            "instrument_name": asset["name"],
            "instrument_class": "CMC_CRYPTOCURRENCY_AGGREGATE",
            "quote_currency": "USDT",
            "convert_id": USD_TETHER_ID,
            "interval": "1d",
            "open_time_utc": utc_text(open_stamp),
            "high_time_utc": high_time,
            "low_time_utc": low_time,
            "close_time_utc": utc_text(close_stamp),
            "open": str(opening),
            "high": str(high),
            "low": str(low),
            "close": str(close),
            "volume": "" if volume is None else str(volume),
            "volume_unit": "USDT",
            "volume_status": "UNAVAILABLE_PROVIDER_NULL" if volume is None else "AVAILABLE",
            "market_cap": "" if market_cap is None else str(market_cap),
            "status": "CLOSED",
            "finality_basis": OHLCV_FINALITY_BASIS,
            "fetched_at_utc": fetched_at,
        }
    if not parsed:
        raise ValueError(f"{asset['symbol']}: CMC returned no completed Daily OHLCV candles")
    return parsed


def read_ohlcv_history(path, asset):
    if not path.exists():
        return {}
    rows = {}
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != OHLCV_COLUMNS:
            raise ValueError(f"Unexpected CMC OHLCV schema: {path}")
        for row in reader:
            if (
                row["provider"] != "COINMARKETCAP"
                or int(row["asset_id"]) != asset["id"]
                or row["symbol"] != asset["symbol"]
                or row["instrument_name"] != asset["name"]
                or row["instrument_class"] != "CMC_CRYPTOCURRENCY_AGGREGATE"
                or row["source_endpoint"] != "/v5/cryptocurrency/ohlcv/historical"
                or row["quote_currency"] != "USDT"
                or int(row["convert_id"]) != USD_TETHER_ID
                or row["interval"] != "1d"
                or row["status"] != "CLOSED"
                or row["finality_basis"] != OHLCV_FINALITY_BASIS
                or row["volume_unit"] != "USDT"
            ):
                raise ValueError(f"CMC OHLCV source identity/status mismatch: {path}")
            open_stamp = parse_utc(row["open_time_utc"])
            close_stamp = parse_utc(row["close_time_utc"])
            day = open_stamp.date()
            if (
                open_stamp.hour != 0 or open_stamp.minute != 0
                or open_stamp.second != 0 or open_stamp.microsecond != 0
                or close_stamp != close_time_for(day)
            ):
                raise ValueError("Invalid cached CMC UTC daily candle boundary")
            values = [decimal_or_none(row[key], key) for key in ("open", "high", "low", "close")]
            opening, high, low, close = values
            if (
                any(value is None or value <= 0 for value in values)
                or not (low <= min(opening, close) <= max(opening, close) <= high)
            ):
                raise ValueError("Invalid cached CMC OHLC bounds")
            if row["volume_status"] == "AVAILABLE":
                volume = decimal_or_none(row["volume"], "volume")
                if volume is None or volume < 0:
                    raise ValueError("Invalid cached CMC volume")
            elif row["volume_status"] == "UNAVAILABLE_PROVIDER_NULL":
                if row["volume"] != "":
                    raise ValueError("CMC null volume must remain empty")
            else:
                raise ValueError("Unknown CMC volume status")
            if row["market_cap"]:
                market_cap = decimal_or_none(row["market_cap"], "market cap")
                if market_cap is None or market_cap < 0:
                    raise ValueError("Invalid cached CMC market cap")
            if day.isoformat() in rows:
                raise ValueError(f"Duplicate cached CMC OHLCV candle: {day}")
            rows[day.isoformat()] = dict(row)
    return rows


def request_ohlcv(asset, api_key, history, now):
    if history:
        start_day = date.fromisoformat(max(history)) - timedelta(days=2)
        count = OHLCV_INCREMENTAL_COUNT
    else:
        start_day = OHLCV_START_DATE
        count = OHLCV_INITIAL_COUNT

    params = {
        "id": str(asset["id"]),
        "interval": "1d",
        "time_start": f"{start_day.isoformat()}T00:00:00.000Z",
        "count": str(count),
        "convert_id": str(USD_TETHER_ID),
    }
    request = Request(
        OHLCV_API_URL + "?" + urlencode(params),
        headers={
            "Accept": "application/json",
            "X-CMC_PRO_API_KEY": api_key,
            "User-Agent": "Radar-CMC-V5-Daily-OHLCV/1.0",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            payload = json.load(response)
    except HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        try:
            error_payload = json.loads(body)
            api_status = error_payload.get("status", {})
            api_code = api_status.get("error_code", "")
            api_message = api_status.get("error_message", "")
        except (ValueError, TypeError):
            api_code = ""
            api_message = body[:500]
        raise ValueError(
            f"CMC V5 OHLCV HTTP {error.code}; API error {api_code}: {api_message}"
        ) from error
    parsed = parse_ohlcv_payload(payload, asset, now)
    if history and max(history) not in parsed:
        raise ValueError(f"{asset['symbol']}: CMC OHLCV incremental overlap missing")
    return parsed


def merge_ohlcv_history(history, fetched):
    merged = dict(history)
    for day, candle in fetched.items():
        previous = history.get(day)
        if previous:
            for field in ("open", "high", "low", "close", "volume"):
                old_value = previous[field]
                new_value = candle[field]
                if old_value == "" and new_value == "":
                    continue
                if old_value == "" or new_value == "" or Decimal(old_value) != Decimal(new_value):
                    raise ValueError(f"Previously CLOSED CMC OHLCV changed: {day} {field}")
            continue
        merged[day] = candle
    if len(merged) < 600:
        raise ValueError("CMC OHLCV history has fewer than 600 CLOSED daily candles")
    return {day: merged[day] for day in sorted(merged)}


def write_ohlcv_history(path, rows):
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OHLCV_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for day in sorted(rows):
            writer.writerow(rows[day])
    temporary.replace(path)


def main():
    api_key = os.environ.get("CMC_PRO_API_KEY", "").strip()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    reference_snapshots = {}
    ohlcv_snapshots = {}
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
            reference_snapshots[asset["symbol"]] = history
            continue

        try:
            fetched = request_quotes(asset, api_key, history, now)
            merged = merge_history(history, fetched)
            merged = {day: row for day, row in merged.items() if day >= cutoff}
            reference_snapshots[asset["symbol"]] = merged
            print(
                f"{asset['symbol']}: {len(fetched)} CMC Daily Close references fetched; "
                f"{len(merged)} retained; latest CLOSED reference {max(merged)}",
                flush=True,
            )
        except (HTTPError, URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as error:
            if not history:
                raise RuntimeError(
                    f"{asset['symbol']}: no valid CMC Daily Close reference or cache: {error}"
                ) from error
            print(
                f"{asset['symbol']}: CMC reference unavailable/delayed ({error}); "
                f"using {len(history)} cached CLOSED reference rows; latest {max(history)}",
                flush=True,
            )
            reference_snapshots[asset["symbol"]] = history

    for asset in CRYPTO_OHLCV_ASSETS:
        path = OUTPUT_DIR / asset["file"]
        history = read_ohlcv_history(path, asset)
        if not api_key:
            if len(history) < 600:
                raise RuntimeError(
                    f"{asset['symbol']}: CMC key missing and no valid CLOSED OHLCV cache exists"
                )
            print(
                f"{asset['symbol']}: CMC key unavailable; retaining "
                f"{len(history)} cached CLOSED OHLCV candles; latest {max(history)}",
                flush=True,
            )
            ohlcv_snapshots[asset["symbol"]] = history
            continue

        try:
            fetched = request_ohlcv(asset, api_key, history, now)
            merged = merge_ohlcv_history(history, fetched)
            ohlcv_snapshots[asset["symbol"]] = merged
            print(
                f"{asset['symbol']}: {len(fetched)} CMC V5 Daily OHLCV candles fetched; "
                f"{len(merged)} retained; latest CLOSED {max(merged)}",
                flush=True,
            )
        except (HTTPError, URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as error:
            if len(history) < 600:
                raise RuntimeError(
                    f"{asset['symbol']}: no valid CMC V5 OHLCV or CLOSED cache: {error}"
                ) from error
            print(
                f"{asset['symbol']}: CMC V5 OHLCV unavailable/delayed ({error}); "
                f"using {len(history)} cached CLOSED candles; latest {max(history)}",
                flush=True,
            )
            ohlcv_snapshots[asset["symbol"]] = history

    # Replace files only after all reference and OHLCV assets have a validated snapshot or cache.
    for asset in ASSETS:
        path = OUTPUT_DIR / asset["file"]
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
            writer.writeheader()
            for day in sorted(reference_snapshots[asset["symbol"]]):
                writer.writerow(output_row(asset, reference_snapshots[asset["symbol"]][day], fetched_at))
        temporary.replace(path)

    for asset in CRYPTO_OHLCV_ASSETS:
        write_ohlcv_history(OUTPUT_DIR / asset["file"], ohlcv_snapshots[asset["symbol"]])


if __name__ == "__main__":
    main()

if __name__ == "__main__":
    main()
