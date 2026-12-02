#!/usr/bin/env python3
"""Read-only KIS overseas-stock daily market-data collector.

This module only requests public market quotations. It contains no order,
account, balance, or trading endpoints. Credentials are read from environment
variables and are never written to disk.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

API_BASE = "https://openapi.koreainvestment.com:9443"
TOKEN_PATH = "/oauth2/tokenP"
DAILY_PRICE_PATH = "/uapi/overseas-price/v1/quotations/dailyprice"
DAILY_PRICE_TR_ID = "HHDFS76240000"
UPSTREAM_REPOSITORY = "https://github.com/koreainvestment/open-trading-api"
OUTPUT_COLUMNS = (
    "date",
    "exchange",
    "symbol",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "turnover",
    "adjusted_price_requested",
)


class KISError(RuntimeError):
    """Raised when KIS authentication, response, or data validation fails."""


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Date must use YYYY-MM-DD") from exc


def _decimal(value: Any, field: str) -> Decimal:
    try:
        result = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, AttributeError) as exc:
        raise KISError(f"Missing or invalid KIS field: {field}") from exc
    if not result.is_finite():
        raise KISError(f"Non-finite KIS field: {field}")
    return result


def _format_decimal(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def normalize_output_row(
    raw: dict[str, Any],
    exchange: str,
    symbol: str,
    adjusted_price_requested: bool,
) -> dict[str, str]:
    """Convert one KIS dailyprice output2 row to a stable, auditable schema."""
    raw_date = str(raw.get("xymd", "")).strip()
    if not re.fullmatch(r"\d{8}", raw_date):
        raise KISError("KIS row has no valid xymd trading date")
    try:
        trading_date = datetime.strptime(raw_date, "%Y%m%d").date()
    except ValueError as exc:
        raise KISError(f"Invalid KIS trading date: {raw_date}") from exc

    opening = _decimal(raw.get("open"), "open")
    high = _decimal(raw.get("high"), "high")
    low = _decimal(raw.get("low"), "low")
    close = _decimal(raw.get("clos"), "clos")
    volume = _decimal(raw.get("tvol"), "tvol")
    turnover = _decimal(raw.get("tamt", "0"), "tamt")

    if (
        min(opening, high, low, close) <= 0
        or low > min(opening, close)
        or high < max(opening, close)
        or low > high
        or volume < 0
        or turnover < 0
    ):
        raise KISError(f"Invalid KIS OHLCV relationship on {trading_date}")

    return {
        "date": trading_date.isoformat(),
        "exchange": exchange,
        "symbol": symbol,
        "open": _format_decimal(opening),
        "high": _format_decimal(high),
        "low": _format_decimal(low),
        "close": _format_decimal(close),
        "volume": _format_decimal(volume),
        "turnover": _format_decimal(turnover),
        "adjusted_price_requested": "true" if adjusted_price_requested else "false",
    }


def validate_and_sort_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Reject conflicting duplicate dates; return unique rows in date order."""
    by_date: dict[str, dict[str, str]] = {}
    for row in rows:
        key = row["date"]
        previous = by_date.get(key)
        if previous is not None and previous != row:
            raise KISError(f"Conflicting duplicate KIS row for {key}")
        by_date[key] = row
    result = [by_date[key] for key in sorted(by_date)]
    if not result:
        raise KISError("KIS returned no daily price rows in the requested range")
    return result


def _request_json(
    url: str,
    method: str,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=30) as response:
            parsed = json.loads(response.read().decode("utf-8"))
            return parsed, response.headers
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        raise KISError(f"KIS HTTP {exc.code}: {detail}") from exc
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        raise KISError(f"KIS network/response error: {exc}") from exc


def issue_access_token(app_key: str, app_secret: str) -> str:
    if not app_key or not app_secret:
        raise KISError("Set KIS_APP_KEY and KIS_APP_SECRET environment variables")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "text/plain",
        "charset": "UTF-8",
        "User-Agent": "radar-pisau-jatuh-kis-readonly/0.1",
    }
    response, _ = _request_json(
        API_BASE + TOKEN_PATH,
        "POST",
        headers,
        {"grant_type": "client_credentials", "appkey": app_key, "appsecret": app_secret},
    )
    token = response.get("access_token")
    if not token:
        raise KISError(
            f"KIS token request failed: {response.get('msg_cd', '')} "
            f"{response.get('msg1', 'no access_token')}"
        )
    return str(token)


def fetch_daily_page(
    token: str,
    app_key: str,
    app_secret: str,
    exchange: str,
    symbol: str,
    as_of: date,
    adjusted_price: bool,
    continuation: str = "",
) -> tuple[list[dict[str, Any]], str]:
    params = {
        "AUTH": "",
        "EXCD": exchange,
        "SYMB": symbol,
        "GUBN": "0",  # daily
        "BYMD": as_of.strftime("%Y%m%d"),
        "MODP": "1" if adjusted_price else "0",
    }
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "Accept": "text/plain",
        "charset": "UTF-8",
        "User-Agent": "radar-pisau-jatuh-kis-readonly/0.1",
        "authorization": f"Bearer {token}",
        "appkey": app_key,
        "appsecret": app_secret,
        "tr_id": DAILY_PRICE_TR_ID,
        "tr_cont": continuation,
        "custtype": "P",
    }
    response, response_headers = _request_json(
        API_BASE + DAILY_PRICE_PATH + "?" + urlencode(params),
        "GET",
        headers,
    )
    if str(response.get("rt_cd", "")) != "0":
        raise KISError(
            f"KIS dailyprice failed: {response.get('msg_cd', '')} "
            f"{response.get('msg1', 'unknown API error')}"
        )
    output = response.get("output2")
    if isinstance(output, dict):
        output = [output]
    if not isinstance(output, list):
        raise KISError("KIS dailyprice response is missing output2 rows")
    next_page = str(response_headers.get("tr_cont", "")).strip().upper()
    return output, next_page


def collect_daily_prices(
    symbol: str,
    exchange: str,
    start_date: date,
    end_date: date,
    max_pages: int = 10,
    adjusted_price: bool = True,
    request_delay: float = 0.25,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    if start_date > end_date:
        raise KISError("start-date must be on or before end-date")
    if max_pages < 1:
        raise KISError("max-pages must be at least 1")
    if not re.fullmatch(r"[A-Z0-9.]{1,16}", symbol):
        raise KISError("Invalid symbol format")
    if exchange not in {"NAS", "NYS", "AMS"}:
        raise KISError("Exchange must be NAS, NYS, or AMS")

    app_key = os.environ.get("KIS_APP_KEY", "").strip()
    app_secret = os.environ.get("KIS_APP_SECRET", "").strip()
    token = issue_access_token(app_key, app_secret)

    raw_rows: list[dict[str, Any]] = []
    continuation = ""
    reached_start = False
    pages_used = 0

    for page_number in range(1, max_pages + 1):
        page, next_page = fetch_daily_page(
            token=token,
            app_key=app_key,
            app_secret=app_secret,
            exchange=exchange,
            symbol=symbol,
            as_of=end_date,
            adjusted_price=adjusted_price,
            continuation=continuation,
        )
        pages_used = page_number
        raw_rows.extend(page)
        page_dates = [
            datetime.strptime(str(item.get("xymd", "")), "%Y%m%d").date()
            for item in page
            if re.fullmatch(r"\d{8}", str(item.get("xymd", "")))
        ]
        if page_dates and min(page_dates) <= start_date:
            reached_start = True
            break
        if next_page not in {"M", "F"}:
            break
        continuation = "N"
        if request_delay:
            time.sleep(request_delay)

    normalized = [
        normalize_output_row(item, exchange, symbol, adjusted_price)
        for item in raw_rows
    ]
    normalized = [
        row for row in normalized
        if start_date.isoformat() <= row["date"] <= end_date.isoformat()
    ]
    normalized = validate_and_sort_rows(normalized)

    complete = reached_start
    metadata = {
        "provider": "Korea Investment & Securities Open API",
        "upstream_repository": UPSTREAM_REPOSITORY,
        "endpoint": DAILY_PRICE_PATH,
        "transaction_id": DAILY_PRICE_TR_ID,
        "symbol": symbol,
        "exchange": exchange,
        "interval": "1D",
        "requested_start_date": start_date.isoformat(),
        "requested_end_date": end_date.isoformat(),
        "coverage_start_date": normalized[0]["date"],
        "coverage_end_date": normalized[-1]["date"],
        "row_count": len(normalized),
        "pages_used": pages_used,
        "max_pages": max_pages,
        "complete_for_requested_start": complete,
        "adjusted_price_requested": adjusted_price,
        "adjustment_note": (
            "MODP=1 requested. Do not assume this equals total-return/dividend "
            "adjustment or another vendor's adjustment basis without verification."
            if adjusted_price else
            "MODP=0 requested; prices may be unadjusted."
        ),
        "timestamp_granularity": (
            "Exchange trading date only. This endpoint does not provide native "
            "intraday time/time_close for validating 4D-96D candle boundaries."
        ),
        "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "PROVISIONAL",
    }
    return normalized, metadata


def write_new_archive(
    output_path: Path,
    rows: list[dict[str, str]],
    metadata: dict[str, Any],
    overwrite: bool = False,
) -> tuple[Path, Path]:
    output_path = output_path.expanduser().resolve()
    metadata_path = output_path.with_suffix(".meta.json")
    if not overwrite and (output_path.exists() or metadata_path.exists()):
        raise KISError(
            f"Refusing to overwrite existing archive: {output_path}; "
            "choose a new path or pass --overwrite explicitly"
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    csv_tmp = output_path.with_name(output_path.name + ".tmp")
    meta_tmp = metadata_path.with_name(metadata_path.name + ".tmp")
    try:
        with csv_tmp.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        with meta_tmp.open("w", encoding="utf-8") as handle:
            json.dump(metadata, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        csv_tmp.replace(output_path)
        meta_tmp.replace(metadata_path)
    finally:
        for temporary in (csv_tmp, meta_tmp):
            if temporary.exists():
                temporary.unlink()
    return output_path, metadata_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect KIS overseas-stock daily OHLCV data (read-only)."
    )
    parser.add_argument("--symbol", default="TQQQ")
    parser.add_argument("--exchange", choices=("NAS", "NYS", "AMS"), default="NAS")
    parser.add_argument("--start-date", required=True, type=parse_date)
    parser.add_argument("--end-date", type=parse_date, default=date.today())
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--request-delay", type=float, default=0.25)
    parser.add_argument("--unadjusted", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="New archive path; existing files are protected unless --overwrite is set.",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--allow-partial",
        action="store_true",
        help="Save a clearly marked partial range if KIS pagination does not reach start-date.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        rows, metadata = collect_daily_prices(
            symbol=args.symbol.upper(),
            exchange=args.exchange,
            start_date=args.start_date,
            end_date=args.end_date,
            max_pages=args.max_pages,
            adjusted_price=not args.unadjusted,
            request_delay=args.request_delay,
        )
        if not metadata["complete_for_requested_start"] and not args.allow_partial:
            raise KISError(
                "KIS pagination did not reach the requested start date. "
                "Increase --max-pages or use --allow-partial; no archive was written."
            )
        if not metadata["complete_for_requested_start"]:
            metadata["status"] = "PROVISIONAL_PARTIAL"
        csv_path, meta_path = write_new_archive(
            args.output or (Path("data/kis") / f"{args.symbol.upper()}_daily.csv"),
            rows, metadata, overwrite=args.overwrite
        )
        print(json.dumps({
            "status": metadata["status"],
            "rows": len(rows),
            "coverage": f"{metadata['coverage_start_date']}..{metadata['coverage_end_date']}",
            "csv": str(csv_path),
            "metadata": str(meta_path),
        }, ensure_ascii=False, indent=2))
        return 0
    except (KISError, OSError, ValueError) as exc:
        print(f"KIS read-only collector error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
