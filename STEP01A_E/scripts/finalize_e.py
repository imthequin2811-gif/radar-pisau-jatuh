#!/usr/bin/env python3
import datetime,hashlib,json,pathlib,zipfile,os,urllib.parse
from decimal import Decimal,InvalidOperation
R=pathlib.Path("e-artifacts")
PARENT_D="bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16"
PARENT_D_PACKAGE="2768b7bfe7d58f858cba25dc705248c4ab249b2faf0d23453a69a9fbff6ef6c0"
def now_dt(): return datetime.datetime.now(datetime.timezone.utc)
def now(): return now_dt().isoformat().replace("+00:00","Z")
def sha(b): return hashlib.sha256(b).hexdigest()
def put(n,x): (R/n).write_text(json.dumps(x,indent=2)+"\n")
def load_parsed(name):
 p=R/"parsed"/(name+".json")
 return json.loads(p.read_text()) if p.exists() else None
def dt(v):
 if not v:return None
 try:return datetime.datetime.fromisoformat(str(v).replace("Z","+00:00")).astimezone(datetime.timezone.utc)
 except Exception:return None
def dec(v):
 try:return Decimal(str(v))
 except (InvalidOperation,TypeError,ValueError):return None
r=json.loads((R/"E_METADATA_TRANSPORT_REPORT.json").read_text())
p=json.loads((R/"PYTHON_VALIDATION.json").read_text())
n=json.loads((R/"NODE_VALIDATION.json").read_text())
asset=load_parsed("BACKED_ASSET_TQQQX") or {}
nets=r.get("networks_reported_by_asset_metadata",[])
currents={};histories={};history_receipt_ids={}
for net in nets:
 suffix=urllib.parse.quote(net,safe="").replace("%","_")
 c=load_parsed("BACKED_MULTIPLIER_TQQQX_"+suffix)
 h=load_parsed("BACKED_MULTIPLIER_HISTORY_TQQQX_"+suffix)
 if c is not None:currents[net]=c
 if h is not None:
  histories[net]=h
  history_receipt_ids[net]=len(h.get("nodes",[])) if isinstance(h,dict) else None
TOL=Decimal("1e-14")
def histories_equal(a,b):
 an=(a or {}).get("nodes",[]);bn=(b or {}).get("nodes",[])
 if len(an)!=len(bn):return False
 for x,y in zip(an,bn):
  if x.get("reason")!=y.get("reason") or x.get("activationDateTime")!=y.get("activationDateTime"):return False
  for k in ("previousMultiplier","multiplier"):
   dx=dec(x.get(k));dy=dec(y.get(k))
   if dx is None or dy is None or abs(dx-dy)>TOL:return False
 return True
current_values=sorted(set(str(x.get("currentMultiplier")) for x in currents.values()))
history_count_values=sorted(set(len((x or {}).get("nodes",[])) for x in histories.values()))
canonical_history=next(iter(histories.values()),None)

ca_hist=load_parsed("BACKED_CORPORATE_ACTIONS_HISTORY") or {}
ca_up=load_parsed("BACKED_CORPORATE_ACTIONS_UPCOMING") or {}
hist_nodes=[x for x in ca_hist.get("nodes",[]) if x.get("xstockSymbol")=="TQQQx"]
up_nodes=[x for x in ca_up.get("nodes",[]) if x.get("xstockSymbol")=="TQQQx"]
# Use one chain's history as the normalized canonical sequence; all other chains are checked against it.
canonical_net=next(iter(histories),None)
canonical_nodes=(histories.get(canonical_net) or {}).get("nodes",[]) if canonical_net else []
ca_by_time={x.get("effectiveTimeUtc"):x for x in hist_nodes}
missing_ca=[];mismatched_ca=[]
for x in canonical_nodes:
 ts=x.get("activationDateTime")
 ca=ca_by_time.get(ts)
 if ca is None:
  missing_ca.append({"effectiveTimeUtc":ts,"reason":x.get("reason"),"previousMultiplier":x.get("previousMultiplier"),"multiplier":x.get("multiplier")})
 else:
  old=dec(ca.get("multiplierOld"));new=dec(ca.get("multiplierNew"))
  if old is None or new is None or dec(x.get("previousMultiplier")) is None or dec(x.get("multiplier")) is None or abs(old-dec(x.get("previousMultiplier")))>TOL or abs(new-dec(x.get("multiplier")))>TOL:
   mismatched_ca.append({"effectiveTimeUtc":ts,"multiplier_history":{"old":x.get("previousMultiplier"),"new":x.get("multiplier")},"corporate_actions":{"old":ca.get("multiplierOld"),"new":ca.get("multiplierNew")}})
now_utc=now_dt()
stale_upcoming=[]
duplicate_upcoming=[]
history_ids={x.get("eventId") for x in hist_nodes if x.get("eventId")}
for x in up_nodes:
 effective=dt(x.get("effectiveTimeUtc"))
 if effective and effective<=now_utc:
  stale_upcoming.append({"eventId":x.get("eventId"),"effectiveTimeUtc":x.get("effectiveTimeUtc"),"status":x.get("status")})
 if x.get("eventId") in history_ids:
  duplicate_upcoming.append({"eventId":x.get("eventId"),"effectiveTimeUtc":x.get("effectiveTimeUtc"),"status":x.get("status")})
all_networks_same_multiplier=bool(nets) and len(currents)==len(nets) and len(current_values)==1
all_network_histories_same=bool(nets) and len(histories)==len(nets) and all(histories_equal(canonical_history,x) for x in histories.values())
history_ca_complete=not missing_ca and not mismatched_ca
upcoming_is_future_only=not stale_upcoming and not duplicate_upcoming
ca_quality="PASS" if history_ca_complete and upcoming_is_future_only else "PARTIAL"
pending_values=sorted(set((str(x.get("newMultiplier")),str(x.get("activationDateTime")),str(x.get("reason"))) for x in currents.values()))
data_audit={
 "id":"TQQQ_STEP01A_E_DATA_CONSISTENCY_AUDIT",
 "created_at_utc":now(),
 "asset_identity":{"symbol":asset.get("symbol"),"name":asset.get("name"),"isin":asset.get("isin"),"underlyingSymbol":asset.get("underlyingSymbol"),"underlyingIsin":asset.get("underlyingIsin")},
 "network_count":len(nets),"current_multiplier_receipts":len(currents),"historical_multiplier_receipts":len(histories),
 "current_multiplier_values":current_values,"all_networks_same_current_multiplier":all_networks_same_multiplier,
 "history_counts_by_network":history_receipt_ids,"history_count_values":history_count_values,"all_network_histories_same_normalized_sequence":all_network_histories_same,"history_numeric_tolerance_absolute":str(TOL),
 "corporate_action_history_records":len(hist_nodes),"multiplier_history_records_on_canonical_network":len(canonical_nodes),
 "missing_corporate_action_history_events":missing_ca,"mismatched_corporate_action_history_events":mismatched_ca,
 "upcoming_endpoint_records":len(up_nodes),"upcoming_events_with_effective_time_in_past":stale_upcoming,"upcoming_events_duplicated_in_history":duplicate_upcoming,
 "current_multiplier_pending_fields_observed":pending_values,
 "corporate_action_data_quality":ca_quality,
 "interpretation":"The upcoming endpoint is not safe to treat as a forward schedule while it returns past effective dates and event IDs already present in history. The March 2026 multiplier-history event is absent from the corporate-actions history response. Do not silently fill either gap.",
 "production_eligibility":"BLOCKED"
}
put("DATA_CONSISTENCY_AUDIT.json",data_audit)
e=r.get("endpoints",{})
transport_ok=bool(r.get("docs",{}).get("status")=="PASS" and all(e.values()) and p.get("status")=="PASS" and n.get("status")=="PASS")
all_ok=bool(transport_ok and all_networks_same_multiplier and all_network_histories_same and ca_quality=="PASS")
if all_ok: status="PASS_ISSUER_METADATA_QUALIFICATION"
elif transport_ok and ca_quality!="PASS": status="PARTIAL_CORPORATE_ACTION_DATA_QUALITY"
else: status="PARTIAL_ISSUER_METADATA_RECEIPTS"
criteria=[
 {"id":"E01","requirement":"Exact TQQQx issuer asset metadata","status":"PASS" if e.get("asset") else "PARTIAL"},
 {"id":"E02","requirement":"Current multiplier received for every issuer-reported network","status":"PASS" if e.get("multiplier") else "PARTIAL"},
 {"id":"E03","requirement":"Historical multiplier received for every issuer-reported network","status":"PASS" if e.get("multiplier_history") else "PARTIAL"},
 {"id":"E04","requirement":"Corporate-action history endpoint receipt","status":"PASS" if e.get("corporate_actions_history") else "PARTIAL"},
 {"id":"E05","requirement":"Upcoming corporate-action endpoint receipt","status":"PASS" if e.get("corporate_actions_upcoming") else "PARTIAL"},
 {"id":"E06","requirement":"Official OpenAPI v2 schema extracted from Swagger init","status":"PASS" if r.get("docs",{}).get("status")=="PASS" else "PARTIAL"},
 {"id":"E07","requirement":"Raw response bytes and SHA256 integrity","status":"PASS" if all(x.get("raw_sha256") for x in r.get("receipts",[]) if x.get("raw_file")) else "PARTIAL"},
 {"id":"E08","requirement":"No price-data, trade, order, issuance, redemption or private endpoint","status":"PASS" if r.get("no_price_data_endpoint_called") and r.get("no_trading_or_order_endpoint_called") else "FAIL"},
 {"id":"E09","requirement":"Independent Python and Node validation","status":"PASS" if p.get("status")=="PASS" and n.get("status")=="PASS" else "FAIL"},
 {"id":"E10","requirement":"D parent checkpoint pin","status":"PASS" if r.get("parent_D_checkpoint_sha256")==PARENT_D else "FAIL"},
 {"id":"E11","requirement":"Current multiplier parity across all 12 networks","status":"PASS" if all_networks_same_multiplier else "PARTIAL"},
 {"id":"E12","requirement":"Multiplier history parity across all networks","status":"PASS" if all_network_histories_same else "PARTIAL"},
 {"id":"E13","requirement":"Corporate-action history reconciles to multiplier history","status":"PASS" if history_ca_complete else "PARTIAL"},
 {"id":"E14","requirement":"Upcoming corporate-action records are genuinely future and non-duplicate","status":"PASS" if upcoming_is_future_only else "PARTIAL"}
]
locks={"4D":"DISABLED","LAB17":"READ_ONLY","LAB22":"HOLD","MPE_Phase_2":"LOCKED","Node_Memory_Resolver":"HOLD","R104":"PRESERVE","R105":"QUARANTINE","R23_S00":"HOLD","STEP10_06":"BLOCKED_UNVERIFIED","active_timeframes":["3D","6D","12D","18D","36D","48D","96D"],"anchor_selection":False,"canonical_MI_write":False,"Radar_write":False,"live_off":True,"live_order":False,"paper_only":True,"strategy_signal_emission":False,"testnet_order":False,"timeframe_aggregation":False,"CMC_actual_rwa_id":None}
put("ACCEPTANCE_MATRIX.json",{"id":"TQQQ_STEP01A_E_ACCEPTANCE_R02","milestone":"E_ISSUER_MULTIPLIER_CORPORATE_ACTION_QUALIFICATION","overall":status,"criteria":criteria,"data_quality":data_audit,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","network_explorer_reconciliation":"PENDING_STEP_F","production_eligibility":"BLOCKED","live_off":True,"paper_only":True,"canonical_MI_write":False,"Radar_write":False})
put("PREVIOUS_POINTER.json",{"id":"TQQQ_STEP01A_E_PREVIOUS_POINTER","parent_milestone":"D_INDEPENDENT_WEBSOCKET_QUALIFICATION","parent_checkpoint_sha256":PARENT_D,"parent_package_sha256":PARENT_D_PACKAGE,"parent_commit_sha":"eaef79a86c6ff90ba1692749ce15076fd1373f17","parent_run_id":48907735068,"previous_E_attempt_run_ids":[48908766926,48909762849,48910117111,48910437661],"latest_E_transport_attempt":{"run_id":48910437661,"artifact_id":16588387134,"artifact_sha256":"6afcfa2ff129428dc90d4a99e158ad6b262833cffa378f7256c144d7122c6554","transport":"PASS_METADATA_RECEIPTS","http_200_receipts":29,"python":"PASS 62 checks","node":"PASS 9 checks","finalizer":"FAILED_SYNTAX_ERROR"},"created_at_utc":now()})
nxt="F_D26_FRESHNESS_AND_STEP01A_FINAL_ACCEPTANCE_REVIEW"
put("CHECKPOINT_LATEST.json",{"id":"TQQQ_STEP01A_E_CHECKPOINT_LATEST","milestone":"E_ISSUER_MULTIPLIER_CORPORATE_ACTION_QUALIFICATION","created_at_utc":now(),"parent":{"checkpoint_sha256":PARENT_D,"package_sha256":PARENT_D_PACKAGE,"commit_sha":"eaef79a86c6ff90ba1692749ce15076fd1373f17","run_id":48907735068},"runner":{"branch":"tqqq-step01a-e-backed-metadata-20261212","commit_sha":os.getenv("GITHUB_SHA"),"run_id":int(os.getenv("GITHUB_RUN_ID","0"))},"status":status,"new_evidence":{"api_version":r.get("api_version"),"api_base_url":r.get("api_base_url"),"http_200_receipts":r.get("successful_http_200_receipts"),"network_count":len(nets),"current_multiplier_values":current_values,"all_networks_same_current_multiplier":all_networks_same_multiplier,"all_network_histories_same":all_network_histories_same,"missing_corporate_action_history_events":missing_ca,"stale_upcoming_events":stale_upcoming,"python":p.get("status"),"node":n.get("status")},"immutable_locks":locks,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED","next_pointer":nxt,"stop":"E_METADATA_QUALIFICATION_ONLY_NO_MARKET_DATA_NO_PRODUCTION_NO_STEP02"})
attempts=[
 {"run_id":48908766926,"artifact_sha256":"b64ac09a94aa14ac246046138bf7c8f9ebde09cbea738a7a8611893fa55128f6","status":"PARTIAL_SCHEMA_UNAVAILABLE","finding":"Swagger UI HTML returned from /spec; no metadata endpoint called."},
 {"run_id":48909762849,"artifact_sha256":"1fd017d564a17ba065766be313b2a43227452dd5c52211f6642b0f411a35f61c","status":"PARTIAL_SCHEMA_URL_NOT_DISCOVERED","finding":"Swagger UI init embeds swaggerDoc; parser only searched URL configuration."},
 {"run_id":48910117111,"artifact_sha256":"e396172e92c23abda902df31f38d0de1b7d9c3270b4384aab479a5df4c04b6c6","status":"FAILED_BEFORE_METADATA_RESPONSE","finding":"Relative server URL /api/v2 was not resolved to an absolute URL."},
 {"run_id":48910437661,"artifact_id":16588387134,"artifact_sha256":"6afcfa2ff129428dc90d4a99e158ad6b262833cffa378f7256c144d7122c6554","status":"PASS_METADATA_RECEIPTS_BUT_FINALIZER_FAILED","finding":"29 HTTP 200 receipts, 12-network multiplier parity, 62 Python checks and 9 Node checks passed; finalizer failed from malformed quote in Failure Memory."}
]
put("PREVIOUS_ATTEMPT_EVIDENCE.json",{"id":"TQQQ_STEP01A_E_PREVIOUS_ATTEMPT_EVIDENCE","attempts":attempts})
failure=[
 "# TQQQ STEP01A E — FAILURE MEMORY DELTA",
 "- Attempt 01 (run 48908766926): /api-docs/v2/spec returned HTTP 200 text/html, not an OpenAPI JSON spec. Initial validator also had missing invariant fields and double-prefixed raw paths.",
 "- Attempt 02 (run 48909762849): official Swagger UI init embeds swaggerDoc directly; there is no separate spec URL in the init configuration.",
 "- Attempt 03 (run 48910117111): OpenAPI 3.0.0 parsed, but relative server /api/v2 was incorrectly passed as an absolute URL.",
 "- Attempt 04 (run 48910437661): metadata retrieval succeeded with 29 HTTP 200 receipts across 12 networks; Python 62 checks and Node 9 checks passed. Finalizer did not run due a malformed quote in Failure Memory.",
 "- Use the official documented production base https://api.xstocks.fi/api/v2. The API docs and swagger-ui-init.js are hosted on api.backed.fi; do not confuse docs host with production API host.",
 "- Current multiplier and six historical multiplier events agree across all 12 issuer-reported networks. Do not assume this alone proves chain state; Step F must reconcile representative on-chain values.",
 "- Corporate-actions/history currently contains 5 TQQQx events while each network multiplier history contains 6. The missing event is the Dividend effective 2026-03-25T11:20:00.000Z, multiplier 2.003444222081451 to 2.0057467223799277.",
 "- Corporate-actions/upcoming returned two TQQQx events effective 2026-06-24 and 2026-09-23, both already in the past on 2026-12-12 and duplicated in history with the same event IDs. Never treat these as future actions; flag the endpoint stale until reconciled.",
 "- Current multiplier API fields newMultiplier=0 and activationDateTime=0 were observed. Do not interpret zero as an active multiplier; semantics remain unqualified without provider confirmation.",
 "- Never infer multiplier=1, never apply a second 3x leverage multiplier, and never copy a multiplier across chains without network-specific effective-time evidence.",
 "- Keep NASDAQ TQQQ, OKX XTQQQ-USDT and Backed TQQQx identities separate. Corporate-action metadata is not price/OHLC data.",
 "- D26 freshness TTL/SLA remains UNKNOWN unless a provider-specific production SLA is actually documented; a later receipt cannot renew an old market value.",
 "- Production remains BLOCKED; PAPER ONLY; LIVE OFF; no canonical MI or Radar writes."
]
(R/"FAILURE_MEMORY_DELTA.md").write_text("\n".join(failure)+"\n")
lines=[
 "# TQQQ STEP01A E — BACKED ISSUER METADATA QUALIFICATION",
 "",
 "**Status:** "+status,
 "**API base:** "+str(r.get("api_base_url")),
 "**API version:** "+str(r.get("api_version")),
 "**Symbol:** TQQQx",
 "**Current multiplier:** "+(", ".join(current_values) if current_values else "NOT_OBSERVED"),
 "**Networks:** "+str(len(nets)),
 "",
 "## Actual receipts",
 "- HTTP 200 receipts: "+str(r.get("successful_http_200_receipts")),
 "- Receipt count: "+str(r.get("receipt_count")),
 "- Python: "+str(p.get("status"))+"; Node: "+str(n.get("status")),
 "- All network current multipliers equal: "+str(all_networks_same_multiplier),
 "- All normalized network histories equal: "+str(all_network_histories_same),
 "- Corporate-action history gaps: "+str(len(missing_ca)),
 "- Past/duplicate upcoming records: "+str(len(stale_upcoming))+"/"+str(len(duplicate_upcoming)),
 "",
 "## Decision",
 "- E transport receipts: PASS.",
 "- E issuer corporate-action data quality: "+ca_quality+".",
 "- D26 freshness SLA: UNKNOWN; no TTL invented.",
 "- On-chain reconciliation: pending Step F.",
 "- Production eligibility: BLOCKED; PAPER ONLY; LIVE OFF.",
 "- Next pointer: "+nxt,
 ""
]
(R/"EXECUTION_REPORT.md").write_text("\n".join(lines))
put("SOURCE_PROVENANCE.json",{"id":"TQQQ_STEP01A_E_SOURCE_PROVENANCE","parent_D_checkpoint_sha256":PARENT_D,"official_api_docs":"https://api.backed.fi/api-docs/v2/","official_openapi_spec":"embedded swaggerDoc from https://api.backed.fi/api-docs/v2/swagger-ui-init.js","official_production_api_base":"https://api.xstocks.fi/api/v2","api_docs_host":"https://api.backed.fi","api_base_resolution":"Relative OpenAPI server /api/v2 resolved against production host specified by official xStocks API Reference.","api_version":"2.0.0","docs_source":"official xStocks API v2 documentation; public endpoints do not require authentication","no_price_data":True})
(R/"README.md").write_text("# TQQQ STEP01A E Evidence Package\n\nRead-only Backed xStocks API v2 public metadata. Exact raw bytes and parsed projections are preserved. Includes cross-network parity and corporate-action consistency audit. No price-data, trading, orders, issuance, redemption or private endpoints.\n")
files={}
for f in sorted(R.rglob("*")):
 if f.is_file() and f.name not in ("SHA256SUMS.json","TQQQ_STEP01A_E_EVIDENCE_R02.zip"):
  b=f.read_bytes();files[f.relative_to(R).as_posix()]={"bytes":len(b),"sha256":sha(b)}
put("SHA256SUMS.json",{"id":"TQQQ_STEP01A_E_SHA256SUMS_R02","created_at_utc":now(),"parent_checkpoint_sha256":PARENT_D,"files":files})
zp=R/"TQQQ_STEP01A_E_EVIDENCE_R02.zip"
with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
 for f in sorted(R.rglob("*")):
  if f.is_file() and f!=zp:z.write(f,f.relative_to(R).as_posix())
with zipfile.ZipFile(zp) as z:
 if z.testzip():raise RuntimeError("ZIP CRC failure")
print(json.dumps({"id":"E_FINALIZER_R02","status":status,"transport_ok":transport_ok,"corporate_action_data_quality":ca_quality,"manifest_files":len(files),"zip_bytes":zp.stat().st_size,"zip_sha256":sha(zp.read_bytes()),"zip_crc":"PASS","next_pointer":nxt}))
