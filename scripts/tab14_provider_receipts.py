#!/usr/bin/env python3
"""Isolated Tab14 provider receipt adapter. Does not alter Radar main or publish signals."""
from __future__ import annotations
import datetime as dt
import csv
import hashlib
import json
import os
import pathlib
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

OUT = pathlib.Path("data/tab14_provider_receipts")
OUT.mkdir(parents=True, exist_ok=True)
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
START = int(dt.datetime(2026, 11, 1, tzinfo=UTC).timestamp())
END = int((NOW + dt.timedelta(days=1)).timestamp())

ASSETS = {
    "SQQQ": {"candidates": ["SQQQ"], "mapping": ["EXACT_EQUITY"]},
    "GLL": {"candidates": ["GLL"], "mapping": ["EXACT_EQUITY"]},
    "ZSL": {"candidates": ["ZSL"], "mapping": ["EXACT_EQUITY"]},
    "SCO": {"candidates": ["SCO"], "mapping": ["EXACT_EQUITY"]},
    "SVXY": {"candidates": ["SVXY"], "mapping": ["EXACT_EQUITY"]},
    "XAUUSD": {"candidates": ["XAUUSD=X", "STOOQ:xauusd", "GC=F"], "mapping": ["EXACT_SPOT_FX", "EXACT_SPOT_STOOQ", "FUTURES_PROXY"]},
    "XAGUSD": {"candidates": ["XAGUSD=X", "STOOQ:xagusd", "SI=F"], "mapping": ["EXACT_SPOT_FX", "EXACT_SPOT_STOOQ", "FUTURES_PROXY"]},
    "BRENT": {"candidates": ["XBRUSD=X", "STOOQ:brent", "BZ=F"], "mapping": ["EXACT_SPOT_FX", "STOOQ_COMMODITY_REFERENCE", "FUTURES_PROXY"]},
    "WTI": {"candidates": ["XTIUSD=X", "STOOQ:wti", "CL=F"], "mapping": ["EXACT_SPOT_FX", "STOOQ_COMMODITY_REFERENCE", "FUTURES_PROXY"]},
}

def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()

def fetch_symbol(symbol: str):
    encoded = urllib.parse.quote(symbol, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded}"
        f"?period1={START}&period2={END}&interval=1d&includePrePost=false&events=div%2Csplits"
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Tab14ProviderReceipt/1.0)",
            "Accept": "application/json",
            "Cache-Control": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = response.read()
        http_status = response.status
    payload = json.loads(raw.decode("utf-8"))
    chart = payload.get("chart", {})
    if chart.get("error"):
        raise RuntimeError(f"Yahoo chart error: {chart['error']}")
    result = (chart.get("result") or [None])[0]
    if not result:
        raise RuntimeError("Yahoo chart returned no result")
    meta = result.get("meta") or {}
    tz_name = meta.get("exchangeTimezoneName") or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz_name, tz = "UTC", UTC
    local_today = dt.datetime.now(tz).date()
    quote = (result.get("indicators") or {}).get("quote") or [{}]
    quote = quote[0]
    timestamps = result.get("timestamp") or []
    fields = {k: quote.get(k) or [] for k in ("open", "high", "low", "close", "volume")}
    closed, running = [], []
    for i, ts in enumerate(timestamps):
        bar_dt = dt.datetime.fromtimestamp(int(ts), tz)
        bar_day = bar_dt.date()
        vals = {k: (fields[k][i] if i < len(fields[k]) else None) for k in fields}
        if any(vals[k] is None for k in ("open", "high", "low", "close")):
            continue
        row = {
            "date": bar_day.isoformat(),
            "provider_bar_timestamp": bar_dt.isoformat(),
            "open": float(vals["open"]),
            "high": float(vals["high"]),
            "low": float(vals["low"]),
            "close": float(vals["close"]),
            "volume": float(vals["volume"] or 0),
        }
        if row["high"] < max(row["open"], row["close"]) or row["low"] > min(row["open"], row["close"]):
            raise RuntimeError(f"OHLC integrity failure on {row['date']}")
        if row["high"] < row["low"] or row["volume"] < 0:
            raise RuntimeError(f"OHLC/volume bounds failure on {row['date']}")
        if bar_day < local_today:
            row["status"] = "CLOSED"
            closed.append(row)
        else:
            row["status"] = "RUNNING_OR_CURRENT_DAY"
            running.append(row)
    closed.sort(key=lambda x: x["date"])
    if not closed:
        raise RuntimeError("No completed daily bars returned")
    received_at = dt.datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    normalized = json.dumps(closed, sort_keys=True, separators=(",", ":")).encode()
    receipt = {
        "provider": "Yahoo Finance",
        "symbol": symbol,
        "endpoint": url,
        "http_status": http_status,
        "received_at": received_at,
        "provider_asof": closed[-1]["date"],
        "provider_asof_precision": "DAILY_BAR_DATE",
        "latest_closed_day": closed[-1]["date"],
        "exchange_timezone": tz_name,
        "instrument_type": meta.get("instrumentType"),
        "currency": meta.get("currency"),
        "exchange_name": meta.get("fullExchangeName") or meta.get("exchangeName"),
        "status": "SUCCESS",
        "raw_provider_payload_sha256": sha(raw),
        "collector_artifact_sha256": sha(normalized),
        "latest_closed_bar": closed[-1],
        "latest_running_preview": running[-1] if running else None,
    }
    return closed, receipt, raw


def fetch_stooq(symbol: str):
    d1 = "20261101"
    d2 = NOW.strftime("%Y%m%d")
    url = f"https://stooq.com/q/d/l/?s={urllib.parse.quote(symbol, safe='')}&i=d&d1={d1}&d2={d2}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; Tab14ProviderReceipt/1.0)", "Accept": "text/csv", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = response.read()
        http_status = response.status
    text = raw.decode("utf-8-sig").strip()
    if not text or "Date,Open,High,Low,Close" not in text.splitlines()[0]:
        raise RuntimeError("Stooq returned no recognized OHLC CSV header")
    parsed = list(csv.DictReader(text.splitlines()))
    today_utc = dt.datetime.now(UTC).date()
    closed = []
    for item in parsed:
        day = dt.date.fromisoformat(item["Date"])
        vals = [item.get(k) for k in ("Open", "High", "Low", "Close")]
        if any(v in (None, "") for v in vals):
            continue
        op, hi, lo, cl = map(float, vals)
        if hi < max(op, cl) or lo > min(op, cl) or hi < lo:
            raise RuntimeError(f"Stooq OHLC integrity failure on {day.isoformat()}")
        if day < today_utc:
            closed.append({
                "date": day.isoformat(),
                "provider_bar_timestamp": day.isoformat(),
                "open": op, "high": hi, "low": lo, "close": cl,
                "volume": float(item.get("Volume") or 0),
                "status": "CLOSED",
            })
    closed.sort(key=lambda x: x["date"])
    if not closed:
        raise RuntimeError("Stooq returned no completed daily bars")
    received_at = dt.datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    normalized = json.dumps(closed, sort_keys=True, separators=(",", ":")).encode()
    receipt = {
        "provider": "Stooq",
        "symbol": symbol,
        "endpoint": url,
        "http_status": http_status,
        "received_at": received_at,
        "provider_asof": closed[-1]["date"],
        "provider_asof_precision": "DAILY_BAR_DATE",
        "latest_closed_day": closed[-1]["date"],
        "exchange_timezone": "UTC",
        "instrument_type": "SPOT_REFERENCE",
        "status": "SUCCESS",
        "raw_provider_payload_sha256": sha(raw),
        "collector_artifact_sha256": sha(normalized),
        "latest_closed_bar": closed[-1],
        "latest_running_preview": None,
    }
    return closed, receipt, raw

def main():
    all_bars, receipts, errors = {}, {}, {}
    for asset, cfg in ASSETS.items():
        success = False
        for symbol, mapping in zip(cfg["candidates"], cfg["mapping"]):
            try:
                bars, receipt, raw = fetch_stooq(symbol.split(':',1)[1]) if symbol.startswith('STOOQ:') else fetch_symbol(symbol)
                receipt["asset"] = asset
                receipt["mapping"] = mapping
                receipt["research_eligible"] = mapping.startswith("EXACT_")
                receipts[asset] = receipt
                all_bars[asset] = bars
                print(
                    f"RECEIPT asset={asset} symbol={symbol} received_at={receipt['received_at']} "
                    f"latest_closed={receipt['latest_closed_day']} mapping={mapping} status=SUCCESS "
                    f"raw_sha256={receipt['raw_provider_payload_sha256']}"
                )
                success = True
                break
            except Exception as exc:
                errors[f"{asset}:{symbol}"] = f"{type(exc).__name__}: {exc}"
                print(f"RECEIPT asset={asset} symbol={symbol} status=ERROR reason={errors[f'{asset}:{symbol}']}")
        if not success:
            receipts[asset] = {
                "asset": asset,
                "status": "ERROR",
                "research_eligible": False,
                "error": errors.get(f"{asset}:{cfg['candidates'][-1]}", "all candidate symbols failed"),
            }
        time.sleep(0.5)

    manifest = {
        "schema": "TAB14_NATIVE_PROVIDER_RECEIPT_R01",
        "generated_at_utc": dt.datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "provider": "Yahoo Finance Chart API",
        "workflow_run_id": os.getenv("GITHUB_RUN_ID"),
        "workflow_run_number": os.getenv("GITHUB_RUN_NUMBER"),
        "branch": os.getenv("GITHUB_REF_NAME"),
        "publication_gate_open": False,
        "signal_allowed": False,
        "assets": receipts,
        "errors": errors,
    }
    bars_doc = {
        "schema": "TAB14_NATIVE_PROVIDER_OHLC_R01",
        "generated_at_utc": manifest["generated_at_utc"],
        "assets": all_bars,
    }
    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode()
    bars_bytes = json.dumps(bars_doc, indent=2, sort_keys=True).encode()
    (OUT / "provider_receipts.json").write_bytes(manifest_bytes)
    (OUT / "ohlcv_closed.json").write_bytes(bars_bytes)
    (OUT / "SHA256SUMS.txt").write_text(
        f"{sha(manifest_bytes)}  provider_receipts.json\n{sha(bars_bytes)}  ohlcv_closed.json\n",
        encoding="utf-8",
    )
    success_count = sum(1 for r in receipts.values() if r.get("status") == "SUCCESS")
    print(
        f"SUMMARY success={success_count}/{len(ASSETS)} errors={len(errors)} "
        f"publication_gate_open=false signal_allowed=false"
    )
    if success_count == 0:
        raise SystemExit("No Yahoo provider receipt succeeded")

if __name__ == "__main__":
    main()
