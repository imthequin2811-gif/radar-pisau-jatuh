#!/usr/bin/env python3
"""Capture and inspect the official Backed xStocks API v2 OpenAPI schema only."""
import hashlib
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("tqqq-step05-schema-artifacts")
OUT.mkdir(parents=True, exist_ok=True)
SCHEMA_URL = "https://api.backed.fi/api-docs/v2/json"
USER_AGENT = "TQQQ-STEP05-Backed-OpenAPI-Schema-ReadOnly/1.0"
SAFE_HEADERS = {"date", "content-type", "cache-control", "etag", "last-modified", "content-length", "server", "x-request-id"}

TARGET_SUFFIXES = (
    "/public/assets/{symbol}/multiplier",
    "/public/assets/{symbol}/multiplier/history",
    "/public/corporate-actions/history",
    "/public/corporate-actions/upcoming",
    "/public/proof-of-reserves/{symbol}",
    "/public/assets/{symbol}",
)

def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")

def write_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")

def sha256_hex(raw):
    return hashlib.sha256(raw).hexdigest()

def safe_headers(headers):
    if headers is None:
        return {}
    return {str(k).lower(): str(v) for k, v in headers.items() if str(k).lower() in SAFE_HEADERS}

def matching_paths(paths):
    matches = {}
    for path, operations in (paths or {}).items():
        if not any(str(path).endswith(suffix) for suffix in TARGET_SUFFIXES):
            continue
        get = operations.get("get") if isinstance(operations, dict) else None
        if not isinstance(get, dict):
            continue
        matches[path] = {
            "operation_id": get.get("operationId"),
            "summary": get.get("summary"),
            "description": get.get("description"),
            "parameters": get.get("parameters", []),
            "security": get.get("security"),
            "responses": list((get.get("responses") or {}).keys())
        }
    return matches

def main():
    started = utc_now()
    request = urllib.request.Request(
        SCHEMA_URL,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        method="GET"
    )
    status = None
    headers = {}
    raw = None
    error = None
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read()
            status = response.status
            headers = safe_headers(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
        headers = safe_headers(exc.headers)
        error = "HTTPError: " + str(exc)
    except Exception as exc:
        error = type(exc).__name__ + ": " + str(exc)

    completed = utc_now()
    raw_file = None
    raw_hash = None
    parsed = None
    parse_status = "NOT_AVAILABLE"
    extracted = {}
    if raw is not None:
        raw_file = "backed_v2_openapi.raw.json"
        (OUT / raw_file).write_bytes(raw)
        raw_hash = sha256_hex(raw)
        try:
            parsed = json.loads(raw.decode("utf-8-sig"))
            parse_status = "PASS"
            write_json("backed_v2_openapi.projection.json", parsed)
            extracted = matching_paths(parsed.get("paths", {}))
            write_json("BACKED_V2_TARGET_ENDPOINT_SCHEMA.json", {
                "source_url": SCHEMA_URL,
                "openapi_version": parsed.get("openapi"),
                "info": parsed.get("info"),
                "servers": parsed.get("servers", []),
                "security_schemes": parsed.get("components", {}).get("securitySchemes", {}),
                "global_security": parsed.get("security"),
                "target_operations": extracted
            })
        except Exception as exc:
            parse_status = "FAIL:" + type(exc).__name__ + ":" + str(exc)

    receipt = {
        "evidence_id": "TQQQ-STEP05-BACKED-V2-OPENAPI-SCHEMA",
        "method": "GET",
        "url": SCHEMA_URL,
        "request_started_at_utc": started,
        "response_completed_at_utc": completed,
        "http_status": status,
        "response_headers": headers,
        "transport_status": "BLOCKED" if status is None else ("PASS" if 200 <= status < 300 else "HTTP_ERROR"),
        "raw_file": raw_file,
        "raw_bytes": len(raw) if raw is not None else None,
        "raw_sha256": raw_hash,
        "json_parse": parse_status,
        "error": error,
        "evidence_class": "BYTE_EXACT_OFFICIAL_OPENAPI_SCHEMA_RESPONSE" if raw is not None else "NO_RAW_SCHEMA_RESPONSE"
    }
    write_json("BACKED_V2_OPENAPI_SCHEMA_RECEIPT.json", receipt)
    summary = {
        "probe_id": "TQQQ_STEP05_BACKED_OPENAPI_SCHEMA_R01",
        "environment": {
            "runner_os": os.getenv("RUNNER_OS"),
            "github_run_id": os.getenv("GITHUB_RUN_ID"),
            "github_sha": os.getenv("GITHUB_SHA"),
            "github_ref": os.getenv("GITHUB_REF")
        },
        "receipt": receipt,
        "matched_target_operation_count": len(extracted),
        "matched_target_operations": list(extracted.keys()),
        "next_gate": "Use only schema-confirmed query parameters and enums; do not infer missing parameters from HTTP error alone."
    }
    write_json("SUMMARY.json", summary)
    print(json.dumps({
        "transport_status": receipt["transport_status"],
        "http_status": status,
        "json_parse": parse_status,
        "matched_target_operation_count": len(extracted),
        "matched_target_operations": list(extracted.keys())
    }, indent=2))

if __name__ == "__main__":
    main()
