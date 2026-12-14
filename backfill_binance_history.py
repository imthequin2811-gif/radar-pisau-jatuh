"""One-time full-history backfill using Binance's official Vision monthly archives.

Executed only by GitHub Actions. ZIP SHA256 checksums are verified before parsing.
Existing CLOSED rows are immutable: any overlap mismatch aborts the whole update.
"""
import concurrent.futures
import csv
import hashlib
import io
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from refresh_binance_spot import (
    DAY_MS, SOURCE_DIR, SYMBOLS, merge_history, read_history, utc, validate,
)

BASE = "https://data.binance.vision/data/spot/monthly/klines"
FIRST_MONTH = {
    "BTCUSDT": (2017, 8),
    "ETHUSDT": (2017, 8),
    "BNBUSDT": (2017, 11),
    "SOLUSDT": (2020, 8),
}
LAST_MONTH = (2024, 3)  # Includes overlap with the existing March 2024 archive.
MAX_WORKERS = 4


def normalize_timestamp(value):
    """Binance Spot archive timestamps switched from ms to us on 2025-01-01."""
    stamp = int(value)
    if stamp >= 10**15:
        stamp //= 1000
    return stamp


def month_sequence(start, end):
    year, month = start
    end_year, end_month = end
    result = []
    while (year, month) <= (end_year, end_month):
        result.append((year, month))
        month += 1
        if month == 13:
            year += 1
            month = 1
    return result


def download_bytes(url):
    errors = []
    for attempt in range(3):
        try:
            request = Request(
                url,
                headers={"User-Agent": "Personal-Research-Binance-Vision-Backfill/1.0"},
            )
            with urlopen(request, timeout=45) as response:
                return response.read()
        except HTTPError as exc:
            if exc.code == 404:
                raise
            errors.append(f"HTTP {exc.code}")
        except (URLError, OSError) as exc:
            errors.append(str(exc))
        if attempt < 2:
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Download failed for {url}: {' | '.join(errors)}")


def parse_archive_zip(payload, symbol, year, month):
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(csv_names) != 1:
            raise ValueError(f"{symbol} {year}-{month:02d}: expected one CSV in ZIP")
        text = archive.read(csv_names[0]).decode("utf-8-sig")

    rows = []
    for line_no, raw in enumerate(csv.reader(io.StringIO(text)), start=1):
        if not raw:
            continue
        if not raw[0].strip().isdigit():
            continue  # Tolerate an optional provider header, without inventing fields.
        if len(raw) < 7:
            raise ValueError(f"{symbol} {year}-{month:02d}: malformed CSV row {line_no}")
        start = normalize_timestamp(raw[0])
        end = normalize_timestamp(raw[6])
        opened = datetime.fromtimestamp(start / 1000, timezone.utc)
        if (opened.year, opened.month) != (year, month):
            raise ValueError(
                f"{symbol} {year}-{month:02d}: row timestamp outside archive month"
            )
        rows.append([start, *raw[1:6], end])

    if not rows:
        raise ValueError(f"{symbol} {year}-{month:02d}: empty monthly archive")
    rows.sort(key=lambda row: row[0])
    now_ms = int(time.time() * 1000)
    validate(rows, now_ms, minimum=1)
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError(f"{symbol} {year}-{month:02d}: duplicate open time")
    return rows


def fetch_month(symbol, year, month):
    filename = f"{symbol}-1d-{year}-{month:02d}.zip"
    url = f"{BASE}/{symbol}/1d/{filename}"
    checksum_text = download_bytes(url + ".CHECKSUM").decode("utf-8").strip()
    parts = checksum_text.split()
    if not parts or len(parts[0]) != 64:
        raise ValueError(f"{filename}: malformed SHA256 checksum file")
    expected = parts[0].lower()
    payload = download_bytes(url)
    actual = hashlib.sha256(payload).hexdigest()
    if actual != expected:
        raise ValueError(f"{filename}: SHA256 mismatch")
    return parse_archive_zip(payload, symbol, year, month)


def fetch_archive_history(symbol):
    months = month_sequence(FIRST_MONTH[symbol], LAST_MONTH)
    results = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = {
            pool.submit(fetch_month, symbol, year, month): (year, month)
            for year, month in months
        }
        for future in concurrent.futures.as_completed(futures):
            year, month = futures[future]
            results[(year, month)] = future.result()

    rows = []
    for key in sorted(results):
        rows.extend(results[key])
    rows.sort(key=lambda row: row[0])
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError(f"{symbol}: duplicate open times across monthly archives")
    validate(rows, int(time.time() * 1000), minimum=600)
    return rows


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


def fetch_symbol(symbol):
    path = SOURCE_DIR / f"{symbol}_1D_source.csv"
    existing = read_history(path)
    archive_rows = fetch_archive_history(symbol)
    archive_starts = {row[0] for row in archive_rows}

    overlap = [row for row, _status in existing if row[0] in archive_starts]
    if len(overlap) < 20:
        raise ValueError(f"{symbol}: insufficient overlap with existing March 2024 cache")

    merged = merge_history(existing, archive_rows, int(time.time() * 1000))
    merged_rows = [row for row, _status in merged]
    if len(merged_rows) <= len(existing) or merged_rows[0][0] >= existing[0][0][0]:
        raise ValueError(f"{symbol}: archive did not extend earlier history")

    gaps = sum(
        1 for left, right in zip(merged_rows, merged_rows[1:])
        if right[0] - left[0] > DAY_MS
    )
    print(
        f"{symbol}: {len(archive_rows)} verified archive rows; "
        f"{len(merged_rows)} CLOSED total; first {utc(merged_rows[0][0])}; "
        f"latest {utc(merged_rows[-1][0])}; calendar gaps {gaps}",
        flush=True,
    )
    return merged_rows


def main():
    # Fetch and validate every symbol before replacing any existing source file.
    snapshots = {symbol: fetch_symbol(symbol) for symbol in SYMBOLS}
    SOURCE_DIR.mkdir(parents=True, exist_ok=True)
    for symbol, rows in snapshots.items():
        write_history(SOURCE_DIR / f"{symbol}_1D_source.csv", rows)


if __name__ == "__main__":
    main()
