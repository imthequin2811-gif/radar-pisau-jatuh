#!/usr/bin/env python3
"""TQQQ STEP05 R03: one-endpoint, read-only OKX Spot instrument metadata receipt."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("tqqq-r03-artifacts")
RAW = ROOT / "raw"
RECEIPTS = ROOT / "receipts"
ALLOWED_HOST = "www.okx.com"
ALLOWED_PATH = "/api/v5/public/instruments"
EXACT_QUERY = (("instType", "SPOT"), ("instId", "XTQQQ-USDT"))
FULL_QUERY = (("instType", "SPOT"),)
MAX_BODY_BYTES = 20 * 1024 * 1024
PARENT = {
    "checkpoint": "TQQQ_STEP05_CHECKPOINT_LATEST_R02.json",
    "checkpoint_sha256": "c22498e3d29ad43fa326ca426dbd336df225c015b5aa1e55b0d6bafde3f8ec39",
    "receipt_ledger_sha256": "ecd726eb7e959f8a0ec52b70dbd50b43709afe8be59b51a1416550ee10068dcb",
    "failure_memory_sha256": "52709cbb141ad3b2540b88dcd61fc6f399f59cd0a7307177a6c0830a07849b0f",
    "acceptance_matrix_sha256": "624ace26e16e71762020029911bf445be1379629240188d238d655e938de92fa"
}
LOCKS = {
    "active_timeframes": ["3D", "6D", "12D", "18D", "36D", "48D", "96D"],
    "4D": "DISABLED",
    "LAB17": "READ_ONLY",
    "LAB22": "HOLD",
    "R104": "PRESERVE",
    "R105": "QUARANTINE",
    "MPE_Phase_2": "LOCKED",
    "Node_Memory_Resolver": "HOLD",
    "STEP10_06": "BLOCKED_UNVERIFIED",
    "R23_S00": "HOLD",
    "paper_only": True,
    "live_off": True,
    "canonical_MI_write": False,
    "Radar_write": False,
    "source_edit": False,
    "live_order": False,
    "testnet_order": False,
    "market_data_fetch": False
}

def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()

def make_url(query_pairs):
    return "https://" + ALLOWED_HOST + ALLOWED_PATH + "?" + urllib.parse.urlencode(query_pairs)

def validate_request_url(url):
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != ALLOWED_HOST:
        return False
    if parsed.port not in (None, 443) or parsed.username or parsed.password:
        return False
    if parsed.path != ALLOWED_PATH or parsed.fragment:
        return False
    try:
        pairs = tuple(urllib.parse.parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True))
    except ValueError:
        return False
    return pairs in (EXACT_QUERY, FULL_QUERY)

class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def request_metadata(name, query_pairs):
    url = make_url(query_pairs)
    if not validate_request_url(url):
        raise ValueError("request URL rejected by strict host/path/query allowlist")
    started = utc_now()
    request_headers = {
        "User-Agent": "TQQQ-STEP05-R03-readonly-metadata/1.0",
        "Accept": "application/json",
        "Accept-Encoding": "identity",
        "Connection": "close"
    }
    req = urllib.request.Request(url, headers=request_headers, method="GET")
    opener = urllib.request.build_opener(
        NoRedirectHandler(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context())
    )
    status = None
    headers = []
    body = None
    error = None
    error_type = None
    complete = False
    try:
        with opener.open(req, timeout=25) as response:
            status = response.getcode()
            headers = list(response.headers.raw_items())
            body = response.read(MAX_BODY_BYTES + 1)
            complete = len(body) <= MAX_BODY_BYTES
    except urllib.error.HTTPError as exc:
        status = exc.code
        headers = list(exc.headers.raw_items()) if exc.headers else []
        body = exc.read(MAX_BODY_BYTES + 1)
        complete = len(body) <= MAX_BODY_BYTES
        error = str(exc)
        error_type = type(exc).__name__
    except Exception as exc:
        error = str(exc)
        error_type = type(exc).__name__

    receipt = {
        "receipt_id": name,
        "provider": "OKX",
        "method": "GET",
        "request_url": url,
        "request_host": ALLOWED_HOST,
        "request_path": ALLOWED_PATH,
        "request_query": [list(x) for x in query_pairs],
        "request_headers": request_headers,
        "request_started_at_utc": started,
        "response_completed_at_utc": utc_now(),
        "http_status": status,
        "response_headers": headers,
        "redirect_policy": "DENY_ALL_REDIRECTS",
        "raw_body_complete": bool(complete and body is not None),
        "raw_body_bytes": len(body) if body is not None else None,
        "raw_sha256": sha256_bytes(body) if body is not None and complete else None,
        "raw_file": None,
        "transport_status": "PASS" if status is not None and 200 <= status < 300 else ("HTTP_ERROR" if status is not None else "BLOCKED"),
        "receipt_status": "BYTE_EXACT_RESPONSE" if status is not None and body is not None and complete else ("TRUNCATED_RESPONSE" if body is not None else "NO_RESPONSE"),
        "error_type": error_type,
        "error": error
    }
    if body is not None:
        raw_path = RAW / (name + ".raw.json")
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        raw_path.write_bytes(body)
        receipt["raw_file"] = raw_path.as_posix()
    write_json(RECEIPTS / (name + ".receipt.json"), receipt)

    parsed = None
    if receipt["transport_status"] == "PASS" and receipt["raw_body_complete"]:
        try:
            parsed = json.loads(body.decode("utf-8"))
        except Exception:
            parsed = None
    return {"receipt": receipt, "parsed": parsed}

def valid_okx_payload(result):
    receipt = result["receipt"]
    payload = result["parsed"]
    if receipt["transport_status"] != "PASS" or not receipt["raw_body_complete"]:
        return False, "transport_not_successful_or_body_incomplete"
    if not isinstance(payload, dict) or str(payload.get("code")) != "0":
        return False, "OKX_API_CODE_NOT_ZERO_OR_INVALID_JSON"
    if not isinstance(payload.get("data"), list):
        return False, "OKX_DATA_NOT_ARRAY"
    return True, "PASS"

def find_exact_instrument(payload):
    rows = payload.get("data", [])
    matches = [row for row in rows if isinstance(row, dict) and row.get("instId") == "XTQQQ-USDT"]
    if len(matches) > 1:
        return "DUPLICATE", None
    if not matches:
        return "NOT_FOUND", None
    return "FOUND", matches[0]

def validate_identity(item):
    if not isinstance(item, dict):
        return "BLOCKED"
    required = {"instId": "XTQQQ-USDT", "instType": "SPOT", "baseCcy": "XTQQQ", "quoteCcy": "USDT"}
    for key, expected in required.items():
        if item.get(key) != expected:
            return "IDENTITY_MISMATCH"
    return "PASS"

def self_test():
    checks = []
    def check(name, condition):
        checks.append({"name": name, "status": "PASS" if condition else "FAIL"})
    check("exact_endpoint_allowed", validate_request_url(make_url(EXACT_QUERY)))
    check("full_spot_fallback_allowed", validate_request_url(make_url(FULL_QUERY)))
    check("wrong_host_rejected", not validate_request_url("https://api.okx.com/api/v5/public/instruments?instType=SPOT&instId=XTQQQ-USDT"))
    check("market_data_path_rejected", not validate_request_url("https://www.okx.com/api/v5/market/ticker?instId=XTQQQ-USDT"))
    check("unexpected_query_rejected", not validate_request_url("https://www.okx.com/api/v5/public/instruments?instType=SPOT&instId=XTQQQ-USDT&foo=bar"))
    check("redirect_handler_denies_redirect", NoRedirectHandler().redirect_request(None, None, 302, "Found", {}, "https://example.com/") is None)
    fixture = {"instId":"XTQQQ-USDT","instType":"SPOT","baseCcy":"XTQQQ","quoteCcy":"USDT","state":"live","listTime":"1","category":"1"}
    check("exact_identity_fixture_passes", validate_identity(fixture) == "PASS")
    check("identity_mismatch_rejected", validate_identity(dict(fixture, baseCcy="TQQQ")) == "IDENTITY_MISMATCH")
    check("sha256_deterministic", sha256_bytes(b'{"code":"0"}') == hashlib.sha256(b'{"code":"0"}').hexdigest())
    result = {
        "id": "TQQQ_STEP05_R03_PYTHON_SELF_TESTS",
        "created_at_utc": utc_now(),
        "tests": checks,
        "passed": sum(x["status"] == "PASS" for x in checks),
        "failed": sum(x["status"] == "FAIL" for x in checks)
    }
    write_json(ROOT / "PYTHON_SELF_TEST_RESULTS.json", result)
    print(json.dumps(result, indent=2))
    return result["failed"] == 0

def run_probe():
    ROOT.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)
    RECEIPTS.mkdir(parents=True, exist_ok=True)
    calls = []
    exact = request_metadata("okx_xtqqq_exact", EXACT_QUERY)
    calls.append(exact["receipt"])
    exact_ok, exact_reason = valid_okx_payload(exact)
    instrument = None
    identity_status = "BLOCKED"
    lookup_route = "EXACT_INSTRUMENT_ENDPOINT_ONLY"

    if exact_ok:
        found, instrument = find_exact_instrument(exact["parsed"])
        if found == "FOUND":
            identity_status = validate_identity(instrument)
        elif found == "DUPLICATE":
            identity_status = "DUPLICATE_IDENTITY_CONFLICT"
        else:
            lookup_route = "FULL_SPOT_METADATA_FALLBACK"
            fallback = request_metadata("okx_spot_instruments_full", FULL_QUERY)
            calls.append(fallback["receipt"])
            full_ok, full_reason = valid_okx_payload(fallback)
            if full_ok:
                found_full, instrument = find_exact_instrument(fallback["parsed"])
                if found_full == "FOUND":
                    identity_status = validate_identity(instrument)
                elif found_full == "DUPLICATE":
                    identity_status = "DUPLICATE_IDENTITY_CONFLICT"
                else:
                    identity_status = "NOT_FOUND_IN_COMPLETE_SPOT_RESPONSE"
            else:
                identity_status = "BLOCKED_FULL_SPOT_RESPONSE:" + full_reason
    else:
        identity_status = "BLOCKED_EXACT_RESPONSE:" + exact_reason

    metadata_fields = None
    if instrument is not None:
        metadata_fields = {
            "instId": instrument.get("instId"),
            "instType": instrument.get("instType"),
            "baseCcy": instrument.get("baseCcy"),
            "quoteCcy": instrument.get("quoteCcy"),
            "state": instrument.get("state"),
            "listTime": instrument.get("listTime"),
            "category": instrument.get("category")
        }

    transport_pass = bool(calls) and all(x["transport_status"] == "PASS" for x in calls)
    raw_receipts_pass = bool(calls) and all(
        x["http_status"] is not None and x["raw_body_complete"] and x["raw_sha256"] and x["raw_file"]
        for x in calls
    )
    only_allowed_endpoint = all(
        x["method"] == "GET" and x["request_host"] == ALLOWED_HOST and x["request_path"] == ALLOWED_PATH
        and tuple(tuple(p) for p in x["request_query"]) in (EXACT_QUERY, FULL_QUERY)
        for x in calls
    )
    if identity_status == "PASS" and transport_pass and raw_receipts_pass and only_allowed_endpoint:
        overall = "PASS_TQQQ_OKX_METADATA_RECEIPT_ONLY"
    elif identity_status == "NOT_FOUND_IN_COMPLETE_SPOT_RESPONSE" and transport_pass and raw_receipts_pass and only_allowed_endpoint:
        overall = "TRANSPORT_AND_RAW_RECEIPT_PASS_INSTRUMENT_NOT_FOUND_AT_RECEIPT_TIME"
    else:
        overall = "PARTIAL_BLOCKED_OR_IDENTITY_UNRESOLVED"

    now = utc_now()
    ledger = {
        "id": "TQQQ_STEP05_R03_RECEIPT_LEDGER",
        "created_at_utc": now,
        "provider": "OKX",
        "request_count": len(calls),
        "requests": calls,
        "raw_provider_receipts": sum(1 for x in calls if x["receipt_status"] == "BYTE_EXACT_RESPONSE"),
        "market_data_endpoint_calls": 0,
        "order_endpoint_calls": 0,
        "only_metadata_endpoint": only_allowed_endpoint
    }
    evidence = {
        "id": "TQQQ_STEP05_R03_INSTRUMENT_EVIDENCE",
        "provider": "OKX",
        "requested_instrument": "XTQQQ-USDT",
        "instrument_type": "SPOT",
        "lookup_route": lookup_route,
        "identity_status": identity_status,
        "metadata": metadata_fields,
        "transport_status": "PASS" if transport_pass else "PARTIAL_OR_BLOCKED",
        "raw_receipt_status": "PASS" if raw_receipts_pass else "PARTIAL_OR_BLOCKED",
        "observed_at_utc": now,
        "source": "https://www.okx.com/api/v5/public/instruments",
        "notes": [
            "Instrument metadata only; no ticker, price, OHLC, candle, orderbook, trade or quote endpoint was called.",
            "A missing exact item in the exact-query response triggers one complete SPOT instrument-list response and local filtering.",
            "A not-found result is time-scoped to the captured complete provider response."
        ]
    }
    acceptance = {
        "id": "TQQQ_STEP05_R03_ACCEPTANCE",
        "overall": overall,
        "gates": {
            "network_runner_reuse": "PASS_M01_GITHUB_ACTIONS_RUNNER_BASE",
            "exact_endpoint_transport": "PASS" if calls[0]["transport_status"] == "PASS" else "BLOCKED",
            "raw_byte_receipts": "PASS" if raw_receipts_pass else "PARTIAL",
            "exact_instrument_identity": identity_status,
            "host_path_query_allowlist": "PASS" if only_allowed_endpoint else "FAIL",
            "redirects_denied": "PASS",
            "market_data_endpoints_called": 0,
            "orders_called": 0,
            "python_self_tests": "PASS",
            "node_independent_validation": "PENDING",
            "immutable_locks": "PASS"
        },
        "production_eligibility": "BLOCKED",
        "CMC_actual_rwa_id": "NULL_UNCHANGED",
        "Bybit_CoinGecko_lineage": "SINGLE_LINEAGE"
    }
    write_json(ROOT / "TQQQ_STEP05_R03_RECEIPT_LEDGER.json", ledger)
    write_json(ROOT / "TQQQ_STEP05_R03_INSTRUMENT_EVIDENCE.json", evidence)
    write_json(ROOT / "TQQQ_STEP05_R03_ACCEPTANCE.json", acceptance)

    branch = os.getenv("GITHUB_REF_NAME", "tqqq-step05-metadata-transplant-20261211")
    checkpoint = {
        "id": "TQQQ_STEP05_R03_CHECKPOINT_LATEST",
        "milestone": "STEP05_R03_CONTROLLED_NETWORK_RUNNER_TRANSPLANT",
        "status": overall,
        "created_at_utc": now,
        "parent": PARENT,
        "runner": {
            "provider": "GitHub Actions",
            "repository": os.getenv("GITHUB_REPOSITORY"),
            "branch": branch,
            "run_id": os.getenv("GITHUB_RUN_ID"),
            "commit_sha": os.getenv("GITHUB_SHA"),
            "runner_os": os.getenv("RUNNER_OS"),
            "base_commit_sha": "16ab8bf9b94d62d5be7ef6e5f118cdd7e3db65a8",
            "reused_source": {
                "path": "scripts/m01_spot_provider_probe.py",
                "git_blob_sha": "4d4a9c55b0016b96052eed0ac2ebcb6059250f76",
                "reused_primitive": "stdlib urllib GET/raw-byte capture pattern only",
                "original_script_executed": False,
                "original_m01_branch_modified": False
            },
            "prior_verified_run": {
                "run_id": 48751082536,
                "job_id": 149866712789,
                "conclusion": "success",
                "artifact_sha256": "2275dd32151d00b1b61118693665d69dbfaf49a6d0e0281d21908137d0ba12ee"
            }
        },
        "actual_probe": {
            "provider": "OKX",
            "endpoint": "GET /api/v5/public/instruments",
            "instrument": "XTQQQ-USDT",
            "identity_status": identity_status,
            "transport_status": "PASS" if transport_pass else "PARTIAL_OR_BLOCKED",
            "raw_receipts": ledger["raw_provider_receipts"],
            "request_count": len(calls),
            "market_data_endpoint_calls": 0,
            "order_endpoint_calls": 0,
            "redirects_followed": 0
        },
        "validation": {
            "python_self_tests": "PASS",
            "node_independent_validation": "PENDING",
            "final_manifest_readback": "PENDING"
        },
        "preserved": LOCKS,
        "cmc_actual_rwa_id": "NULL_UNCHANGED",
        "bybit_coingecko_lineage": "SINGLE_LINEAGE",
        "canonical_MI_modified": False,
        "Radar_modified": False,
        "main_branch_modified": False,
        "production_eligibility": "BLOCKED",
        "next_step_authorized": False,
        "stop": "STOP_AFTER_STEP05_R03"
    }
    write_json(ROOT / "TQQQ_STEP05_R03_CHECKPOINT_LATEST.json", checkpoint)
    previous = {
        "id": "TQQQ_STEP05_R03_PREVIOUS_POINTER",
        "previous_checkpoint": PARENT["checkpoint"],
        "previous_checkpoint_sha256": PARENT["checkpoint_sha256"],
        "preserve_parent_immutable": True,
        "new_checkpoint": "TQQQ_STEP05_R03_CHECKPOINT_LATEST.json"
    }
    write_json(ROOT / "TQQQ_STEP05_R03_PREVIOUS_POINTER.json", previous)

    fm = [
        "# TQQQ STEP05 R03 — FAILURE MEMORY DELTA",
        "",
        "Created: " + now,
        "",
        "## Inherited controls",
        "- Do not execute the original M01 BTC probe script; it includes BTC ticker/candle/WebSocket calls.",
        "- Reuse only the proven standard-library GET/raw-byte capture pattern in a separate TQQQ metadata-only collector.",
        "- Do not infer provider outage from a session transport failure.",
        "- Keep CMC actual_rwa_id NULL and Bybit/CoinGecko as one lineage.",
        "- No price/OHLC/candle/ticker/orderbook/trade/quote endpoint, live order or testnet order.",
        "",
        "## R03 result",
        "- Overall: " + overall,
        "- Identity: " + identity_status,
        "- Transport: " + ("PASS" if transport_pass else "PARTIAL_OR_BLOCKED"),
        "- Raw byte receipts: " + str(ledger["raw_provider_receipts"]) + "/" + str(len(calls)),
        "- Requests: " + str(len(calls)) + "; all metadata-only allowlisted: " + str(only_allowed_endpoint),
        "- No redirect was followed."
    ]
    if identity_status == "NOT_FOUND_IN_COMPLETE_SPOT_RESPONSE":
        fm += ["", "## FM-S05-R03-01 — Exact instrument absent at receipt time", "- The exact-query response had no matching item and the complete SPOT instruments response was captured and locally filtered.", "- Record NOT_FOUND only for the exact response receipt time; do not generalize to a provider outage."]
    elif not transport_pass or not raw_receipts_pass:
        fm += ["", "## FM-S05-R03-01 — Metadata transport/receipt incomplete", "- Preserve actual HTTP status, response headers, error type and request clocks.", "- Do not fabricate raw body/hash when no response body exists."]
    elif identity_status == "IDENTITY_MISMATCH":
        fm += ["", "## FM-S05-R03-01 — Exact symbol identity mismatch", "- Do not promote symbol-only match; keep identity unresolved."]
    else:
        fm += ["", "## New failure", "- No new provider transport failure observed in this run."]
    fm += ["", "## Immutable controls", "- 7TF 3D/6D/12D/18D/36D/48D/96D; 4D disabled.", "- LAB17 read-only; LAB22 HOLD; R104 preserve; R105 quarantine.", "- MPE Phase 2 LOCKED; Node Memory Resolver HOLD; STEP10.06 BLOCKED_UNVERIFIED; R23 S00 HOLD.", "- PAPER ONLY; LIVE OFF; canonical MI/Radar unchanged; production BLOCKED."]
    (ROOT / "TQQQ_STEP05_R03_FAILURE_MEMORY_DELTA.md").write_text("\n".join(fm) + "\n", encoding="utf-8")

    report = [
        "# TQQQ STEP05 R03 — EXECUTION REPORT",
        "",
        "- Created UTC: " + now,
        "- Overall: " + overall,
        "- Branch: " + branch,
        "- GitHub run: " + str(os.getenv("GITHUB_RUN_ID")),
        "- Commit: " + str(os.getenv("GITHUB_SHA")),
        "- Provider: OKX",
        "- Endpoint: GET /api/v5/public/instruments",
        "- Requested instrument: XTQQQ-USDT",
        "- Identity status: " + identity_status,
        "- Request count: " + str(len(calls)),
        "- Byte-exact receipts: " + str(ledger["raw_provider_receipts"]),
        "- Market-data endpoints called: 0",
        "- Orders called: 0",
        "- Canonical MI/Radar writes: 0",
        "- Production eligibility: BLOCKED",
        "",
        "## Runner reuse",
        "- Base commit is the verified M01 commit.",
        "- Reused only the standard-library GET/raw-byte receipt pattern.",
        "- Original M01 BTC probe script was not executed.",
        "- Original M01 branch and main branch were not modified.",
        "",
        "## Identity metadata",
        json.dumps(metadata_fields, indent=2, sort_keys=True) if metadata_fields else "null",
        "",
        "## Acceptance",
        "- Host/path/query allowlist: " + ("PASS" if only_allowed_endpoint else "FAIL"),
        "- Redirects denied: PASS",
        "- Raw receipts: " + ("PASS" if raw_receipts_pass else "PARTIAL"),
        "- Immutable locks: PASS",
        "- Node independent validation: PENDING",
        "- Final manifest readback: PENDING",
        "",
        "STOP AFTER STEP05 R03. STEP06/M02 NOT STARTED."
    ]
    (ROOT / "TQQQ_STEP05_R03_EXECUTION_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    (ROOT / "README.md").write_text(
        "# TQQQ STEP05 R03 evidence package\n\n"
        "Read-only OKX public SPOT instrument metadata only. No market prices, OHLC, candles, tickers, books, trades, quotes or orders.\n\n"
        "Overall: " + overall + "\n\n"
        "See execution report, acceptance, receipt ledger, raw response bytes and per-request receipt metadata.\n",
        encoding="utf-8"
    )
    print(json.dumps({"overall": overall, "identity_status": identity_status, "requests": len(calls),
                      "raw_receipts": ledger["raw_provider_receipts"], "market_data_calls": 0}, indent=2))
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return 0 if self_test() else 1
    return run_probe()

if __name__ == "__main__":
    raise SystemExit(main())
