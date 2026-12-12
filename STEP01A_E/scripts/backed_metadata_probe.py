#!/usr/bin/env python3
import datetime,hashlib,json,pathlib,sys,time,urllib.error,urllib.parse,urllib.request
R=pathlib.Path("e-artifacts");(R/"raw").mkdir(parents=True,exist_ok=True);(R/"parsed").mkdir(parents=True,exist_ok=True);(R/"docs").mkdir(parents=True,exist_ok=True)
DOC_URL="https://api.backed.fi/api-docs/v2/spec"
DOCS_PAGE="https://api.backed.fi/api-docs/v2/"
PARENT_D_SHA="bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16"
PARENT_D_PACKAGE_SHA="2768b7bfe7d58f858cba25dc705248c4ab249b2faf0d23453a69a9fbff6ef6c0"
ALLOWED_SUFFIXES={
 "asset":"/public/assets/{symbol}",
 "multiplier":"/public/assets/{symbol}/multiplier",
 "multiplier_history":"/public/assets/{symbol}/multiplier/history",
 "corporate_actions_history":"/public/corporate-actions/history",
 "corporate_actions_upcoming":"/public/corporate-actions/upcoming"
}
FORBIDDEN=["/price-data","/trades","/issuance","/redemption","/orders","/order"]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z")
def sha(b):return hashlib.sha256(b).hexdigest()
def put(p,x):(R/p).write_text(json.dumps(x,indent=2)+"\n")
def safe_headers(h):
 out={}
 for k,v in h.items():
  if k.lower() in ("set-cookie","cookie","authorization","proxy-authorization"):continue
  out[k]=v
 return out
def fetch(url,label,raw_path):
 start=utc();req=urllib.request.Request(url,method="GET",headers={"Accept":"application/json","User-Agent":"TQQQ-STEP01A-E-READONLY/1.0"})
 status=None;headers={};body=None;err=None;final_url=url
 try:
  with urllib.request.urlopen(req,timeout=25) as resp:
   status=getattr(resp,"status",None);headers=safe_headers(resp.headers);body=resp.read();final_url=resp.geturl()
 except urllib.error.HTTPError as e:
  status=e.code;headers=safe_headers(e.headers or {});body=e.read();final_url=e.geturl()
 except Exception as e:
  err={"type":type(e).__name__,"message":str(e)[:500]}
 end=utc()
 item={"id":label,"method":"GET","request_url":url,"final_url":final_url,"request_started_at_utc":start,"request_completed_at_utc":end,"local_receipt_at_utc":end,"http_status":status,"response_headers":headers,"headers_redacted":True,"raw_file":None,"raw_bytes":None,"raw_sha256":None,"parse_status":"NO_BODY","network_error":err,"classification":"NO_PROVIDER_RESPONSE" if body is None else ("HTTP_RESPONSE_RECEIVED" if status==200 else "HTTP_ERROR_RESPONSE_RECEIVED")}
 parsed=None
 if body is not None:
  raw_path=pathlib.Path(raw_path);raw_path.parent.mkdir(parents=True,exist_ok=True);raw_path.write_bytes(body)
  item["raw_file"]=raw_path.as_posix();item["raw_bytes"]=len(body);item["raw_sha256"]=sha(body)
  try:
   parsed=json.loads(body.decode("utf-8"));item["parse_status"]="JSON_PASS"
   pp=R/"parsed"/(label+".json");pp.write_text(json.dumps(parsed,indent=2)+"\n");item["parsed_file"]=pp.as_posix()
  except Exception as e:item["parse_status"]="JSON_PARSE_FAIL";item["parse_error"]=str(e)[:300]
 return item,parsed
def get_params(op):
 arr=[]
 for x in (op or {}).get("parameters",[]):
  if x.get("in")=="query":arr.append(x)
 return arr
def find_path(spec,suffix):
 for p,v in spec.get("paths",{}).items():
  if p.rstrip("/").endswith(suffix):return p,v.get("get",{})
 return None,None
def build_base(spec):
 servers=spec.get("servers") or []
 if servers and servers[0].get("url"):
  return servers[0]["url"].rstrip("/")
 return "https://api.backed.fi/api/v2"
def build_url(base,path,params=None):
 p=path
 if "/api/v2" not in base and not p.lstrip("/").startswith("api/v2/"):
  p="/api/v2/"+p.lstrip("/")
 if "/api/v2" in base and p.lstrip("/").startswith("api/v2/"):
  p="/"+p.lstrip("/")[len("api/v2/"):]
 url=base.rstrip("/")+"/"+p.lstrip("/")
 if params:url+="?"+urllib.parse.urlencode(params)
 return url
def find_networks(obj):
 found=[]
 def walk(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if k.lower() in ("networks","deployments","chains") and isinstance(v,list):
     for y in v:
      if isinstance(y,str):found.append(y)
      elif isinstance(y,dict):
       for kk in ("network","networkName","name","chain"):
        if isinstance(y.get(kk),str):found.append(y[kk]);break
    walk(v)
  elif isinstance(x,list):
   for y in x:walk(y)
 walk(obj)
 return sorted(set(found))
def next_cursor(obj):
 if isinstance(obj,dict):
  for k in ("nextCursor","next_cursor","nextPageToken","next_page_token"):
   if obj.get(k):return str(obj[k])
  for v in obj.values():
   x=next_cursor(v)
   if x:return x
 elif isinstance(obj,list):
  for v in obj:
   x=next_cursor(v)
   if x:return x
 return None
def main():
 ledger=[];schema_report={"id":"BACKED_XSTOCKS_API_V2_SCHEMA","docs_url":DOC_URL,"docs_page":DOCS_PAGE,"retrieved_at_utc":utc(),"status":"NOT_RETRIEVED"}
 doc,ds=fetch(DOC_URL,"BACKED_OPENAPI_V2_SPEC",R/"docs"/"OPENAPI_V2_SPEC.raw.json")
 ledger.append(doc)
 if ds is not None:
  schema_report.update({"status":"PASS" if isinstance(ds,dict) and ds.get("paths") else "PARTIAL","openapi":ds.get("openapi"),"api_version":(ds.get("info") or {}).get("version"),"title":(ds.get("info") or {}).get("title"),"servers":ds.get("servers") or [],"path_count":len(ds.get("paths") or {})})
  put("docs/OPENAPI_V2_PROJECTION.json",schema_report)
 else:
  schema_report["error"]="Official OpenAPI spec did not return a JSON body; no metadata endpoint was called without schema recovery."
  put("docs/OPENAPI_V2_PROJECTION.json",schema_report)
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger})
  put("E_METADATA_TRANSPORT_REPORT.json",{"id":"TQQQ_STEP01A_E_REPORT","status":"PARTIAL_SCHEMA_UNAVAILABLE","docs":schema_report,"entries":ledger,"no_market_data_endpoint_called":True})
  print(json.dumps({"status":"PARTIAL_SCHEMA_UNAVAILABLE","docs":doc}));return
 base=build_base(ds);paths={};ops={}
 for key,suffix in ALLOWED_SUFFIXES.items():
  p,op=find_path(ds,suffix)
  if p:paths[key]=p;ops[key]=op
 missing=[k for k in ALLOWED_SUFFIXES if k not in paths]
 schema_report.update({"api_base_url":base,"resolved_paths":paths,"missing_paths":missing,"network_parameters":{k:[x.get("name") for x in get_params(ops.get(k))] for k in ops}})
 put("docs/OPENAPI_V2_PROJECTION.json",schema_report)
 if missing:
  report={"id":"TQQQ_STEP01A_E_REPORT","status":"PARTIAL_SCHEMA_PATHS_MISSING","docs":schema_report,"entries":ledger,"no_market_data_endpoint_called":True}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"],"missing":missing}));return
 def request_key(key,params=None,tag=None):
  path=paths[key].replace("{symbol}",urllib.parse.quote("TQQQx",safe=""))
  url=build_url(base,path,params)
  label=tag or key.upper()
  item,obj=fetch(url,label,R/"raw"/(label+".raw.json"));ledger.append(item)
  time.sleep(0.15)
  return item,obj
 asset_item,asset=request_key("asset",tag="BACKED_ASSET_TQQQX")
 networks=find_networks(asset) if asset is not None else []
 network_param_available=any(x.get("name")=="network" for x in get_params(ops["multiplier"]))
 def call_multiplier(key,prefix):
  paramspec=get_params(ops[key]);has_network=any(x.get("name")=="network" for x in paramspec)
  if has_network and networks:
   for net in networks:
    request_key(key,{"network":net},prefix+"_"+urllib.parse.quote(net,safe="").replace("%","_"))
  else:
   request_key(key,tag=prefix)
 call_multiplier("multiplier","BACKED_MULTIPLIER_TQQQX")
 call_multiplier("multiplier_history","BACKED_MULTIPLIER_HISTORY_TQQQX")
 def call_actions(key,label):
  paramspec=get_params(ops[key]);q={}
  if any(x.get("name")=="symbol" for x in paramspec):q["symbol"]="TQQQx"
  request_key(key,q,label)
 call_actions("corporate_actions_history","BACKED_CORPORATE_ACTIONS_HISTORY")
 call_actions("corporate_actions_upcoming","BACKED_CORPORATE_ACTIONS_UPCOMING")
 ok=sum(1 for x in ledger if x.get("http_status")==200 and x.get("raw_sha256"))
 all_endpoints={k:any((x.get("id","").startswith(prefix)) and x.get("http_status")==200 for x in ledger) for k,prefix in [("asset","BACKED_ASSET_TQQQX"),("multiplier","BACKED_MULTIPLIER_TQQQX"),("multiplier_history","BACKED_MULTIPLIER_HISTORY_TQQQX"),("corporate_actions_history","BACKED_CORPORATE_ACTIONS_HISTORY"),("corporate_actions_upcoming","BACKED_CORPORATE_ACTIONS_UPCOMING")]}
 report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","created_at_utc":utc(),"status":"PASS_METADATA_RECEIPTS" if all(all_endpoints.values()) else "PARTIAL_METADATA_RECEIPTS","provider":"Backed xStocks","api_version":schema_report.get("api_version"),"api_base_url":base,"symbol":"TQQQx","endpoints":all_endpoints,"networks_reported_by_asset_metadata":networks,"network_parameter_documented":network_param_available,"docs":schema_report,"successful_http_200_receipts":ok,"receipt_count":len(ledger),"receipts":ledger,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED","parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA}
 put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","created_at_utc":utc(),"entries":ledger})
 put("E_METADATA_TRANSPORT_REPORT.json",report)
 print(json.dumps({"status":report["status"],"http200":ok,"receipt_count":len(ledger),"endpoints":all_endpoints,"networks":networks}))
if "--self-test" in sys.argv:
 assert len(ALLOWED_SUFFIXES)==5 and all("/price-data" not in x for x in ALLOWED_SUFFIXES.values())
 assert sha(b"abc")=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
 print(json.dumps({"id":"E_PYTHON_SELF_TEST","status":"PASS","passed":2,"failed":0,"synthetic":True}))
elif "--fetch" in sys.argv:main()
else:raise SystemExit("Use --self-test or --fetch")
