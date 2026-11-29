"""Refresh Binance Spot daily candles, retaining validated history."""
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


def validate(candles, now_ms, minimum=2, fresh=True):
    if not isinstance(candles, list) or len(candles) < minimum:
        raise ValueError(f"Fewer than {minimum} daily candles")
    previous_open = None
    for candle in candles:
        start, opening, high, low, close, volume, end = candle[:7]
        if (type(start) is not int or type(end) is not int or start < 0
            or start > now_ms or start % DAY_MS or end != start + DAY_MS - 1
            or (previous_open is not None and start != previous_open + DAY_MS)):
            raise ValueError("Invalid or noncontiguous daily candle timestamps")
        opening, high, low, close, volume = map(Decimal, (opening, high, low, close, volume))
        if (not all(value.is_finite() for value in (opening, high, low, close, volume))
            or not 0 < low <= min(opening, close) <= max(opening, close) <= high or volume < 0):
            raise ValueError("Invalid daily OHLCV")
        previous_open = start
    today = now_ms // DAY_MS * DAY_MS
    if fresh and (candles[-1][0] != today or candles[-2][0] != today - DAY_MS):
        raise ValueError("Missing latest completed UTC day or observed current UTC open")


def read_history(path):
    if not path.exists():
        return []
    rows = []
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"Unexpected schema: {path}")
        for row in reader:
            start, end = ms(row["open_time_utc"]), ms(row["close_time_utc"]) - 1
            status = row["status"]
            if status not in ("CLOSED", "RUNNING"):
                raise ValueError("Invalid existing status")
            rows.append(([start, *[row[k] for k in COLUMNS[1:6]], end], status))
    validate([r for r, _ in rows], time.time_ns() // 1_000_000, minimum=600, fresh=False)
    if any(status != "CLOSED" for _, status in rows[:-1]):
        raise ValueError("Historical RUNNING candle is not last")
    return rows


def fetch_json(host, route):
    with urlopen(f"https://{host}{route}", timeout=20) as response:
        return json.load(response)


def fetch_candles(symbol, history):
    closed = [row for row, status in history if status == "CLOSED"]
    query = {"symbol": symbol, "interval": "1d", "limit": 1000}
    if closed:
        query["startTime"] = closed[-1][0]
    errors = []
    for attempt in range(3):
        for host in HOSTS:
            try:
                # Sample server time BEFORE OHLC download: never relabel pre-close data as CLOSED.
                now_ms = fetch_json(host, "/api/v3/time")["serverTime"]
                if type(now_ms) is not int or abs(now_ms - time.time_ns() // 1_000_000) > 120_000:
                    raise ValueError("Invalid Binance server clock")
                candles = fetch_json(host, "/api/v3/klines?" + urlencode(query))
                validate(candles, now_ms, minimum=2 if history else 600)
                if closed and candles[0][0] != closed[-1][0]:
                    raise ValueError("Incremental overlap missing")
                merged = merge_history(history, candles, now_ms)
                print(f"{symbol}: {host}, {len(candles)} fetched, {len(merged)} retained; CLOSED {utc(merged[-2][0])}; observed OPEN {utc(merged[-1][0])}", flush=True)
                return merged, now_ms
            except HTTPError as exc:
                if exc.code in (418, 429):
                    raise RuntimeError(f"Binance rate limit {exc.code}; stop retrying this run") from exc
                errors.append(f"{host}: {exc}")
            except (URLError, OSError, ValueError, TypeError, KeyError, InvalidOperation) as exc:
                errors.append(f"{host}: {exc}")
            print(f"{symbol}: {errors[-1]}", flush=True)
        if attempt < 2:
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"No usable Binance Spot feed for {symbol}: {' | '.join(errors)}")


def merge_history(history, candles, now_ms):
    result = {r[0]: r for r, _ in history}
    locked = {r[0]: r for r, status in history if status == "CLOSED"}
    for row in candles:
        start = row[0]
        if start in locked:
            if tuple(map(Decimal, locked[start][1:6])) != tuple(map(Decimal, row[1:6])):
                raise ValueError(f"Previously CLOSED OHLCV changed: {utc(start)}")
            continue
        result[start] = row[:7]
    merged = [result[k] for k in sorted(result)]
    validate(merged, now_ms, minimum=600)
    return merged


def main():
    # No source replaced unless all symbols are fetched and validated.
    paths = {s: SOURCE_DIR / f"{s}_1D_source.csv" for s in SYMBOLS}
    snapshots = {s: fetch_candles(s, read_history(paths[s])) for s in SYMBOLS}
    if len({t // DAY_MS for _, t in snapshots.values()}) != 1:
        raise RuntimeError("UTC rollover during multi-symbol snapshot; retry next run")
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    for symbol, (candles, now_ms) in snapshots.items():
        path = paths[symbol]
        temporary = path.with_suffix(".csv.tmp")
        with temporary.open("w", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)
            writer.writerow(COLUMNS)
            for start, opening, high, low, close, volume, end, *_ in candles:
                writer.writerow([utc(start), opening, high, low, close, volume, utc(end + 1), "CLOSED" if end < now_ms else "RUNNING"])
        temporary.replace(path)


if __name__ == "__main__":
    main()
