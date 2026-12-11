#!/usr/bin/env python3
"""Capture official Backed xStocks API v2 Swagger config and OpenAPI bytes."""
import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("tqqq-step05-schema-artifacts")
OUT.mkdir(parents=True, exist_ok=True)
DOCS_BASE = "https://api.backed.fi/api-docs/v2/"
INIT_URL = urllib.parse.urljoin(DOCS_BASE, "swagger-ui-init.js")
USER_AGENT = "TQQQ-STEP05-Backed-OpenAPI-Schema-ReadOnly/1.1"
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

def raw_get(name, url):
    started = utc_now()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}, method="GET")
    status = None
    headers = {}
    raw = None
    error = None
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read()
            status = response.status
            headers = safe_headers(response.headers)
            final_url = response.geturl()
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        status = exc.code
        headers = safe_headers(exc.headers)
        final_url = exc.geturl()
        error = "HTTPError: " + str(exc)
    except Exception as exc:
        final_url = url
        error = type(exc).__name__ + ": " + str(exc)
    completed = utc_now()
    raw_file = None
    raw_hash = None
    if raw is not None:
        raw_file = name + ".raw"
        (OUT / raw_file).write_bytes(raw)
        raw_hash = sha256_hex(raw)
    receipt = {
        "evidence_id": "TQQQ-STEP05-BACKED-DOCS-" + name.upper(),
        "method": "GET",
        "url": url,
        "final_url": final_url,
        "request_started_at_utc": started,
        "response_completed_at_utc": completed,
        "http_status": status,
        "response_headers": headers,
        "transport_status": "BLOCKED" if status is None else ("PASS" if 200 <= status < 300 else "HTTP_ERROR"),
        "raw_file": raw_file,
        "raw_bytes": len(raw) if raw is not None else None,
        "raw_sha256": raw_hash,
        "error": error
    }
    write_json(name + ".receipt.json", receipt)
    return {"receipt": receipt, "raw": raw}

def extract_spec_url(js_text, init_url):
    patterns = [
        r'url\s*:\s*["\']([^"\']+)["\']',
        r'url\s*=\s*["\']([^"\']+)["\']',
        r'configUrl\s*:\s*["\']([^"\']+)["\']'
    ]
    for pattern in patterns:
        match = re.search(pattern, js_text, flags=re.I)
        if match:
            return urllib.parse.urljoin(init_url, match.group(1))
    return None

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
            "parameters": get.get("parameters", []),
            "security": get.get("security"),
            "responses": list((get.get("responses") or {}).keys())
        }
    return matches

def main():
    init = raw_get("backed_swagger_ui_init", INIT_URL)
    if init["receipt"]["transport_status"] != "PASS" or init["raw"] is None:
        write_json("SUMMARY.json", {"status": "BLOCKED_INIT_SCRIPT", "init_receipt": init["receipt"]})
        return

    init_text = init["raw"].decode("utf-8-sig", errors="replace")
    spec_url = extract_spec_url(init_text, INIT_URL)
    if not spec_url:
        # The official docs search index also exposes this documented spec route.
        spec_url = urllib.parse.urljoin(DOCS_BASE, "spec")
        spec_url_source = "DOCUMENTED_SPEC_ROUTE_FALLBACK"
    else:
        spec_url_source = "SWAGGER_UI_INIT_CONFIG"

    spec = raw_get("backed_v2_openapi_spec", spec_url)
    parsed = None
    parse_status = "NOT_AVAILABLE"
    extracted = {}
    if spec["raw"] is not None:
        try:
            parsed = json.loads(spec["raw"].decode("utf-8-sig"))
            parse_status = "PASS_JSON"
        except Exception:
            parse_status = "NOT_JSON_RAW_PRESERVED"
    if isinstance(parsed, dict):
        write_json("backed_v2_openapi_spec.projection.json", parsed)
        extracted = matching_paths(parsed.get("paths", {}))
        write_json("BACKED_V2_TARGET_ENDPOINT_SCHEMA.json", {
            "source_url": spec_url,
            "spec_url_source": spec_url_source,
            "openapi_version": parsed.get("openapi"),
            "info": parsed.get("info"),
            "servers": parsed.get("servers", []),
            "security_schemes": parsed.get("components", {}).get("securitySchemes", {}),
            "global_security": parsed.get("security"),
            "target_operations": extracted
        })
    summary = {
        "probe_id": "TQQQ_STEP05_BACKED_OPENAPI_SCHEMA_R02",
        "environment": {
            "runner_os": os.getenv("RUNNER_OS"),
            "github_run_id": os.getenv("GITHUB_RUN_ID"),
            "github_sha": os.getenv("GITHUB_SHA"),
            "github_ref": os.getenv("GITHUB_REF")
        },
        "swagger_init_receipt": init["receipt"],
        "spec_url": spec_url,
        "spec_url_source": spec_url_source,
        "spec_receipt": spec["receipt"],
        "spec_parse_status": parse_status,
        "matched_target_operation_count": len(extracted),
        "matched_target_operations": list(extracted.keys()),
        "next_gate": "Only query parameters and enum values explicitly present in the official OpenAPI schema may be used."
    }
    write_json("SUMMARY.json", summary)
    print(json.dumps({
        "init_status": init["receipt"]["transport_status"],
        "spec_url": spec_url,
        "spec_status": spec["receipt"]["transport_status"],
        "spec_parse_status": parse_status,
        "matched_target_operation_count": len(extracted),
        "matched_target_operations": list(extracted.keys())
    }, indent=2))

if __name__ == "__main__":
    main()
