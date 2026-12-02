#!/usr/bin/env python3
"""Audit Jan-1-anchored 36-day OHLC buckets from Binance Spot 1D CSVs.

This is a calendar/OHLC audit only. It deliberately does not calculate CCI,
WMA, WilderStop, entries, exits, or trading signals. A short year-end remainder
(5 or 6 days) is retained as PARTIAL_YEAR and is never eligible as a 36D bar.
All boundaries are UTC and end timestamps are exclusive.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIR = ROOT / "data" / "binance"
OUTPUT_PATH = ROOT / "data" / "radar" / "ANNUAL_36D_CALENDAR_AUDIT.csv"
SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT")
DAYS = 36
UTC = timezone.utc

COLUMNS = (
    "symbol", "calendar_year", "bucket_index", "bucket_type",
    "start_utc", "start_unix_ms", "end_exclusive_utc", "end_exclusive_unix_ms",
    "bucket_end_inclusive_unix_ms", "last_daily_open_utc",
    "last_daily_close_exclusive_utc", "last_daily_close_exclusive_unix_ms",
    "last_daily_close_inclusive_unix_ms", "source_days", "expected_days",
    "is_full_36d", "status", "signal_eligible",
    "open", "high", "low", "close", "volume",
)


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise ValueError(f"Expected explicit UTC timestamp, got {value!r}")
    return parsed.astimezone(UTC)


def iso_utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def unix_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def read_daily(symbol: str) -> list[dict]:
    path = SOURCE_DIR / f"{symbol}_1D_source.csv"
    if not path.exists():
        raise FileNotFoundError(f"Missing source file: {path}")

    rows: list[dict] = []
    seen: set[datetime] = set()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"open_time_utc", "open", "high", "low", "close", "volume", "close_time_utc", "status"}
        if not required.issubset(set(reader.fieldnames or [])):
            raise ValueError(f"{symbol}: unexpected source schema")

        for raw in reader:
            start = parse_utc(raw["open_time_utc"])
            close_exclusive = parse_utc(raw["close_time_utc"])
            if start.hour or start.minute or start.second or start.microsecond:
                raise ValueError(f"{symbol}: daily open is not 00:00 UTC: {start}")
            if close_exclusive != start + timedelta(days=1):
                raise ValueError(
                    f"{symbol}: CSV close_time_utc must be the next UTC boundary; "
                    f"got {close_exclusive} for {start}"
                )
            if start in seen:
                raise ValueError(f"{symbol}: duplicate daily candle {start}")
            seen.add(start)

            status = raw["status"].strip().upper()
            if status not in {"CLOSED", "RUNNING"}:
                raise ValueError(f"{symbol}: invalid status {status!r}")
            opening, high, low, close, volume = (
                float(raw["open"]), float(raw["high"]), float(raw["low"]),
                float(raw["close"]), float(raw["volume"]),
            )
            if not (0 < low <= min(opening, close) <= max(opening, close) <= high):
                raise ValueError(f"{symbol}: invalid OHLC at {start.date()}")
            if volume < 0:
                raise ValueError(f"{symbol}: negative volume at {start.date()}")
            rows.append({
                "start": start, "close_exclusive": close_exclusive,
                "open": opening, "high": high, "low": low,
                "close": close, "volume": volume, "status": status,
            })

    rows.sort(key=lambda row: row["start"])
    if not rows:
        raise ValueError(f"{symbol}: empty daily source")
    if any(b["start"] <= a["start"] for a, b in zip(rows, rows[1:])):
        raise ValueError(f"{symbol}: daily source is not strictly chronological")
    return rows


def bucket_bounds(day: datetime) -> tuple[datetime, datetime, int, int]:
    """Return Jan-1 annual bucket bounds, bucket index, and expected day count."""
    year_start = datetime(day.year, 1, 1, tzinfo=UTC)
    next_year = datetime(day.year + 1, 1, 1, tzinfo=UTC)
    bucket_index = (day - year_start).days // DAYS
    start = year_start + timedelta(days=bucket_index * DAYS)
    end = min(start + timedelta(days=DAYS), next_year)
    return start, end, bucket_index, (end - start).days


def audit_symbol(symbol: str, daily: list[dict]) -> list[dict]:
    groups: dict[tuple[datetime, datetime], list[dict]] = defaultdict(list)
    metadata: dict[tuple[datetime, datetime], tuple[int, int]] = {}
    for row in daily:
        start, end, bucket_index, expected_days = bucket_bounds(row["start"])
        key = (start, end)
        groups[key].append(row)
        metadata[key] = (bucket_index, expected_days)

    output: list[dict] = []
    latest_start = daily[-1]["start"]

    for (start, end), group in sorted(groups.items()):
        group.sort(key=lambda item: item["start"])
        bucket_index, expected_days = metadata[(start, end)]
        expected_dates = [start + timedelta(days=i) for i in range(expected_days)]
        observed_dates = [item["start"] for item in group]
        starts_at_boundary = bool(observed_dates) and observed_dates[0] == start
        contiguous_from_start = observed_dates == expected_dates[:len(observed_dates)]
        complete = observed_dates == expected_dates
        full_36d = expected_days == DAYS
        is_latest_bucket = group[-1]["start"] == latest_start
        all_closed = all(item["status"] == "CLOSED" for item in group)

        if not full_36d:
            bucket_type = "YEAR_TAIL_PARTIAL"
            if complete and all_closed:
                status = "PARTIAL_YEAR_CLOSED"
            elif starts_at_boundary and contiguous_from_start and is_latest_bucket and group[-1]["status"] == "RUNNING":
                status = "PARTIAL_YEAR_RUNNING"
            else:
                status = "PARTIAL_YEAR_INCOMPLETE"
            eligible = False
        else:
            bucket_type = "FULL_36D"
            if complete and all_closed:
                status = "CLOSED"
            elif starts_at_boundary and contiguous_from_start and is_latest_bucket and group[-1]["status"] == "RUNNING":
                status = "RUNNING"
            elif not starts_at_boundary:
                status = "HISTORY_INCOMPLETE"
            else:
                status = "DATA_GAP_OR_INCOMPLETE"
            eligible = status == "CLOSED"

        last_daily_close_exclusive = group[-1]["close_exclusive"]
        output.append({
            "symbol": symbol,
            "calendar_year": start.year,
            "bucket_index": bucket_index,
            "bucket_type": bucket_type,
            "start_utc": iso_utc(start),
            "start_unix_ms": unix_ms(start),
            "end_exclusive_utc": iso_utc(end),
            "end_exclusive_unix_ms": unix_ms(end),
            "bucket_end_inclusive_unix_ms": unix_ms(end) - 1,
            "last_daily_open_utc": iso_utc(group[-1]["start"]),
            "last_daily_close_exclusive_utc": iso_utc(last_daily_close_exclusive),
            "last_daily_close_exclusive_unix_ms": unix_ms(last_daily_close_exclusive),
            "last_daily_close_inclusive_unix_ms": unix_ms(last_daily_close_exclusive) - 1,
            "source_days": len(group),
            "expected_days": expected_days,
            "is_full_36d": str(full_36d).lower(),
            "status": status,
            "signal_eligible": str(eligible).lower(),
            "open": f"{group[0]['open']:.8f}",
            "high": f"{max(item['high'] for item in group):.8f}",
            "low": f"{min(item['low'] for item in group):.8f}",
            "close": f"{group[-1]['close']:.8f}",
            "volume": f"{sum(item['volume'] for item in group):.8f}",
        })
    return output


def self_check() -> None:
    """Guard the annual reset schedule and the 5/6-day year-end tail."""
    expected_2026 = [
        "2026-01-01", "2026-02-06", "2026-03-14", "2026-04-19",
        "2026-05-25", "2026-06-30", "2026-08-05", "2026-09-10",
        "2026-10-16", "2026-11-21", "2026-12-27",
    ]
    cursor = datetime(2026, 1, 1, tzinfo=UTC)
    actual = []
    for _ in range(len(expected_2026)):
        actual.append(cursor.strftime("%Y-%m-%d"))
        cursor = min(cursor + timedelta(days=DAYS), datetime(cursor.year + 1, 1, 1, tzinfo=UTC))
    if actual != expected_2026:
        raise AssertionError(f"2026 annual 36D boundaries changed: {actual}")
    if bucket_bounds(datetime(2026, 12, 27, tzinfo=UTC))[3] != 5:
        raise AssertionError("2026 year-end remainder must be 5 days")
    if bucket_bounds(datetime(2024, 12, 26, tzinfo=UTC))[3] != 6:
        raise AssertionError("2024 leap-year remainder must be 6 days")


def main() -> None:
    self_check()
    rows: list[dict] = []
    for symbol in SYMBOLS:
        audited = audit_symbol(symbol, read_daily(symbol))
        rows.extend(audited)
        closed = sum(row["status"] == "CLOSED" for row in audited)
        running = sum(row["status"] == "RUNNING" for row in audited)
        partial = sum(row["bucket_type"] == "YEAR_TAIL_PARTIAL" for row in audited)
        print(f"{symbol}: {closed} full CLOSED, {running} RUNNING, {partial} year-tail partial")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} calendar audit rows to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
