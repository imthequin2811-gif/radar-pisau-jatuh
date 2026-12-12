#!/usr/bin/env python3
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path("c02-artifacts")
def now(): return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def read(name): return json.loads((ROOT/name).read_text(encoding="utf-8"))
def write(name,obj): (ROOT/name).write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n",encoding="utf-8")
ROOT.mkdir(parents=True,exist_ok=True)
cp=read("CHECKPOINT_LATEST.json")
py=read("PYTHON_TEST_RESULTS.json")
node_path=ROOT/"NODE_VALIDATION.json"
node=json.loads(node_path.read_text(encoding="utf-8")) if node_path.exists() else {"status":"NOT_RUN"}
cp["validation"]={
 "python_self_tests":"PASS" if py.get("failed")==0 else "FAIL",
 "python_passed":py.get("passed",0),
 "node_independent_validation":node.get("status","NOT_RUN"),
 "node_passed":node.get("passed",0),
 "final_manifest_readback":"PENDING_NODE_FINAL_VERIFY"
}
cp["finalized_at_utc"]=now()
write("CHECKPOINT_LATEST.json",cp)
acc=read("ACCEPTANCE_MATRIX.json")
acc["validation"]={
 "python_self_tests":cp["validation"]["python_self_tests"],
 "node_independent_validation":cp["validation"]["node_independent_validation"],
 "raw_bytes_sha256":"PASS_PENDING_FINAL_MANIFEST" if cp["new_evidence"].get("raw_receipts",0)>0 else "PARTIAL_NO_RAW_RECEIPTS"
}
write("ACCEPTANCE_MATRIX.json",acc)
cp_bytes=(ROOT/"CHECKPOINT_LATEST.json").read_bytes()
latest={
 "id":"TQQQ_STEP01A_C02_LATEST_POINTER",
 "checkpoint":"CHECKPOINT_LATEST.json",
 "checkpoint_sha256":hashlib.sha256(cp_bytes).hexdigest(),
 "parent_checkpoint_sha256":cp["parent"]["checkpoint_sha256"],
 "created_at_utc":now()
}
write("LATEST_POINTER.json",latest)
manifest={
 "id":"TQQQ_STEP01A_C02_SHA256SUMS",
 "created_at_utc":now(),
 "parent_checkpoint_sha256":cp["parent"]["checkpoint_sha256"],
 "integrity_rule":"SHA256 and byte count for every C02 package file except this manifest itself.",
 "files":{}
}
for p in sorted(ROOT.rglob("*")):
 if not p.is_file() or p.name=="SHA256SUMS.json": continue
 b=p.read_bytes()
 manifest["files"][p.relative_to(ROOT).as_posix()]={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
write("SHA256SUMS.json",manifest)
print(json.dumps({"status":"PASS_MANIFEST_CREATED","file_count":len(manifest["files"]),"node_validation":node.get("status","NOT_RUN"),"checkpoint_sha256":latest["checkpoint_sha256"]},indent=2))
