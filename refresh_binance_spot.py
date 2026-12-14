"""Refresh Binance Spot Daily CLOSED candles, retaining validated history.

The collector never requires a current-day RUNNING candle or a fresh API response.
If Binance is delayed/unavailable, the last valid CLOSED cache remains usable.
"""
import csv
import json
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from build_radar import SOURCE_DIR, SYMBOLS

HOSTS = ("data-api.binance.vision", "api.binance.com")
DAY_MS = 86_400_000
COLUMNS = ("open_time_utc", "open", "high", "low", "close", "volume", "close_time_utc", "status")


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ms(value):
    d = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if d.tzinfo is None or d.utcoffset().total_seconds() != 0:
        raise ValueError("Expected UTC timestamp")
    return int(d.timestamp() * 1000)


def validate(candles, now_ms, minimum=1):
    """Validate ordered daily OHLCV rows; historical date gaps are allowed."""
    if not isinstance(candles, list) or len(candles) < minimum:
        raise ValueError(f"Fewer than {minimum} daily candles")
    previous_open = None
    for candle in candles:
        if not isinstance(candle, (list, tuple)) or len(candle) < 7:
            raise ValueError("Malformed Binance daily candle")
        start, opening, high, low, close, volume, end = candle[:7]
        if (type(start) is not int or type(end) is not int or start < 0
            or start > now_ms or start % DAY_MS or end != start + DAY_MS - 1
            or (previous_open is not None and start <= previous_open)):
            raise ValueError("Invalid, duplicate, or unordered daily candle timestamps")
        opening, high, low, close, volume = map(Decimal, (opening, high, low, close, volume))
        if (not all(value.is_finite() for value in (opening, high, low, close, volume))
            or not 0 < low <= min(opening, close) <= max(opening, close) <= high or volume < 0):
            raise ValueError("Invalid daily OHLCV")
        previous_open = start


def read_history(path):
    """Load only CLOSED rows. Old RUNNING rows are discarded, never promoted."""
    if not path.exists():
        return []
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Unexpected schema: {path}")
        for row in reader:
            status = row["status"]
            if status not in ("CLOSED", "RUNNING"):
                raise ValueError("Invalid existing status")
            if status == "RUNNING":
                continue
            start = ms(row["open_time_utc"])
            end = ms(row["close_time_utc"]) - 1
            rows.append(([start, *[row[k] for k in COLUMNS[1:6]], end], "CLOSED"))
    if rows:
        validate([r for r, _ in rows], time.time_ns() // 1_000_000, minimum=1)
    return rows


def fetch_json(host, route):
    with urlopen(f"https://{host}{route}", timeout=20) as response:
        return json.load(response)


def merge_history(history, candles, now_ms):
    """Merge provider-confirmed CLOSED rows without inventing missing dates."""
    result = {row[0]: row for row, status in history if status == "CLOSED"}
    locked = dict(result)
    for row in candles:
        start = row[0]
        if start in locked:
            if tuple(map(Decimal, locked[start][1:6])) != tuple(map(Decimal, row[1:6])):
                raise ValueError(f"Previously CLOSED OHLCV changed: {utc(start)}")
            continue
        result[start] = row[:7]
    merged = [result[key] for key in sorted(result)]
    validate(merged, now_ms, minimum=600)
    return [(row, "CLOSED") for row in merged]


def fetch_candles(symbol, history):
    closed_history = [row for row, status in history if status == "CLOSED"]
    query = {"symbol": symbol, "interval": "1d", "limit": 1000}
    has_full_history = len(closed_history) >= 600
    if has_full_history:
        query["startTime"] = closed_history[-1][0]
    errors = []
    rate_limited = False
    for attempt in range(3):
        for host in HOSTS:
            try:
                # Use Binance server time only to identify finality, not freshness.
                now_ms = fetch_json(host, "/api/v3/time")["serverTime"]
                if type(now_ms) is not int or now_ms <= 0:
                    raise ValueError("Invalid Binance server clock")
                candles = fetch_json(host, "/api/v3/klines?" + urlencode(query))
                validate(candles, now_ms, minimum=1 if has_full_history else 600)
                closed = [row[:7] for row in candles if row[6] < now_ms]
                if not closed:
                    raise ValueError("No Daily CLOSED candle returned")
                if has_full_history and not any(row[0] == closed_history[-1][0] for row in closed):
                    raise ValueError("Incremental overlap missing")
                merged = merge_history(history, closed, now_ms)
                print(
                    f"{symbol}: {host}, {len(closed)} CLOSED fetched, "
                    f"{len(merged)} retained; latest CLOSED {utc(merged[-1][0][0])}",
                    flush=True,
                )
                return merged
            except HTTPError as exc:
                errors.append(f"{host}: {exc}")
                if exc.code in (418, 429):
                    rate_limited = True
                    print(f"{symbol}: Binance rate limit {exc.code}; use CLOSED cache if available", flush=True)
                    break
            except (URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
                errors.append(f"{host}: {exc}")
            print(f"{symbol}: {errors[-1]}", flush=True)
        if rate_limited:
            break
        if attempt < 2:
            time.sleep(15 * (attempt + 1))

    if len(closed_history) >= 600:
        print(
            f"{symbol}: Binance unavailable/delayed; using {len(closed_history)} cached CLOSED candles. "
            f"Latest CLOSED {utc(closed_history[-1][0])}",
            flush=True,
        )
        return [(row, "CLOSED") for row in closed_history]
    raise RuntimeError(f"No Binance feed and no valid CLOSED cache for {symbol}: {' | '.join(errors)}")


def main():
    # Fetch and validate all symbols before replacing any source file.
    paths = {symbol: SOURCE_DIR / f"{symbol}_1D_source.csv" for symbol in SYMBOLS}
    snapshots = {
        symbol: fetch_candles(symbol, read_history(paths[symbol]))
        for symbol in SYMBOLS
    }
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    for symbol, candles in snapshots.items():
        path = paths[symbol]
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for row, _status in candles:
                start, opening, high, low, close, volume, end = row[:7]
                writer.writerow([
                    utc(start), opening, high, low, close, volume,
                    utc(end + 1), "CLOSED",
                ])
        temporary.replace(path)


if __name__ == "__main__":
    main()
