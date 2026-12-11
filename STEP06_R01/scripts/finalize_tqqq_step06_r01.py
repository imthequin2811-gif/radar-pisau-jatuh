#!/usr/bin/env python3
import hashlib,json
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path("tqqq-step06-artifacts")
def now():return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def w(p,x):p.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n",encoding="utf-8")
ROOT.mkdir(parents=True,exist_ok=True)
np=ROOT/"NODE_INDEPENDENT_VALIDATION.json"
if not np.exists():w(np,{"id":"TQQQ_STEP06_R01_NODE_INDEPENDENT_VALIDATION","status":"NOT_RUN","passed":0,"failed":0,"checks":[]})
node=json.loads(np.read_text(encoding="utf-8"))
cp_path=ROOT/"TQQQ_STEP06_R01_CHECKPOINT_LATEST.json";cp=json.loads(cp_path.read_text(encoding="utf-8"))
cp.setdefault("validation",{})["node_independent_validation"]=node.get("status","NOT_RUN")
cp["validation"]["final_manifest_readback"]="PENDING_POST_FINALIZE"
cp["finalized_at_utc"]=now();w(cp_path,cp)
ap=ROOT/"TQQQ_STEP06_R01_ACCEPTANCE.json"
if ap.exists():
 a=json.loads(ap.read_text(encoding="utf-8"));a.setdefault("gates",{})["Node_independent_validation"]=node.get("status","NOT_RUN");a["gates"]["final_manifest_readback"]="PENDING_POST_FINALIZE";w(ap,a)
m={"id":"TQQQ_STEP06_R01_SHA256SUMS","created_at_utc":now(),"parent_checkpoint_sha256":"dcd95756c631085a3d00233edaf40975bdf6c0e239a25423a5e7fd9e78bfc9c7","integrity_rule":"SHA256 and byte count for every package file except this manifest itself.","files":{}}
for p in sorted(ROOT.rglob("*")):
 if not p.is_file() or p.name=="TQQQ_STEP06_R01_SHA256SUMS.json":continue
 b=p.read_bytes();m["files"][p.relative_to(ROOT).as_posix()]={"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
w(ROOT/"TQQQ_STEP06_R01_SHA256SUMS.json",m)
print(json.dumps({"status":"PASS_MANIFEST_CREATED","file_count":len(m["files"]),"node_independent_validation":node.get("status","NOT_RUN")},indent=2))
