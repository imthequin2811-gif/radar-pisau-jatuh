#!/usr/bin/env python3
import datetime,hashlib,json,pathlib,re,sys,time,urllib.error,urllib.parse,urllib.request
R=pathlib.Path("e-artifacts");(R/"raw").mkdir(parents=True,exist_ok=True);(R/"parsed").mkdir(parents=True,exist_ok=True);(R/"docs").mkdir(parents=True,exist_ok=True)
DOCS_PAGE="https://api.backed.fi/api-docs/v2/"
PARENT_D_SHA="bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16"
PARENT_D_PACKAGE_SHA="2768b7bfe7d58f858cba25dc705248c4ab249b2faf0d23453a69a9fbff6ef6c0"
ALLOWED_SUFFIXES={"asset":"/public/assets/{symbol}","multiplier":"/public/assets/{symbol}/multiplier","multiplier_history":"/public/assets/{symbol}/multiplier/history","corporate_actions_history":"/public/corporate-actions/history","corporate_actions_upcoming":"/public/corporate-actions/upcoming"}
FORBIDDEN=["/price-data","/trades","/issuance","/redemption","/orders","/order"]
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z")
def sha(b):return hashlib.sha256(b).hexdigest()
def put(p,x):(R/p).write_text(json.dumps(x,indent=2)+"\n")
def safe_headers(h):
 return {k:v for k,v in h.items() if k.lower() not in ("set-cookie","cookie","authorization","proxy-authorization")}
def fetch(url,label,raw_path,accept="application/json"):
 start=utc();req=urllib.request.Request(url,method="GET",headers={"Accept":accept,"User-Agent":"TQQQ-STEP01A-E-READONLY/1.1"})
 status=None;headers={};body=None;err=None;final_url=url
 try:
  with urllib.request.urlopen(req,timeout=25) as resp:
   status=getattr(resp,"status",None);headers=safe_headers(resp.headers);body=resp.read();final_url=resp.geturl()
 except urllib.error.HTTPError as e:
  status=e.code;headers=safe_headers(e.headers or {});body=e.read();final_url=e.geturl()
 except Exception as e:err={"type":type(e).__name__,"message":str(e)[:500]}
 end=utc()
 item={"id":label,"method":"GET","request_url":url,"final_url":final_url,"request_started_at_utc":start,"request_completed_at_utc":end,"local_receipt_at_utc":end,"http_status":status,"response_headers":headers,"headers_redacted":True,"raw_file":None,"raw_bytes":None,"raw_sha256":None,"parse_status":"NO_BODY","network_error":err,"classification":"NO_PROVIDER_RESPONSE" if body is None else ("HTTP_RESPONSE_RECEIVED" if status==200 else "HTTP_ERROR_RESPONSE_RECEIVED")}
 parsed=None
 if body is not None:
  raw_path=pathlib.Path(raw_path);raw_path.parent.mkdir(parents=True,exist_ok=True);raw_path.write_bytes(body)
  item["raw_file"]=raw_path.relative_to(R).as_posix();item["raw_bytes"]=len(body);item["raw_sha256"]=sha(body)
  try:
   parsed=json.loads(body.decode("utf-8"));item["parse_status"]="JSON_PASS"
   pp=R/"parsed"/(label+".json");pp.write_text(json.dumps(parsed,indent=2)+"\n");item["parsed_file"]=pp.relative_to(R).as_posix()
  except Exception as e:
   item["parse_status"]="JSON_PARSE_FAIL";item["parse_error"]=str(e)[:300]
 return item,parsed,body
def get_params(op):return [x for x in (op or {}).get("parameters",[]) if x.get("in")=="query"]
def find_path(spec,suffix):
 for p,v in spec.get("paths",{}).items():
  if p.rstrip("/").endswith(suffix):return p,v.get("get",{})
 return None,None
def build_base(spec):
 servers=spec.get("servers") or []
 if servers and servers[0].get("url"):return servers[0]["url"].rstrip("/")
 return "https://api.backed.fi/api/v2"
def build_url(base,path,params=None):
 p=path
 if "/api/v2" not in base and not p.lstrip("/").startswith("api/v2/"):p="/api/v2/"+p.lstrip("/")
 if "/api/v2" in base and p.lstrip("/").startswith("api/v2/"):p="/"+p.lstrip("/")[len("api/v2/"):]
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
       for kk in ("network","networkName","name","chain","chainId"):
        if isinstance(y.get(kk),(str,int)):found.append(str(y[kk]));break
    walk(v)
  elif isinstance(x,list):
   for y in x:walk(y)
 walk(obj);return sorted(set(found))
def main():
 ledger=[]
 schema={"id":"BACKED_XSTOCKS_API_V2_SCHEMA","docs_page":DOCS_PAGE,"retrieved_at_utc":utc(),"status":"NOT_RETRIEVED"}
 page_item,page_obj,page_body=fetch(DOCS_PAGE,"BACKED_SWAGGER_DOCS_PAGE",R/"docs"/"SWAGGER_DOCS_PAGE.raw.html","text/html")
 ledger.append(page_item)
 if page_body is None:
  schema["error"]="Official docs page unavailable; no spec or metadata endpoint called."
  put("docs/OPENAPI_V2_PROJECTION.json",schema)
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_DOCS_PAGE_UNAVAILABLE","docs":schema,"schema_discovery":{},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"]}));return
 html=page_body.decode("utf-8","replace")
 sm=re.search(r'<script[^>]+src=["\']([^"\']*swagger-ui-init\.js[^"\']*)["\']',html,re.I)
 if not sm:
  schema["error"]="Docs page contained no swagger-ui-init.js reference; no guessed spec URL or metadata endpoint used."
  put("docs/OPENAPI_V2_PROJECTION.json",schema)
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_SCHEMA_DISCOVERY_NO_INIT_REFERENCE","docs":schema,"schema_discovery":{"docs_html_sha256":page_item.get("raw_sha256")},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"]}));return
 init_url=urllib.parse.urljoin(DOCS_PAGE,sm.group(1))
 if urllib.parse.urlparse(init_url).scheme!="https" or urllib.parse.urlparse(init_url).hostname!="api.backed.fi":
  schema["error"]="Swagger init reference is not same-origin HTTPS; rejected."
  put("docs/OPENAPI_V2_PROJECTION.json",schema)
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_SCHEMA_DISCOVERY_ORIGIN_REJECTED","docs":schema,"schema_discovery":{"init_url":init_url},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"]}));return
 init_item,_,init_body=fetch(init_url,"BACKED_SWAGGER_UI_INIT",R/"docs"/"SWAGGER_UI_INIT.raw.js","text/javascript")
 ledger.append(init_item)
 if init_body is None:
  schema["error"]="Swagger init script not retrieved; no spec URL guessed."
  spec_url=None;init_text=""
 else:
  init_text=init_body.decode("utf-8","replace")
  candidates=[]
  for pat in (r'(?i)\burl\s*:\s*["\']([^"\']+)["\']',r'(?i)\bconfigUrl\s*:\s*["\']([^"\']+)["\']'):
   candidates.extend(re.findall(pat,init_text))
  candidates=[urllib.parse.urljoin(init_url,x) for x in candidates if re.search(r'(openapi|swagger|spec|\.json)',x,re.I)]
  spec_url=next((x for x in candidates if urllib.parse.urlparse(x).scheme=="https" and urllib.parse.urlparse(x).hostname=="api.backed.fi"),None)
 if not spec_url:
  schema["error"]="No same-origin HTTPS OpenAPI JSON URL found in the official Swagger UI init configuration; no metadata endpoint called."
  put("docs/OPENAPI_V2_PROJECTION.json",schema)
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_SCHEMA_URL_NOT_DISCOVERED","docs":schema,"schema_discovery":{"init_url":init_url,"init_sha256":init_item.get("raw_sha256"),"url_candidates":candidates if init_body is not None else []},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"]}));return
 spec_item,ds,spec_body=fetch(spec_url,"BACKED_OPENAPI_SPEC_FROM_UI_CONFIG",R/"docs"/"OPENAPI_SPEC.raw.json")
 ledger.append(spec_item)
 if not isinstance(ds,dict) or not ds.get("paths"):
  schema.update({"status":"NOT_RETRIEVED","spec_url":spec_url,"error":"Swagger UI configured URL did not return an OpenAPI JSON object with paths."})
  put("docs/OPENAPI_V2_PROJECTION.json",schema)
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_SCHEMA_UNAVAILABLE","docs":schema,"schema_discovery":{"init_url":init_url,"spec_url":spec_url,"init_sha256":init_item.get("raw_sha256")},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"],"spec_url":spec_url}));return
 base=build_base(ds);paths={};ops={}
 for key,suffix in ALLOWED_SUFFIXES.items():
  p,op=find_path(ds,suffix)
  if p:paths[key]=p;ops[key]=op
 missing=[k for k in ALLOWED_SUFFIXES if k not in paths]
 schema.update({"status":"PASS","spec_url":spec_url,"openapi":ds.get("openapi"),"api_version":(ds.get("info") or {}).get("version"),"title":(ds.get("info") or {}).get("title"),"servers":ds.get("servers") or [],"path_count":len(ds.get("paths") or {}),"api_base_url":base,"resolved_paths":paths,"missing_paths":missing,"network_parameters":{k:[x.get("name") for x in get_params(ops.get(k))] for k in ops}})
 put("docs/OPENAPI_V2_PROJECTION.json",schema)
 if missing:
  report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","status":"PARTIAL_SCHEMA_PATHS_MISSING","docs":schema,"schema_discovery":{"init_url":init_url,"spec_url":spec_url},"entries":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
  put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report);print(json.dumps({"status":report["status"],"missing":missing}));return
 def request_key(key,params=None,tag=None):
  path=paths[key].replace("{symbol}",urllib.parse.quote("TQQQx",safe=""))
  if "{network}" in path:
   if not params or "network" not in params:raise RuntimeError("network_path_parameter_unresolved:"+key)
   path=path.replace("{network}",urllib.parse.quote(str(params["network"]),safe=""));params={k:v for k,v in params.items() if k!="network"}
  url=build_url(base,path,params);label=tag or key.upper()
  item,obj,_=fetch(url,label,R/"raw"/(label+".raw.json"));ledger.append(item);time.sleep(0.15);return item,obj
 _,asset=request_key("asset",tag="BACKED_ASSET_TQQQX")
 networks=find_networks(asset) if asset is not None else []
 def call_multiplier(key,prefix):
  paramspec=get_params(ops[key]);has_network=any(x.get("name")=="network" for x in paramspec) or "{network}" in paths[key]
  if has_network and networks:
   for net in networks:request_key(key,{"network":net},prefix+"_"+urllib.parse.quote(net,safe="").replace("%","_"))
  else:request_key(key,tag=prefix)
 call_multiplier("multiplier","BACKED_MULTIPLIER_TQQQX")
 call_multiplier("multiplier_history","BACKED_MULTIPLIER_HISTORY_TQQQX")
 def call_actions(key,label):
  paramspec=get_params(ops[key]);q={}
  if any(x.get("name")=="symbol" for x in paramspec):q["symbol"]="TQQQx"
  request_key(key,q,label)
 call_actions("corporate_actions_history","BACKED_CORPORATE_ACTIONS_HISTORY")
 call_actions("corporate_actions_upcoming","BACKED_CORPORATE_ACTIONS_UPCOMING")
 all_endpoints={k:any(x.get("id","").startswith(prefix) and x.get("http_status")==200 for x in ledger) for k,prefix in [("asset","BACKED_ASSET_TQQQX"),("multiplier","BACKED_MULTIPLIER_TQQQX"),("multiplier_history","BACKED_MULTIPLIER_HISTORY_TQQQX"),("corporate_actions_history","BACKED_CORPORATE_ACTIONS_HISTORY"),("corporate_actions_upcoming","BACKED_CORPORATE_ACTIONS_UPCOMING")]}
 ok=sum(1 for x in ledger if x.get("http_status")==200 and x.get("raw_sha256"))
 report={"id":"TQQQ_STEP01A_E_METADATA_TRANSPORT_REPORT","created_at_utc":utc(),"status":"PASS_METADATA_RECEIPTS" if all(all_endpoints.values()) else "PARTIAL_METADATA_RECEIPTS","provider":"Backed xStocks","api_version":schema.get("api_version"),"api_base_url":base,"symbol":"TQQQx","endpoints":all_endpoints,"networks_reported_by_asset_metadata":networks,"docs":schema,"schema_discovery":{"init_url":init_url,"spec_url":spec_url},"successful_http_200_receipts":ok,"receipt_count":len(ledger),"receipts":ledger,"parent_D_checkpoint_sha256":PARENT_D_SHA,"parent_D_package_sha256":PARENT_D_PACKAGE_SHA,"no_api_key":True,"no_price_data_endpoint_called":True,"no_trading_or_order_endpoint_called":True,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED"}
 put("RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_E_RECEIPT_LEDGER","created_at_utc":utc(),"entries":ledger});put("E_METADATA_TRANSPORT_REPORT.json",report)
 print(json.dumps({"status":report["status"],"http200":ok,"receipt_count":len(ledger),"endpoints":all_endpoints,"networks":networks,"spec_url":spec_url}))
if "--self-test" in sys.argv:
 assert len(ALLOWED_SUFFIXES)==5 and all("/price-data" not in x for x in ALLOWED_SUFFIXES.values())
 assert sha(b"abc")=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
 print(json.dumps({"id":"E_PYTHON_SELF_TEST","status":"PASS","passed":2,"failed":0,"synthetic":True}))
elif "--fetch" in sys.argv:main()
else:raise SystemExit("Use --self-test or --fetch")
