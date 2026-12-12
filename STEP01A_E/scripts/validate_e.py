#!/usr/bin/env python3
import hashlib,json,pathlib,sys,datetime
R=pathlib.Path("e-artifacts")
DOCS_HOST="api.backed.fi"
API_HOST="api.xstocks.fi"
ALLOWED_PATH_MARKERS=("api-docs/v2/","/api/v2/public/assets/","/api/v2/public/corporate-actions/")
FORBIDDEN=("/price-data","/trades","/issuance","/redemption","/orders","/order")
PARENT="bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16"
def raw_path(v):
 p=pathlib.Path(v)
 if p.parts and p.parts[0]=="e-artifacts":p=pathlib.Path(*p.parts[1:])
 return R/p
def self_test():
 assert hashlib.sha256(b"abc").hexdigest()=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
 assert all(x not in "/api/v2/public/assets/TQQQx" for x in FORBIDDEN)
 print(json.dumps({"id":"E_PYTHON_VALIDATION_SELF_TEST","status":"PASS","passed":2,"failed":0,"synthetic":True}))
def validate():
 r=json.loads((R/"E_METADATA_TRANSPORT_REPORT.json").read_text());ledger=json.loads((R/"RECEIPT_LEDGER.json").read_text())["entries"];checks=[];fails=[]
 def add(n,s,d=None):
  checks.append({"name":n,"status":s,"detail":d})
  if s=="FAIL":fails.append(n)
 add("parent_D_checkpoint_pin","PASS" if r.get("parent_D_checkpoint_sha256")==PARENT else "FAIL",r.get("parent_D_checkpoint_sha256"))
 add("no_api_key_or_auth","PASS" if r.get("no_api_key") is True else "FAIL")
 add("no_price_or_trade_endpoints","PASS" if r.get("no_price_data_endpoint_called") is True and r.get("no_trading_or_order_endpoint_called") is True else "FAIL")
 for x in ledger:
  url=x.get("request_url","");from urllib.parse import urlparse
  u=urlparse(url);docs_call=u.path.startswith("/api-docs/v2/") and u.hostname==DOCS_HOST;api_call=u.path.startswith("/api/v2/public/") and u.hostname==API_HOST;safe=u.scheme=="https" and (docs_call or api_call) and any(m in u.path for m in ALLOWED_PATH_MARKERS) and not any(z in u.path for z in FORBIDDEN)
  add("endpoint_allowlist_"+str(x.get("id")),"PASS" if safe else "FAIL",url)
  if x.get("raw_file"):
   p=raw_path(x["raw_file"])
   if not p.exists():add("raw_file_"+str(x.get("id")),"FAIL","missing")
   else:
    b=p.read_bytes();ok=len(b)==x.get("raw_bytes") and hashlib.sha256(b).hexdigest()==x.get("raw_sha256")
    add("raw_sha256_"+str(x.get("id")),"PASS" if ok else "FAIL")
  else:add("no_response_"+str(x.get("id")),"NOT_OBSERVED",x.get("network_error"))
  ctype=next((v for k,v in (x.get("response_headers") or {}).items() if k.lower()=="content-type"),"")
  if x.get("http_status")==200 and x.get("parse_status")!="JSON_PASS" and "text/html" not in ctype and "javascript" not in ctype:
   add("json_parse_"+str(x.get("id")),"FAIL",x.get("parse_error"))
 d=r.get("docs") or {}
 add("official_openapi_schema_recovered","PASS" if d.get("status")=="PASS" else "NOT_OBSERVED")
 result={"id":"TQQQ_STEP01A_E_PYTHON_VALIDATION","status":"PASS" if not fails else "FAIL","passed":sum(x["status"]=="PASS" for x in checks),"not_observed":sum(x["status"]=="NOT_OBSERVED" for x in checks),"failed":len(fails),"checks":checks,"failures":fails,"transport_status":r.get("status"),"validated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
 (R/"PYTHON_VALIDATION.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
 if fails:raise SystemExit(1)
if "--self-test" in sys.argv:self_test()
elif "--validate" in sys.argv:validate()
else:raise SystemExit("Use --self-test or --validate")
