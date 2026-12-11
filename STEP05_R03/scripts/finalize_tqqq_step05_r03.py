#!/usr/bin/env python3
"""Finalize STEP05 R03 checkpoint and SHA256 manifest after independent Node readback."""
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("tqqq-r03-artifacts")
def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
def write_json(p, obj):
    p.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n", encoding="utf-8")

ROOT.mkdir(parents=True, exist_ok=True)
node_path = ROOT / "NODE_INDEPENDENT_VALIDATION.json"
if not node_path.exists():
    write_json(node_path, {
        "id":"TQQQ_STEP05_R03_NODE_INDEPENDENT_VALIDATION",
        "status":"NOT_RUN",
        "reason":"Earlier workflow step did not produce Node validation output.",
        "passed":0,"failed":0,"checks":[]
    })
node = json.loads(node_path.read_text(encoding="utf-8"))
checkpoint_path = ROOT / "TQQQ_STEP05_R03_CHECKPOINT_LATEST.json"
if checkpoint_path.exists():
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
else:
    checkpoint = {
        "id":"TQQQ_STEP05_R03_CHECKPOINT_LATEST",
        "status":"PARTIAL_EXECUTION_ARTIFACTS_INCOMPLETE",
        "parent":{"checkpoint_sha256":"c22498e3d29ad43fa326ca426dbd336df225c015b5aa1e55b0d6bafde3f8ec39"},
        "preserved":{"market_data_fetch":False,"live_off":True,"paper_only":True},
        "canonical_MI_modified":False,"Radar_modified":False,"production_eligibility":"BLOCKED"
    }
checkpoint.setdefault("validation", {})
checkpoint["validation"]["node_independent_validation"] = node.get("status", "NOT_RUN")
checkpoint["validation"]["final_manifest_readback"] = "PENDING"
checkpoint["finalized_at_utc"] = now()
write_json(checkpoint_path, checkpoint)

manifest = {
    "id":"TQQQ_STEP05_R03_SHA256SUMS",
    "created_at_utc":now(),
    "parent_checkpoint_sha256":"c22498e3d29ad43fa326ca426dbd336df225c015b5aa1e55b0d6bafde3f8ec39",
    "integrity_rule":"SHA256 and byte count for every package file except this manifest itself.",
    "files":{}
}
for p in sorted(ROOT.rglob("*")):
    if not p.is_file() or p.name == "TQQQ_STEP05_R03_SHA256SUMS.json":
        continue
    b = p.read_bytes()
    manifest["files"][p.relative_to(ROOT).as_posix()] = {
        "bytes":len(b),
        "sha256":hashlib.sha256(b).hexdigest()
    }
write_json(ROOT / "TQQQ_STEP05_R03_SHA256SUMS.json", manifest)
print(json.dumps({
    "status":"PASS_MANIFEST_CREATED",
    "file_count":len(manifest["files"]),
    "node_independent_validation":node.get("status","NOT_RUN"),
    "manifest":"TQQQ_STEP05_R03_SHA256SUMS.json"
},indent=2))
