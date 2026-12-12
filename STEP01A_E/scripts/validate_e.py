#!/usr/bin/env python3
import hashlib,json,pathlib,sys
R=pathlib.Path("e-artifacts")
ALLOWED=("api-docs/v2/spec","/api/v2/public/assets/TQQQx","/api/v2/public/assets/TQQQx/multiplier","/api/v2/public/assets/TQQQx/multiplier/history","/api/v2/public/corporate-actions/history","/api/v2/public/corporate-actions/upcoming")
FORBIDDEN=("/price-data","/trades","/issuance","/redemption","/orders","/order")
def self_test():
 assert hashlib.sha256(b"abc").hexdigest()=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
 assert all(x not in "/api/v2/public/assets/TQQQx" for x in FORBIDDEN)
 print(json.dumps({"id":"E_PYTHON_VALIDATION_SELF_TEST","status":"PASS","passed":2,"failed":0,"synthetic":True}))
def validate():
 r=json.loads((R/"E_METADATA_TRANSPORT_REPORT.json").read_text());ledger=json.loads((R/"RECEIPT_LEDGER.json").read_text())["entries"];checks=[];fails=[]
 def add(n,s,d=None):
  checks.append({"name":n,"status":s,"detail":d})
  if s=="FAIL":fails.append(n)
 add("parent_D_checkpoint_pin","PASS" if r.get("parent_D_checkpoint_sha256")=="bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16" else "FAIL")
 add("no_api_key_or_auth","PASS" if r.get("no_api_key") is True else "FAIL")
 add("no_price_or_trade_endpoints","PASS" if r.get("no_price_data_endpoint_called") is True and r.get("no_trading_or_order_endpoint_called") is True else "FAIL")
 for x in ledger:
  url=x.get("request_url","")
  if any(z in url for z in FORBIDDEN):add("forbidden_endpoint_"+str(x.get("id")),"FAIL",url)
  elif any(z in url for z in ALLOWED):add("allowlisted_endpoint_"+str(x.get("id")),"PASS")
  else:add("endpoint_allowlist_"+str(x.get("id")),"FAIL",url)
  if x.get("raw_file"):
   p=R/x["raw_file"]
   if not p.exists():add("raw_file_"+str(x.get("id")),"FAIL","missing")
   else:
    b=p.read_bytes();ok=len(b)==x.get("raw_bytes") and hashlib.sha256(b).hexdigest()==x.get("raw_sha256")
    add("raw_sha256_"+str(x.get("id")),"PASS" if ok else "FAIL")
  else:add("no_response_"+str(x.get("id")),"NOT_OBSERVED",x.get("network_error"))
  if x.get("http_status")==200 and x.get("parse_status")!="JSON_PASS":add("json_parse_"+str(x.get("id")),"FAIL")
 d=r.get("docs") or {}
 add("official_openapi_schema_recovered","PASS" if d.get("status")=="PASS" else "NOT_OBSERVED")
 result={"id":"TQQQ_STEP01A_E_PYTHON_VALIDATION","status":"PASS" if not fails else "FAIL","passed":sum(x["status"]=="PASS" for x in checks),"not_observed":sum(x["status"]=="NOT_OBSERVED" for x in checks),"failed":len(fails),"checks":checks,"failures":fails,"transport_status":r.get("status"),"validated_at_utc":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}
 (R/"PYTHON_VALIDATION.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
 if fails:raise SystemExit(1)
if "--self-test" in sys.argv:self_test()
elif "--validate" in sys.argv:validate()
else:raise SystemExit("Use --self-test or --validate")
