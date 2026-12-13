#!/usr/bin/env python3
"""Read-only OKX Spot BTC-USDT historical source extension. No orders, no fitting."""
import csv
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone, date, timedelta
from decimal import Decimal
from pathlib import Path

OUT = Path("probe-artifacts-history")
OUT.mkdir(exist_ok=True)
BASE = "https://www.okx.com/api/v5"
INST = "BTC-USDT"
DAY_MS = 86_400_000
TF3_MS = 3 * DAY_MS
TARGET = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
MAX_PAGES = 12
LIMIT = 300

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def iso_ms(ts):
    return datetime.fromtimestamp(int(ts) / 1000, timezone.utc).isoformat()

def write_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")

def get_json(name, path, params=None):
    params = dict(params or {})
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    started = utc_now()
    item = {"name": name, "url": url, "request_started_at": started}
    raw = b""
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "BTC-Multi-WMA-M01-OKX-History-Extension/1.0",
                     "Accept": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            status = resp.status
            headers = {k.lower(): v for k, v in resp.headers.items()
                       if k.lower() in ("date", "content-type", "cache-control",
                                        "age", "etag", "last-modified", "retry-after")}
        raw_path = OUT / (name + ".raw.json")
        raw_path.write_bytes(raw)
        parsed = json.loads(raw.decode("utf-8"))
        item.update({
            "transport_status": "PASS" if 200 <= status < 300 else "HTTP_ERROR",
            "http_status": status,
            "response_headers": headers,
            "response_completed_at": utc_now(),
            "raw_file": raw_path.name,
            "raw_bytes": len(raw),
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "json_parse": "PASS",
            "json": parsed,
        })
    except urllib.error.HTTPError as e:
        raw = e.read()
        raw_path = OUT / (name + ".raw.json")
        raw_path.write_bytes(raw)
        item.update({
            "transport_status": "HTTP_ERROR", "http_status": e.code,
            "response_completed_at": utc_now(), "raw_file": raw_path.name,
            "raw_bytes": len(raw), "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "error": str(e),
        })
    except Exception as e:
        if raw:
            raw_path = OUT / (name + ".raw.json")
            raw_path.write_bytes(raw)
            item.update({"raw_file": raw_path.name, "raw_bytes": len(raw),
                         "raw_sha256": hashlib.sha256(raw).hexdigest()})
        item.update({"transport_status": "BLOCKED", "response_completed_at": utc_now(),
                     "error_type": type(e).__name__, "error": str(e)})
    write_json(name + ".evidence.json", {k: v for k, v in item.items() if k != "json"})
    return item

def row_map(raw):
    if not isinstance(raw, list) or len(raw) < 9:
        return None
    try:
        ts = int(raw[0])
        o, h, l, c, v = map(Decimal, raw[1:6])
        confirm = str(raw[8])
    except Exception:
        return None
    valid = (h >= max(o, c, l) and l <= min(o, c, h) and v >= 0)
    return {"ts": ts, "open": str(o), "high": str(h), "low": str(l),
            "close": str(c), "volume": str(v), "confirm": confirm,
            "ohlcv_valid": bool(valid)}

def fetch_history(label, bar, interval_ms):
    pages = []
    merged = {}
    after = None
    previous_oldest = None
    stop_reason = "MAX_PAGES"
    for page in range(MAX_PAGES):
        params = {"instId": INST, "bar": bar, "limit": str(LIMIT)}
        if after is not None:
            params["after"] = str(after)
        item = get_json(f"{label}_history_page_{page:02d}", "/market/history-candles", params)
        pages.append({k: v for k, v in item.items() if k != "json"})
        data = ((item.get("json") or {}).get("data") or [])
        if item.get("transport_status") != "PASS" or not data:
            stop_reason = "REQUEST_FAILED_OR_EMPTY"
            break
        page_rows = [row_map(x) for x in data]
        page_rows = [x for x in page_rows if x is not None]
        if not page_rows:
            stop_reason = "NO_VALID_ROWS"
            break
        stamps = [x["ts"] for x in page_rows]
        oldest = min(stamps)
        new_count = 0
        for x in page_rows:
            old = merged.get(x["ts"])
            if old is None:
                merged[x["ts"]] = x
                new_count += 1
            elif old["confirm"] != "1" and x["confirm"] == "1":
                merged[x["ts"]] = x
        if oldest <= TARGET:
            stop_reason = "TARGET_START_REACHED"
            break
        if previous_oldest is not None and oldest >= previous_oldest:
            stop_reason = "PAGINATION_NOT_ADVANCING"
            break
        if new_count == 0:
            stop_reason = "NO_NEW_TIMESTAMPS"
            break
        previous_oldest = oldest
        after = oldest
        time.sleep(0.20)
    rows = sorted(merged.values(), key=lambda x: x["ts"])
    return rows, {"bar": bar, "interval_ms": interval_ms, "pages": pages,
                  "page_count": len(pages), "merged_rows": len(rows),
                  "stop_reason": stop_reason}

def merge_latest(history_rows, latest_item):
    merged = {x["ts"]: x for x in history_rows}
    data = ((latest_item.get("json") or {}).get("data") or [])
    for raw in data:
        x = row_map(raw)
        if x is None:
            continue
        old = merged.get(x["ts"])
        if old is None or (old["confirm"] != "1" and x["confirm"] == "1"):
            merged[x["ts"]] = x
    return sorted(merged.values(), key=lambda x: x["ts"])

def summarize(rows, interval_ms):
    stamps = [x["ts"] for x in rows]
    unique = sorted(set(stamps))
    gaps = []
    for a, b in zip(unique, unique[1:]):
        if b - a != interval_ms:
            gaps.append({"from": iso_ms(a), "to": iso_ms(b),
                         "delta_ms": b - a, "missing_intervals": max(0, (b-a)//interval_ms-1)})
    closed = [x for x in rows if x["confirm"] == "1"]
    running = [x for x in rows if x["confirm"] == "0"]
    return {
        "rows": len(rows), "closed": len(closed), "running": len(running),
        "first_open_utc": iso_ms(rows[0]["ts"]) if rows else None,
        "last_open_utc": iso_ms(rows[-1]["ts"]) if rows else None,
        "last_closed_open_utc": iso_ms(closed[-1]["ts"]) if closed else None,
        "last_closed_close_utc": iso_ms(closed[-1]["ts"] + interval_ms) if closed else None,
        "duplicate_timestamps": len(stamps) - len(unique),
        "continuity_pass": len(unique) >= 2 and not gaps,
        "gap_or_interval_anomalies": gaps[:50],
        "ohlcv_valid_all": bool(rows) and all(x["ohlcv_valid"] for x in rows),
        "utc_epoch_aligned": all(ts % interval_ms == 0 for ts in unique),
    }

def aggregate_group(group, tf_days, start_ts, end_ts):
    group = sorted(group, key=lambda x: x["ts"])
    expected = int((end_ts - start_ts) // DAY_MS)
    if expected <= 0 or len(group) != expected:
        return None
    expected_ts = [start_ts + i * DAY_MS for i in range(expected)]
    if [x["ts"] for x in group] != expected_ts or not all(x["confirm"] == "1" for x in group):
        return None
    return {
        "tf_days": tf_days, "open_time_utc": iso_ms(start_ts), "close_time_utc": iso_ms(end_ts),
        "open": group[0]["open"],
        "high": str(max(Decimal(x["high"]) for x in group)),
        "low": str(min(Decimal(x["low"]) for x in group)),
        "close": group[-1]["close"],
        "volume": str(sum((Decimal(x["volume"]) for x in group), Decimal("0"))),
        "source_daily_rows": len(group), "status": "CLOSED",
    }

def derive_annual_from_daily(daily_rows, tf_days):
    by_ts = {x["ts"]: x for x in daily_rows}
    years = sorted({datetime.fromtimestamp(x["ts"]/1000, timezone.utc).year for x in daily_rows})
    out = []
    for year in years:
        year_start = datetime(year, 1, 1, tzinfo=timezone.utc)
        next_year = datetime(year + 1, 1, 1, tzinfo=timezone.utc)
        days_in_year = (next_year - year_start).days
        for offset in range(0, days_in_year, tf_days):
            start = int((year_start + timedelta(days=offset)).timestamp() * 1000)
            end_dt = min(year_start + timedelta(days=offset + tf_days), next_year)
            end = int(end_dt.timestamp() * 1000)
            expected = int((end - start) // DAY_MS)
            group = [by_ts.get(start + i*DAY_MS) for i in range(expected)]
            if any(x is None for x in group):
                continue
            bar = aggregate_group(group, tf_days, start, end)
            if bar:
                out.append(bar)
    return out

def native_3d_alignment(rows):
    checks = []
    for x in rows:
        if x["confirm"] != "1":
            continue
        dt = datetime.fromtimestamp(x["ts"]/1000, timezone.utc)
        y0 = datetime(dt.year, 1, 1, tzinfo=timezone.utc)
        offset = (dt.date() - y0.date()).days
        next_year = datetime(dt.year+1, 1, 1, tzinfo=timezone.utc)
        end_dt = datetime.fromtimestamp((x["ts"]+TF3_MS)/1000, timezone.utc)
        checks.append({
            "open_utc": dt.isoformat(),
            "epoch_3d_aligned": x["ts"] % TF3_MS == 0,
            "annual_jan1_3d_aligned": offset % 3 == 0 and end_dt <= next_year,
            "crosses_year_boundary": end_dt > next_year,
        })
    return {
        "closed_rows_checked": len(checks),
        "epoch_3d_aligned_count": sum(x["epoch_3d_aligned"] for x in checks),
        "annual_jan1_3d_aligned_count": sum(x["annual_jan1_3d_aligned"] for x in checks),
        "crosses_year_boundary_count": sum(x["crosses_year_boundary"] for x in checks),
        "non_annual_aligned_examples": [x for x in checks if not x["annual_jan1_3d_aligned"]][:12],
    }

def compare_native3d_daily(native3d, daily):
    daily_by_ts = {x["ts"]: x for x in daily}
    checked, missing, mismatches = 0, 0, []
    price_tol, vol_tol = Decimal("0.0000001"), Decimal("0.00000001")
    for n in native3d:
        if n["confirm"] != "1":
            continue
        parts = [daily_by_ts.get(n["ts"] + i*DAY_MS) for i in range(3)]
        if any(x is None or x["confirm"] != "1" for x in parts):
            missing += 1
            continue
        agg = {
            "open": parts[0]["open"],
            "high": str(max(Decimal(x["high"]) for x in parts)),
            "low": str(min(Decimal(x["low"]) for x in parts)),
            "close": parts[-1]["close"],
            "volume": str(sum((Decimal(x["volume"]) for x in parts), Decimal("0"))),
        }
        fails = []
        for field in ("open","high","low","close"):
            if abs(Decimal(n[field]) - Decimal(agg[field])) > price_tol:
                fails.append(field)
        if abs(Decimal(n["volume"]) - Decimal(agg["volume"])) > vol_tol:
            fails.append("volume")
        checked += 1
        if fails:
            mismatches.append({"open_time_utc": iso_ms(n["ts"]), "fields": fails,
                               "native": {k:n[k] for k in ("open","high","low","close","volume")},
                               "daily_aggregate": agg})
    return {"checked": checked, "missing_daily_constituents": missing,
            "mismatch_count": len(mismatches), "mismatch_examples": mismatches[:20],
            "status": "PASS" if checked > 0 and not mismatches and not missing else "PARTIAL"}

def write_csv(name, rows, fields):
    path = OUT / name
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k) for k in fields})
    raw = path.read_bytes()
    return {"file": name, "rows": len(rows), "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest()}

def main():
    started = utc_now()
    server = get_json("okx_server_time", "/public/time")
    latest_1d = get_json("okx_latest_1Dutc", "/market/candles",
                         {"instId": INST, "bar": "1Dutc", "limit": "100"})
    latest_3d = get_json("okx_latest_3Dutc", "/market/candles",
                         {"instId": INST, "bar": "3Dutc", "limit": "100"})
    hist_1d, meta_1d = fetch_history("okx_1Dutc", "1Dutc", DAY_MS)
    hist_3d, meta_3d = fetch_history("okx_3Dutc", "3Dutc", TF3_MS)
    daily = merge_latest(hist_1d, latest_1d)
    native3d = merge_latest(hist_3d, latest_3d)

    annual = {}
    annual_csvs = []
    for tf in (3,6,12,18,36,48,96):
        bars = derive_annual_from_daily(daily, tf)
        annual[str(tf)] = {"complete_closed_bars": len(bars),
                           "first_open_utc": bars[0]["open_time_utc"] if bars else None,
                           "last_close_utc": bars[-1]["close_time_utc"] if bars else None}
        annual_csvs.append(write_csv(
            f"okx_derived_annual_{tf}D.csv", bars,
            ["tf_days","open_time_utc","close_time_utc","open","high","low","close","volume","source_daily_rows","status"]
        ))

    summary = {
        "probe_id": "BTC_MULTI_WMA_R02_M01_OKX_HISTORY_EXTENSION_R01",
        "started_at": started, "completed_at": utc_now(),
        "source": {"venue":"OKX","market":"SPOT","instrument":INST,
                   "base":"BTC","quote":"USDT","history_endpoint":"/api/v5/market/history-candles",
                   "history_limit_per_page":LIMIT,"target_start_utc":"2021-01-01",
                   "note":"Read-only public market data; no orders, no fitting, no parameter selection."},
        "environment": {"runner_os":os.getenv("RUNNER_OS"),"github_run_id":os.getenv("GITHUB_RUN_ID"),
                        "github_sha":os.getenv("GITHUB_SHA"),"github_ref":os.getenv("GITHUB_REF")},
        "server_time_receipt": {k:v for k,v in server.items() if k!="json"},
        "history_1Dutc": meta_1d, "history_3Dutc": meta_3d,
        "daily_1Dutc": summarize(daily, DAY_MS),
        "native_3Dutc": summarize(native3d, TF3_MS),
        "native_3D_calendar_alignment": native_3d_alignment(native3d),
        "native_3D_vs_daily_constituents": compare_native3d_daily(native3d, daily),
        "annual_jan1_utc_derived_bars_from_native_1D": annual,
        "raw_page_count": len(meta_1d["pages"]) + len(meta_3d["pages"]),
        "csv_outputs": annual_csvs,
        "status": "SOURCE_RECEIPTS_ONLY_NO_RESEARCH_FIT",
    }
    write_json("SUMMARY.json", summary)
    readme = (
        "M01 OKX HISTORY EXTENSION R01\n"
        "Read-only OKX Spot BTC-USDT 1Dutc and 3Dutc history receipts.\n"
        "All annual Jan-1 UTC 3D/6D/12D/18D/36D/48D/96D outputs are derived from CLOSED native 1D constituents.\n"
        "Native 3D is separately checked against its three CLOSED daily constituents and its calendar alignment is explicitly measured.\n"
        "No parameter fitting, backtest, model training, trading signal, order, source promotion or production activation.\n"
    )
    (OUT / "README.txt").write_text(readme, encoding="utf-8")
    print(json.dumps({
        "status": summary["status"],
        "daily": summary["daily_1Dutc"],
        "native3d": summary["native_3Dutc"],
        "native3d_alignment": summary["native_3D_calendar_alignment"],
        "native3d_daily_parity": summary["native_3D_vs_daily_constituents"],
        "annual_derived": annual,
        "pages_1d": meta_1d["page_count"], "pages_3d": meta_3d["page_count"],
    }, indent=2))

if __name__ == "__main__":
    main()
