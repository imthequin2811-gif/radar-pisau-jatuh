#!/usr/bin/env python3
"""Append only the latest published daily DeFiLlama TVL point.
This is a TVL-only fallback. Binance Spot collection has been removed from the active path.
Existing historical rows are preserved; no synthetic OHLC or intraday market data is produced.
"""
import csv, io, json, math, os, sys, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "tvl"
DAILY = OUT / "daily_official.csv"
STATUS = OUT / "state_status.json"

def ts(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def fetch(url):
    err = None
    for i in range(3):
        try:
            request = Request(url, headers={"User-Agent":"RadarTVLResearch/1.0", "Accept":"application/json", "Cache-Control":"no-cache"})
            with urlopen(request, timeout=35) as response:
                return json.load(response)
        except Exception as e:
            err = e
            if i < 2: time.sleep(2+3*i)
    raise RuntimeError(f"Could not fetch {url}: {err}")

def save_csv(path, headers, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    s = io.StringIO(newline="")
    writer = csv.DictWriter(s, fieldnames=headers, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(s.getvalue(), encoding="utf-8")
    os.replace(tmp,path)

def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, separators=(",",":"))+"\n", encoding="utf-8")
    os.replace(tmp,path)

def existing(path):
    if not path.exists(): return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def capture_tvl(now_ms):
    history = fetch("https://api.llama.fi/v2/historicalChainTvl")
    if not isinstance(history, list):
        raise ValueError("Unexpected DeFiLlama daily TVL schema")

    latest = None
    valid_count = 0
    for record in history:
        if not isinstance(record, dict):
            continue
        date_unix, value = record.get("date"), record.get("tvl")
        if (isinstance(date_unix, (int, float)) and not isinstance(date_unix, bool)
            and isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(date_unix) and math.isfinite(value) and value > 0):
            valid_count += 1
            candidate = {
                "source_date_utc": ts(date_unix),
                "tvl_usd": f"{value:.8f}",
                "source_unix_s": int(date_unix),
            }
            if latest is None or candidate["source_unix_s"] > latest["source_unix_s"]:
                latest = candidate

    if valid_count < 100 or latest is None:
        raise ValueError("Insufficient valid daily TVL history")

    existing_rows = existing(DAILY)
    by_date = {
        row["source_date_utc"]: row
        for row in existing_rows
        if row.get("source_date_utc")
    }
    previous = by_date.get(latest["source_date_utc"])
    appended = previous is None
    revision_detected = previous is not None and previous.get("tvl_usd") != latest["tvl_usd"]

    if appended:
        by_date[latest["source_date_utc"]] = latest
        save_csv(
            DAILY,
            ["source_date_utc", "tvl_usd", "source_unix_s"],
            [by_date[key] for key in sorted(by_date)],
        )

    return latest, len(by_date), appended, revision_detected


def main():
    now = int(time.time() * 1000)
    status = {
        "received_at_utc": ts(now / 1000),
        "producer": "github_actions",
        "provider": "DeFiLlama",
        "series": "daily_official_tvl",
        "tvl": {"success": False},
    }
    try:
        row, count, appended, revision = capture_tvl(now)
        status["tvl"] = {
            "success": True,
            "latest_daily_date_utc": row["source_date_utc"],
            "latest_daily_tvl_usd": row["tvl_usd"],
            "stored_daily_rows": count,
            "new_daily_row_appended": appended,
            "provider_revision_detected": revision,
            "source": "https://api.llama.fi/v2/historicalChainTvl",
        }
        print(
            "DeFiLlama daily TVL:",
            row["source_date_utc"],
            row["tvl_usd"],
            "appended:",
            appended,
            "revision_detected:",
            revision,
        )
    except Exception as exc:
        status["tvl"] = {"success": False, "error": str(exc)}
        print("Daily TVL capture failed:", exc, file=sys.stderr)

    save_json(STATUS, status)
    if not status["tvl"]["success"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
