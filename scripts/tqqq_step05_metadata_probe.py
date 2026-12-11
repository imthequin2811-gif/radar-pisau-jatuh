#!/usr/bin/env python3
"""TQQQ STEP05 metadata-only receipt probe; standard library only; no market data."""
from __future__ import annotations

import hashlib
import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("tqqq-step05-artifacts")
OUT.mkdir(parents=True, exist_ok=True)

OKX_BASE = "https://www.okx.com/api/v5/public/instruments"
BYBIT_BASE = "https://api.bybit.com/v5/market/instruments-info"
BACKED_BASE = "https://api.backed.fi/api/v2"
USER_AGENT = "TQQQ-STEP05-read-only-metadata-probe/1.0"
SAFE_RESPONSE_HEADERS = {
    "date", "content-type", "cache-control", "age", "etag",
    "last-modified", "retry-after", "content-length", "server",
    "x-request-id", "cf-ray"
}
FORBIDDEN_MARKET_PATH_PARTS = (
    "/ticker", "/candles", "/kline", "/orderbook", "/trades",
    "/quotes", "/price-data", "/market-data"
)

CHAIN_CANDIDATES = [
    {"index": 0, "network": "Ethereum Mainnet", "chain_id": "1", "standard": "ERC-20 proxy", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "Etherscan"},
    {"index": 1, "network": "BNB Smart Chain", "chain_id": "56", "standard": "BEP-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "BscScan"},
    {"index": 2, "network": "Arbitrum One", "chain_id": "42161", "standard": "ERC-20 proxy", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "Arbiscan"},
    {"index": 3, "network": "Solana Mainnet", "chain_id": "mainnet-beta", "standard": "SPL Token-2022", "address": "XsjQP3iMAaQ3kQScQKthQpx9ALRbjKAjQtHg6TFomoc", "explorer": "Solscan"},
    {"index": 4, "network": "TRON Mainnet", "chain_id": "TRON-mainnet", "standard": "TRC-20", "address": "TQzRNTjWkmnL1Lup6fNzSdTaGQuc3ZYk1K", "explorer": "TronScan"},
    {"index": 5, "network": "TON Mainnet", "chain_id": "TON-mainnet", "standard": "Jetton candidate", "address": "EQChEtBTqYzP3_VEAd-RGkxtnFHvZ-KPJVEBWdukdmweJOtX", "explorer": "TON Explorer"},
    {"index": 6, "network": "Mantle", "chain_id": "5000", "standard": "ERC-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "Mantle Explorer"},
    {"index": 7, "network": "HyperEVM", "chain_id": "999", "standard": "ERC-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "HyperEVMScan"},
    {"index": 8, "network": "Ink", "chain_id": "57073", "standard": "ERC-20 proxy", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "Ink Blockscout"},
    {"index": 9, "network": "X Layer", "chain_id": "196", "standard": "ERC-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "OKLink"},
    {"index": 10, "network": "Optimism", "chain_id": "10", "standard": "ERC-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "Optimism Etherscan"},
    {"index": 11, "network": "Monad", "chain_id": "143", "standard": "ERC-20", "address": "0xfDDDb57878eF9D6f681Ec4381DCB626b9E69AC86", "explorer": "MonadScan"},
]

ENDPOINT_PLAN = [
    {"name": "okx_spot_xtqqq_exact", "base": OKX_BASE, "params": {"instType": "SPOT", "instId": "XTQQQ-USDT"}, "scope": "exact OKX Spot instrument metadata"},
    {"name": "okx_spot_all_instruments", "base": OKX_BASE, "params": {"instType": "SPOT"}, "scope": "complete OKX Spot instrument list; conditional fallback only"},
    {"name": "bybit_spot_instruments", "base": BYBIT_BASE, "params": {"category": "spot"}, "scope": "complete Bybit Spot instrument list; no limit or cursor"},
    {"name": "backed_asset_tqqqx", "url": BACKED_BASE + "/public/assets/TQQQx", "scope": "Backed TQQQx asset metadata"},
    {"name": "backed_multiplier_current", "url": BACKED_BASE + "/public/assets/TQQQx/multiplier", "scope": "Backed current multiplier"},
    {"name": "backed_multiplier_history", "url": BACKED_BASE + "/public/assets/TQQQx/multiplier/history", "scope": "Backed multiplier history"},
    {"name": "backed_corporate_actions_history", "url": BACKED_BASE + "/public/corporate-actions/history", "scope": "Backed corporate action history; local TQQQx filter only"},
    {"name": "backed_corporate_actions_upcoming", "url": BACKED_BASE + "/public/corporate-actions/upcoming", "scope": "Backed upcoming corporate actions; local TQQQx filter only"},
    {"name": "backed_proof_of_reserves_tqqqx", "url": BACKED_BASE + "/public/proof-of-reserves/TQQQx", "scope": "Backed TQQQx proof of reserves"},
]

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def write_json(name, obj):
    path = OUT / name
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return path

def sha256_hex(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()

def build_url(base: str, params: dict | None = None) -> str:
    if not params:
        return base
    return base + "?" + urllib.parse.urlencode(params)

def safe_headers(headers):
    result = {}
    if headers is None:
        return result
    for key, value in headers.items():
        lower = str(key).lower()
        if lower in SAFE_RESPONSE_HEADERS:
            result[lower] = str(value)
    return result

def provider_time_fields(value, prefix="$"):
    found = {}
    wanted = {
        "date", "timestamp", "updatedat", "updated_at", "lastupdated",
        "last_updated", "effectivetime", "effective_time", "asof", "as_of",
        "createdat", "created_at", "providertimestamp", "provider_timestamp",
        "multiplierupdatedat", "multiplier_updated_at"
    }
    def walk(node, path):
        if isinstance(node, dict):
            for key, child in node.items():
                normalized = str(key).replace("-", "").lower()
                if normalized in wanted:
                    found[path + "." + str(key)] = child
                walk(child, path + "." + str(key))
        elif isinstance(node, list):
            for index, child in enumerate(node[:100]):
                walk(child, path + "[" + str(index) + "]")
    walk(value, prefix)
    return found

def raw_get(name: str, base_url: str, params: dict | None = None):
    url = build_url(base_url, params)
    request_started = utc_now()
    request_headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    request = urllib.request.Request(url, headers=request_headers, method="GET")
    status = None
    response_headers = {}
    raw = None
    final_url = url
    error = None
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read()
            status = response.status
            response_headers = safe_headers(response.headers)
            final_url = response.geturl()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
        response_headers = safe_headers(exc.headers)
        final_url = exc.geturl()
        error = "HTTPError: " + str(exc)
    except Exception as exc:
        error = type(exc).__name__ + ": " + str(exc)

    completed = utc_now()
    raw_file = None
    raw_bytes = None
    raw_hash = None
    projection_file = None
    parse_status = "NOT_AVAILABLE"
    parsed = None

    if raw is not None:
        raw_file = name + ".raw.bin"
        (OUT / raw_file).write_bytes(raw)
        raw_bytes = len(raw)
        raw_hash = sha256_hex(raw)
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
            parse_status = "PASS"
            projection_file = name + ".projection.json"
            write_json(projection_file, parsed)
        except Exception as exc:
            parse_status = "FAIL:" + type(exc).__name__ + ":" + str(exc)

    if status is None:
        transport_status = "BLOCKED"
    elif 200 <= status < 300:
        transport_status = "PASS"
    else:
        transport_status = "HTTP_ERROR"

    evidence = {
        "evidence_id": "TQQQ-STEP05-" + name.upper(),
        "method": "GET",
        "url": url,
        "final_url": final_url,
        "request_started_at_utc": request_started,
        "response_completed_at_utc": completed,
        "receipt_time_utc": completed,
        "request_headers": request_headers,
        "http_status": status,
        "response_headers": response_headers,
        "transport_status": transport_status,
        "raw_file": raw_file,
        "raw_bytes": raw_bytes,
        "raw_sha256": raw_hash,
        "projection_file": projection_file,
        "json_parse": parse_status,
        "error": error,
        "provider_timestamp_fields": provider_time_fields(parsed) if parsed is not None else {},
        "evidence_class": "BYTE_EXACT_RAW_HTTP_RESPONSE" if raw is not None else "NO_RAW_RESPONSE",
        "provider_outage_inferred": False
    }
    write_json(name + ".receipt.json", evidence)
    return {"evidence": evidence, "json": parsed}

def okx_items(result):
    payload = result.get("json") if result else None
    if not isinstance(payload, dict):
        return []
    data = payload.get("data")
    return data if isinstance(data, list) else []

def okx_exact_match(rows):
    return [
        row for row in rows
        if isinstance(row, dict)
        and row.get("instType") == "SPOT"
        and row.get("instId") == "XTQQQ-USDT"
    ]

def bybit_result_list(result):
    payload = result.get("json") if result else None
    if not isinstance(payload, dict):
        return []
    inner = payload.get("result")
    if not isinstance(inner, dict):
        return []
    rows = inner.get("list")
    return rows if isinstance(rows, list) else []

def bybit_matches(rows):
    matches = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        base = str(row.get("baseCoin") or "").upper()
        symbol = str(row.get("symbol") or "").upper()
        if base == "TQQQX" or symbol.startswith("TQQQX"):
            matches.append({
                "symbol": row.get("symbol"),
                "symbolId": row.get("symbolId"),
                "baseCoin": row.get("baseCoin"),
                "quoteCoin": row.get("quoteCoin"),
                "symbolType": row.get("symbolType"),
                "xstockMultiplier": row.get("xstockMultiplier"),
                "status": row.get("status")
            })
    return matches

def bybit_complete(payload):
    if not isinstance(payload, dict) or payload.get("retCode") != 0:
        return False
    result = payload.get("result")
    if not isinstance(result, dict) or not isinstance(result.get("list"), list):
        return False
    cursor = result.get("nextPageCursor")
    return cursor in (None, "")

def find_tqqqx_rows(value):
    matches = []
    def walk(node, path="$"):
        if isinstance(node, dict):
            symbol_values = [
                str(node.get(k, "")).upper()
                for k in ("symbol", "asset", "assetSymbol", "underlyingSymbol", "tokenSymbol", "ticker")
            ]
            if any(x in ("TQQQX", "TQQQXSTOCK", "TQQQX") for x in symbol_values):
                matches.append({"path": path, "record": node})
            for key, child in node.items():
                walk(child, path + "." + str(key))
        elif isinstance(node, list):
            for index, child in enumerate(node[:10000]):
                walk(child, path + "[" + str(index) + "]")
    walk(value)
    return matches

def chain_dispositions():
    return [
        {
            **row,
            "request_attempted": False,
            "raw_receipt": None,
            "http_status": None,
            "raw_sha256": None,
            "status": "CONDITIONAL_NO_AUTHORIZED_EXPLORER_GET_SPEC_OR_KEY",
            "reason": "Metadata-only explorer transport/schema or already-authorized key is not present in this scoped run; no credentials invented and no deployment promoted."
        }
        for row in CHAIN_CANDIDATES
    ]

def endpoint_is_market_data(url):
    path = urllib.parse.urlparse(url).path.lower()
    return any(part in path for part in FORBIDDEN_MARKET_PATH_PARTS)

def main():
    started = utc_now()
    results = {}

    # OKX exact instrument request; full Spot list is requested only after a valid empty exact response.
    okx_exact = raw_get("okx_spot_xtqqq_exact", OKX_BASE, {"instType": "SPOT", "instId": "XTQQQ-USDT"})
    results["okx_spot_xtqqq_exact"] = okx_exact
    okx_matches_found = okx_exact_match(okx_items(okx_exact))
    if (
        okx_exact["evidence"]["transport_status"] == "PASS"
        and isinstance(okx_exact.get("json"), dict)
        and okx_exact["json"].get("code") == "0"
        and not okx_matches_found
    ):
        okx_all = raw_get("okx_spot_all_instruments", OKX_BASE, {"instType": "SPOT"})
        results["okx_spot_all_instruments"] = okx_all
        okx_matches_found = okx_exact_match(okx_items(okx_all))

    # Bybit Spot: request complete current list; do not send limit or cursor.
    bybit = raw_get("bybit_spot_instruments", BYBIT_BASE, {"category": "spot"})
    results["bybit_spot_instruments"] = bybit
    bybit_rows = bybit_result_list(bybit)
    bybit_match_rows = bybit_matches(bybit_rows)
    bybit_is_complete = bybit_complete(bybit.get("json"))

    # Backed xStocks API v2 public metadata endpoints. No API key or account-specific endpoint.
    for endpoint in ENDPOINT_PLAN:
        if endpoint["name"].startswith("backed_"):
            results[endpoint["name"]] = raw_get(endpoint["name"], endpoint["url"])

    backed_action_projection = {}
    for name in ("backed_corporate_actions_history", "backed_corporate_actions_upcoming"):
        payload = results[name].get("json")
        backed_action_projection[name] = find_tqqqx_rows(payload) if payload is not None else []

    # Explicit chain dispositions: no explorer API key, schema or raw response is fabricated.
    chains = chain_dispositions()
    write_json("CHAIN_EXPLORER_DISPOSITIONS.json", {
        "source": "TQQQ_CHAIN_RECONCILIATION_R02.csv",
        "candidate_count": len(chains),
        "rows": chains,
        "deployment_count_conflict": "12_VS_11_UNRESOLVED",
        "status": "CONDITIONAL; NO_CHAIN_DEPLOYMENT_PROMOTED"
    })
    write_json("BACKED_CORPORATE_ACTIONS_TQQQX_FILTER.json", backed_action_projection)

    all_urls = [build_url(e["base"], e.get("params")) if "base" in e else e["url"] for e in ENDPOINT_PLAN]
    forbidden = [url for url in all_urls if endpoint_is_market_data(url)]
    raw_receipts = sum(1 for value in results.values() if value["evidence"].get("raw_sha256"))
    passed_http = sum(1 for value in results.values() if value["evidence"].get("transport_status") == "PASS")
    http_errors = sum(1 for value in results.values() if value["evidence"].get("transport_status") == "HTTP_ERROR")
    blocked = sum(1 for value in results.values() if value["evidence"].get("transport_status") == "BLOCKED")

    okx_exact_evidence = results["okx_spot_xtqqq_exact"]["evidence"]
    if okx_matches_found:
        okx_status = "PASS_EXACT_SPOT_INSTRUMENT_FOUND"
    elif okx_exact_evidence["transport_status"] == "PASS":
        okx_status = "VERIFIED_NOT_FOUND_IN_COMPLETE_SPOT_LIST" if "okx_spot_all_instruments" in results else "UNKNOWN_EXACT_EMPTY_WITHOUT_FULL_LIST"
    else:
        okx_status = "BLOCKED_NO_VALID_CURRENT_RECEIPT"

    if bybit_match_rows:
        bybit_status = "PASS_TQQQX_SPOT_INSTRUMENT_FOUND"
    elif bybit_is_complete:
        bybit_status = "VERIFIED_NOT_LISTED_AT_RECEIPT_TIME"
    else:
        bybit_status = "BLOCKED_OR_INCOMPLETE_CURRENT_SPOT_LIST"

    summary = {
        "probe_id": "TQQQ_STEP05_GITHUB_ACTIONS_METADATA_RECEIPT_PROBE_R01",
        "started_at_utc": started,
        "completed_at_utc": utc_now(),
        "environment": {
            "runner_os": os.getenv("RUNNER_OS"),
            "github_run_id": os.getenv("GITHUB_RUN_ID"),
            "github_sha": os.getenv("GITHUB_SHA"),
            "github_ref": os.getenv("GITHUB_REF")
        },
        "scope": "READ_ONLY_METADATA_ONLY_NO_MARKET_DATA_NO_PRODUCTION",
        "provider_requests": len(results),
        "raw_response_receipts": raw_receipts,
        "http_2xx": passed_http,
        "http_errors": http_errors,
        "transport_blocked": blocked,
        "okx_status": okx_status,
        "okx_matches": okx_matches_found,
        "bybit_status": bybit_status,
        "bybit_complete_spot_list": bybit_is_complete,
        "bybit_matches": bybit_match_rows,
        "backed_endpoint_statuses": {
            name: value["evidence"]["transport_status"]
            for name, value in results.items() if name.startswith("backed_")
        },
        "backed_corporate_actions_tqqqx_matches": {
            name: len(rows) for name, rows in backed_action_projection.items()
        },
        "chain_candidates": len(chains),
        "chain_status": "CONDITIONAL_NO_AUTHORIZED_EXPLORER_GET_SPEC_OR_KEY",
        "chain_deployment_count_conflict": "12_VS_11_UNRESOLVED",
        "market_data_endpoint_calls": 0,
        "forbidden_market_data_urls": forbidden,
        "provider_outage_inferred": False,
        "actual_rwa_id": None,
        "actual_rwa_id_status": "NULL_UNCHANGED",
        "bybit_coingecko_lineage": "SINGLE_LINEAGE",
        "canonical_MI_write": False,
        "Radar_write": False,
        "production_activated": False,
        "production_eligibility": "BLOCKED",
        "decision": "RAW_METADATA_RECEIPTS_CAPTURED_WHERE_AVAILABLE; KEEP_UNVERIFIED_FIELDS_BLOCKED"
    }
    write_json("SUMMARY.json", summary)
    write_json("ENDPOINT_RECEIPT_INDEX.json", {
        name: value["evidence"] for name, value in results.items()
    })
    print(json.dumps({
        "okx_status": okx_status,
        "bybit_status": bybit_status,
        "backed": summary["backed_endpoint_statuses"],
        "raw_response_receipts": raw_receipts,
        "market_data_endpoint_calls": 0,
        "chain_status": summary["chain_status"],
        "production_eligibility": "BLOCKED"
    }, indent=2))

if __name__ == "__main__":
    main()
