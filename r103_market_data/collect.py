"""R103 candidate market-data collector.

Public-source EOD data only. No synthetic candles, no broker orders, PAPER ONLY.
Yahoo continuous futures are candidate mappings until contract-roll methodology is
independently matched to the corresponding TradingView/exchange series.
"""
import argparse
import concurrent.futures
import csv
import datetime as dt
import html
import io
import json
import hashlib
import os
import math
from pathlib import Path
import re
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "data/r103_market_data/market-data.json"
UTC = dt.timezone.utc
NY = ZoneInfo("America/New_York")

SYMBOLS = {
    "TQQQ": "TQQQ", "SQQQ": "SQQQ",
    "GC1!": "GC=F", "SI1!": "SI=F", "HG1!": "HG=F",
    "CL1!": "CL=F", "BRN1!": "BZ=F", "NG1!": "NG=F",
    "META": "META", "VIX": "^VIX", "DXY": "DX-Y.NYB",
}
FUTURES = {"GC1!", "SI1!", "HG1!", "CL1!", "BRN1!", "NG1!"}
KNOWN_MARKET_HOLIDAYS = {"2023-11-23", "2025-05-26", "2025-06-19", "2025-07-04"}
HISTORY_START = {
    "TQQQ": dt.date(2010, 2, 11), "SQQQ": dt.date(2010, 2, 11),
    "GC1!": dt.date(2000, 1, 1), "SI1!": dt.date(2000, 1, 1),
    "HG1!": dt.date(2000, 1, 1), "CL1!": dt.date(2000, 1, 1),
    "BRN1!": dt.date(2000, 1, 1), "NG1!": dt.date(2000, 1, 1),
    "META": dt.date(2012, 5, 18), "DXY": dt.date(2000, 1, 1),
}
VIX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
NDTH_URL = "https://eoddata.com/stockquote/INDEX/NDTH.htm"


def iso(t):
    return t.astimezone(UTC).isoformat(timespec="seconds")


def download(url):
    error = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (R103 personal market research)", "Accept": "*/*"})
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.read(12000000).decode("utf-8-sig")
        except Exception as exc:
            error = exc
            time.sleep(attempt + 1)
    raise RuntimeError(str(error))


def yahoo(symbol, interval, range_):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(symbol, safe="")
    url += "?" + urllib.parse.urlencode({"range": range_, "interval": interval, "events": "div,splits"})
    payload = json.loads(download(url))
    result = payload.get("chart", {}).get("result")
    if not result:
        raise ValueError("Yahoo chart returned no result: " + str(payload.get("chart", {}).get("error")))
    if result[0].get("meta", {}).get("symbol") != symbol:
        raise ValueError("Unexpected Yahoo symbol identity")
    return result[0]


def number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def rows_sha256(rows):
    canonical = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def coverage_time(last_date, now):
    next_day = dt.date.fromisoformat(last_date) + dt.timedelta(days=1)
    while next_day.weekday() >= 5:
        next_day += dt.timedelta(days=1)
    boundary = dt.datetime.combine(next_day, dt.time(), UTC)
    return iso(min(now, boundary))


def validate_row(r, breadth=False, allow_negative=False):
    dt.date.fromisoformat(r["date"])
    if not all(number(r.get(k)) for k in ("open", "high", "low", "close")):
        raise ValueError("Invalid OHLC")
    if not allow_negative and any(r[k] <= 0 for k in ("open", "high", "low", "close")):
        raise ValueError("Non-positive OHLC outside an instrument allowing negative prices")
    if r["high"] + 1e-8 < max(r["open"], r["close"], r["low"]):
        raise ValueError("High below Open/Close/Low")
    if r["low"] - 1e-8 > min(r["open"], r["close"], r["high"]):
        raise ValueError("Low above Open/Close/High")
    if breadth and any(r[k] > 100 for k in ("open", "high", "low", "close")):
        raise ValueError("Breadth outside 0..100")
    if r.get("volume") is not None and (not number(r["volume"]) or r["volume"] < 0):
        raise ValueError("Invalid volume")
    if r.get("adj_close") is not None and (not number(r["adj_close"]) or r["adj_close"] <= 0):
        raise ValueError("Invalid adjusted close")
    if r.get("dividend") is not None and (not number(r["dividend"]) or r["dividend"] < 0):
        raise ValueError("Invalid dividend")
    if r.get("split") is not None and (not number(r["split"]) or r["split"] < 0):
        raise ValueError("Invalid split ratio")
    return r


def _event_day(key, event, tz):
    stamp = event.get("date")
    if stamp is None:
        stamp = int(key)
    return dt.datetime.fromtimestamp(stamp, tz).date().isoformat()


def _split_ratio(event):
    numerator = event.get("numerator")
    denominator = event.get("denominator")
    if number(numerator) and number(denominator) and denominator:
        return float(numerator) / float(denominator)
    ratio = event.get("splitRatio")
    if isinstance(ratio, str) and ":" in ratio:
        a, b = ratio.split(":", 1)
        try:
            return float(a) / float(b)
        except ValueError:
            return None
    return None


def daily_yahoo(j, now, symbol, min_rows=300):
    meta = j["meta"]
    tz = ZoneInfo(meta.get("exchangeTimezoneName") or "America/New_York")
    local_today = now.astimezone(tz).date()
    period = meta.get("currentTradingPeriod", {}).get("regular", {})
    session_start = dt.datetime.fromtimestamp(period.get("start", 0), tz).date()
    session_end = period.get("end", float("inf"))
    quotes = j["indicators"]["quote"][0]
    timestamps = j.get("timestamp", [])
    adj_values = (j.get("indicators", {}).get("adjclose") or [{}])[0].get("adjclose") or []
    volumes = quotes.get("volume") or []
    dividend_by_day = {}
    for key, event in (j.get("events", {}).get("dividends") or {}).items():
        try:
            dividend_by_day[_event_day(key, event, tz)] = float(event["amount"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    split_by_day = {}
    for key, event in (j.get("events", {}).get("splits") or {}).items():
        ratio = _split_ratio(event)
        if ratio is not None and ratio > 0:
            split_by_day[_event_day(key, event, tz)] = ratio
    rows, rejected, empty_nontrading, known_holidays = [], [], [], []
    for i, stamp in enumerate(timestamps):
        day = dt.datetime.fromtimestamp(stamp, tz).date()
        if day < HISTORY_START.get(symbol, dt.date(2000, 1, 1)) or day > local_today:
            continue
        if day == local_today and not (day == session_start and now.timestamp() >= session_end + 300):
            continue
        try:
            values = {k: quotes.get(k, [None] * len(timestamps))[i] for k in ("open", "high", "low", "close")}
            if any(v is None for v in values.values()):
                if all(v is None for v in values.values()) and day.weekday() >= 5:
                    empty_nontrading.append(day.isoformat())
                elif all(v is None for v in values.values()) and day.isoformat() in KNOWN_MARKET_HOLIDAYS:
                    known_holidays.append(day.isoformat())
                else:
                    rejected.append({"date": day.isoformat(), "reason": "missing OHLC"})
                continue
            adj = adj_values[i] if i < len(adj_values) else None
            volume = volumes[i] if i < len(volumes) else None
            row = {
                "date": day.isoformat(),
                **{k: round(float(v), 8) for k, v in values.items()},
                "adj_close": round(float(adj), 8) if number(adj) and adj > 0 else None,
                "volume": int(volume) if number(volume) and volume >= 0 else None,
                "dividend": dividend_by_day.get(day.isoformat(), 0.0),
                "split": split_by_day.get(day.isoformat(), 0.0),
            }
            rows.append(validate_row(row, allow_negative=symbol in FUTURES))
        except (ValueError, TypeError, IndexError) as exc:
            rejected.append({"date": day.isoformat(), "reason": str(exc)[:120]})
    rows = sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"])
    if len(rows) < min_rows:
        raise ValueError("Unexpectedly short Yahoo history: raw=%d accepted=%d rejected=%d" %
                         (len(timestamps), len(rows), len(rejected)))
    return {"rows": rows, "audit": {"rawRows": len(timestamps), "acceptedRows": len(rows),
                                    "rejectedRows": len(rejected), "rejectedExamples": rejected[:10],
                                    "emptyNonTradingRows": len(empty_nontrading),
                                    "emptyNonTradingExamples": empty_nontrading[:10],
                                    "knownMarketHolidayRows": len(known_holidays),
                                    "knownMarketHolidayExamples": known_holidays[:10],
                                    "historyStartRequested": HISTORY_START.get(symbol, dt.date(2000, 1, 1)).isoformat(),
                                    "timezone": str(tz), "providerSymbol": meta.get("symbol")}}

def quote_yahoo(j, now):
    m = j["meta"]
    price = m.get("regularMarketPrice")
    stamp = m.get("regularMarketTime")
    if not number(price) or price < 0 or not number(stamp) or stamp > now.timestamp() + 60:
        raise ValueError("Invalid/future quote")
    period = m.get("currentTradingPeriod", {}).get("regular", {})
    session = "OPEN" if period.get("start", 0) <= now.timestamp() < period.get("end", 0) else "CLOSED"
    return {
        "price": price, "asOf": iso(dt.datetime.fromtimestamp(stamp, UTC)), "fetchedAt": iso(now),
        "source": "Yahoo Finance · " + m["symbol"], "mode": "TIMESTAMPED_QUOTE",
        "marketSession": session, "delaySeconds": None, "liveVerified": False,
        "note": "Quote bertimestamp; latensi feed tidak dijamin. GitHub polling bukan streaming real-time.",
    }


def parse_vix(text, now):
    rows, rejected = [], []
    raw_count = 0
    for source in csv.DictReader(io.StringIO(text)):
        raw_count += 1
        try:
            day = dt.datetime.strptime(source["DATE"], "%m/%d/%Y").date()
            if not dt.date(1990, 1, 1) <= day <= now.astimezone(NY).date():
                continue
            row = {"date": day.isoformat(), **{k.lower(): float(source[k]) for k in ("OPEN", "HIGH", "LOW", "CLOSE")}}
            rows.append(validate_row(row))
        except (ValueError, TypeError, KeyError) as exc:
            rejected.append({"date": source.get("DATE"), "reason": str(exc)[:120]})
    rows = sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"])
    if len(rows) < 300:
        raise ValueError("Official Cboe VIX history unexpectedly short")
    return {"rows": rows, "audit": {"rawRows": raw_count, "acceptedRows": len(rows),
                                    "rejectedRows": len(rejected), "rejectedExamples": rejected[:10],
                                    "provider": "Cboe VIX History CSV"}}

def parse_ndth(text, now):
    if "Nasdaq 100 Stocks Above 200-Day Average" not in text:
        raise ValueError("NDTH source identity changed")
    local = now.astimezone(NY)
    rows, rejected = [], []
    raw_count = 0
    for tr in re.findall(r"<tr\b.*?</tr>", text, re.S | re.I):
        cells = [html.unescape(re.sub("<[^>]+>", "", x)).strip()
                 for x in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
        if len(cells) < 5:
            continue
        raw_count += 1
        try:
            day = dt.datetime.strptime(cells[0], "%d %b %y").date()
        except ValueError:
            continue  # EODData footer/summary rows are not dated observations.
        if day > local.date() or (day == local.date() and local.hour < 18):
            continue
        try:
            row = {"date": day.isoformat(), **{k: float(cells[i + 1].replace(",", "")) for i, k in enumerate(("open", "high", "low", "close"))}}
            rows.append(validate_row(row, breadth=True))
        except (ValueError, TypeError) as exc:
            rejected.append({"date": day.isoformat(), "reason": str(exc)[:120]})
    if not rows:
        raise ValueError("No completed NDTH daily observations found")
    return {"rows": sorted({r["date"]: r for r in rows}.values(), key=lambda r: r["date"]),
            "audit": {"rawRows": raw_count, "acceptedRows": len(rows),
                      "rejectedRows": len(rejected), "rejectedExamples": rejected[:10],
                      "provider": "EODData INDEX:NDTH; EOD only"}}

def fetch_history(symbol, now):
    if symbol == "NDTH":
        return parse_ndth(download(NDTH_URL), now)
    if symbol == "VIX":
        return parse_vix(download(VIX_URL), now)
    return daily_yahoo(yahoo(SYMBOLS[symbol], "1d", "10y"), now, symbol)


def collect(path=DEST, force=False):
    now = dt.datetime.now(UTC)
    data = json.loads(path.read_text(encoding="utf-8"))
    assets = data["assets"]
    jobs = {}
    errors = []
    warnings = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for symbol, asset in assets.items():
            last = asset.get("historyFetchedAt")
            due = force or not last or (now - dt.datetime.fromisoformat(last)).total_seconds() >= 21600
            if due:
                jobs[pool.submit(fetch_history, symbol, now)] = (symbol, "history")
            if symbol in SYMBOLS:
                jobs[pool.submit(lambda s=symbol: quote_yahoo(yahoo(SYMBOLS[s], "5m", "5d"), now))] = (symbol, "quote")
        for future in concurrent.futures.as_completed(jobs):
            symbol, kind = jobs[future]
            asset = assets[symbol]
            asset[kind + "AttemptAt"] = iso(now)
            try:
                result_payload = future.result()
                if kind == "history":
                    if not isinstance(result_payload, dict) or "rows" not in result_payload:
                        raise ValueError("History response missing rows/audit envelope")
                    result = result_payload["rows"]
                    audit = result_payload.get("audit", {})
                    if not result:
                        raise ValueError("Empty history rejected")
                    previous = asset.get("rows", [])
                    previous_first = asset.get("firstDate") or (previous[0]["date"] if previous else "")
                    previous_last = asset.get("lastDate") or (previous[-1]["date"] if previous else "")
                    if symbol == "NDTH":
                        # NDTH page is incremental; merge first, then check archive coverage.
                        merged = {r["date"]: r for r in previous}
                        merged.update({r["date"]: r for r in result})
                        result = sorted(merged.values(), key=lambda r: r["date"])
                    if previous and (result[-1]["date"] < previous_last or result[0]["date"] > previous_first):
                        raise ValueError("Provider history regressed or start moved forward; previous data retained")
                    asset["rows"] = result
                    audit["archiveRows"] = len(result)
                    asset["historyAudit"] = audit
                    asset.update(firstDate=result[0]["date"], lastDate=result[-1]["date"],
                                 retrievedAt=iso(now), historyFetchedAt=iso(now),
                                 status="partial" if audit.get("rejectedRows", 0) else "ready")
                    asset["dataThroughAt"] = coverage_time(result[-1]["date"], now)
                    if audit.get("rejectedRows", 0):
                        warnings.append(symbol + ": rejected " + str(audit["rejectedRows"]) + " invalid source rows; valid rows retained")
                    if audit.get("emptyNonTradingRows", 0):
                        asset["historyAudit"]["emptyNonTradingNote"] = "All-NULL weekend placeholders excluded; not counted as missing trading sessions."
                    if audit.get("knownMarketHolidayRows", 0):
                        asset["historyAudit"]["knownMarketHolidayNote"] = "Known US market holiday placeholders excluded from missing-session count."
                    if symbol == "NDTH":
                        asset["latestQuote"] = {"price": result[-1]["close"], "asOf": None,
                                                "sessionDate": result[-1]["date"], "mode": "EOD",
                                                "source": asset["source"], "liveVerified": False}
                else:
                    asset["latestQuote"] = result_payload
                asset[kind + "FetchStatus"] = "OK"
                asset.pop(kind + "Error", None)
            except Exception as exc:
                asset[kind + "FetchStatus"] = "ERROR"
                asset[kind + "Error"] = str(exc)[:300]
                errors.append(symbol + "/" + kind + ": " + str(exc))
                # Preserve prior rows and timestamps on every failed refresh.

    checksum_manifest = {}
    for symbol, asset in assets.items():
        if symbol in FUTURES:
            asset["allowNegativePrices"] = True
        digest = rows_sha256(asset.get("rows", []))
        asset["rowsSha256"] = digest
        checksum_manifest[symbol] = digest
    data["checksumManifest"] = checksum_manifest
    data["sourceCommit"] = os.environ.get("GITHUB_SHA")
    data["candidateBranch"] = os.environ.get("GITHUB_REF_NAME")
    data.update(schemaVersion=3, generatedAt=iso(now), asOf=iso(now), updateMode="github-polling",
                pollMinutes=15, health="degraded" if (errors or warnings) else "ok",
                errors=errors, warnings=warnings,
                eodCutoff=max((a.get("lastDate") or "") for a in assets.values()),
                notes=[
                    "R103 candidate only; no live trading or broker order path.",
                    "EOD OHLC remains separate from timestamped quotes.",
                    "Yahoo stock OHLC is provider split-adjusted; adj_close is retained separately for dividend-adjusted comparison.",
                    "Yahoo futures =F series are candidate continuous-provider histories; exact TradingView 1! rollover/back-adjustment is NOT VERIFIED.",
                    "VIX uses official Cboe daily CSV. NDTH is the actual Nasdaq 100 Stocks Above 200-Day Average series, EOD only.",
                    "Failed refreshes preserve previous data and original timestamps.",
                ])
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp.replace(path)
    for symbol, asset in assets.items():
        quote = asset.get("latestQuote")
        if not isinstance(quote, dict):
            quote = {}
        print(symbol, "EOD", asset.get("lastDate"), "rows", len(asset.get("rows", [])),
              "quote", quote.get("price"), "history", asset.get("historyFetchStatus"),
              "quote_status", asset.get("quoteFetchStatus"), "mapping", asset.get("mappingStatus"))
    for error in errors:
        print("SOURCE ERROR:", error)
    for warning in warnings:
        print("SOURCE WARNING:", warning)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--force-history", action="store_true")
    args = parser.parse_args()
    collect(force=args.force_history)
