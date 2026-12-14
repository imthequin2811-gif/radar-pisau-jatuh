"""One-time full-history backfill for Binance Spot Daily CLOSED data.

Runs only inside GitHub Actions. Reuses the existing Binance source validators and
merge rules; writes only the canonical raw daily source CSVs.
"""
import csv
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from refresh_binance_spot import (
    DAY_MS, HOSTS, SOURCE_DIR, SYMBOLS, fetch_json, merge_history,
    read_history, utc, validate,
)

PAGE_SIZE = 1000
MAX_PAGES = 100


def paginate_candles(symbol, now_ms, get_page):
    """Read oldest-to-newest pages from epoch zero; keep provider-closed bars only."""
    cursor = 0
    rows = []
    last_seen = None

    for _page in range(MAX_PAGES):
        candles = get_page(cursor)
        if not isinstance(candles, list):
            raise ValueError("Binance kline response is not a list")
        if not candles:
            break
        try:
            validate(candles, now_ms, minimum=1)
        except ValueError as exc:
            previous = None
            for index, row in enumerate(candles):
                start, end = row[0], row[6]
                if (
                    type(start) is not int or type(end) is not int
                    or start < 0 or start > now_ms or start % DAY_MS
                    or end != start + DAY_MS - 1
                    or (previous is not None and start <= previous)
                ):
                    raise ValueError(
                        f"Invalid Binance timestamp at page row {index}: "
                        f"start={start}, start_utc={utc(start) if type(start) is int and start >= 0 else 'INVALID'}, "
                        f"start_mod_day={start % DAY_MS if type(start) is int else 'INVALID'}, "
                        f"end={end}, expected_end={start + DAY_MS - 1 if type(start) is int else 'INVALID'}, "
                        f"now_ms={now_ms}"
                    ) from exc
                previous = start
            raise
        if candles[0][0] < cursor:
            raise ValueError("Binance returned a candle before requested startTime")
        if last_seen is not None and candles[0][0] <= last_seen:
            raise ValueError("Duplicate or overlapping Binance history pages")

        rows.extend(row[:7] for row in candles if row[6] < now_ms)
        last_seen = candles[-1][0]
        if len(candles) < PAGE_SIZE:
            break

        next_cursor = last_seen + DAY_MS
        if next_cursor <= cursor:
            raise ValueError("Binance pagination did not advance")
        cursor = next_cursor
    else:
        raise ValueError("Binance history exceeded the bounded page limit")

    if not rows:
        raise ValueError("No provider-closed daily candles returned")
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError("Duplicate timestamps in full Binance history")
    return rows


def fetch_full_history(symbol, host, now_ms):
    def get_page(cursor):
        query = urlencode({
            "symbol": symbol,
            "interval": "1d",
            "startTime": cursor,
            "limit": PAGE_SIZE,
        })
        return fetch_json(host, "/api/v3/klines?" + query)

    return paginate_candles(symbol, now_ms, get_page)


def fetch_symbol(symbol):
    path = SOURCE_DIR / f"{symbol}_1D_source.csv"
    existing = read_history(path)
    errors = []

    for attempt in range(3):
        for host in HOSTS:
            try:
                clock = fetch_json(host, "/api/v3/time")
                now_ms = clock.get("serverTime")
                if type(now_ms) is not int or now_ms <= 0:
                    raise ValueError("Invalid Binance server clock")

                full_rows = fetch_full_history(symbol, host, now_ms)
                full_starts = {row[0] for row in full_rows}
                missing_existing = [
                    row[0] for row, _status in existing if row[0] not in full_starts
                ]
                if missing_existing:
                    raise ValueError(
                        f"Full archive omitted {len(missing_existing)} existing CLOSED rows"
                    )

                merged = merge_history(existing, full_rows, now_ms)
                if existing and (
                    len(merged) <= len(existing)
                    or merged[0][0] >= existing[0][0]
                ):
                    raise ValueError("Full archive did not extend earlier history")

                gaps = sum(
                    1 for left, right in zip(merged, merged[1:])
                    if right[0] - left[0] > DAY_MS
                )
                print(
                    f"{symbol}: {host}; pages fetched; "
                    f"{len(merged)} CLOSED rows; first {utc(merged[0][0])}; "
                    f"latest {utc(merged[-1][0])}; calendar gaps {gaps}",
                    flush=True,
                )
                return merged
            except HTTPError as exc:
                errors.append(f"{host}: HTTP {exc.code}")
                if exc.code in (418, 429):
                    time.sleep(10 * (attempt + 1))
            except (URLError, OSError, ValueError, TypeError, KeyError) as exc:
                errors.append(f"{host}: {exc}")
        if attempt < 2:
            time.sleep(10 * (attempt + 1))

    raise RuntimeError(
        f"{symbol}: full-history backfill failed; existing cache left unchanged: "
        + " | ".join(errors)
    )


def write_history(path, rows):
    temporary = path.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow((
            "open_time_utc", "open", "high", "low", "close", "volume",
            "close_time_utc", "status",
        ))
        for row in rows:
            start, opening, high, low, close, volume, end = row[:7]
            writer.writerow((
                utc(start), opening, high, low, close, volume,
                utc(end + 1), "CLOSED",
            ))
    temporary.replace(path)


def main():
    # Fetch and validate every symbol before replacing any existing source file.
    snapshots = {symbol: fetch_symbol(symbol) for symbol in SYMBOLS}
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    for symbol, rows in snapshots.items():
        write_history(SOURCE_DIR / f"{symbol}_1D_source.csv", rows)


if __name__ == "__main__":
    main()
