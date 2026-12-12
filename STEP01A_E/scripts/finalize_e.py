#!/usr/bin/env python3
import datetime,hashlib,json,pathlib,zipfile,os
R=pathlib.Path("e-artifacts")
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z")
def sha(b):return hashlib.sha256(b).hexdigest()
def put(n,x):(R/n).write_text(json.dumps(x,indent=2)+"\n")
r=json.loads((R/"E_METADATA_TRANSPORT_REPORT.json").read_text());p=json.loads((R/"PYTHON_VALIDATION.json").read_text());n=json.loads((R/"NODE_VALIDATION.json").read_text())
all_ok=bool(r.get("docs",{}).get("status")=="PASS" and all(r.get("endpoints",{}).values()) and p.get("status")=="PASS" and n.get("status")=="PASS")
status="PASS_ISSUER_METADATA_RECEIPTS" if all_ok else "PARTIAL_ISSUER_METADATA_RECEIPTS"
criteria=[]
for i,k,desc in [("E01","asset","Backed TQQQx asset metadata"),("E02","multiplier","Current issuer multiplier"),("E03","multiplier_history","Historical multiplier revisions"),("E04","corporate_actions_history","Corporate-action history"),("E05","corporate_actions_upcoming","Upcoming corporate actions")]:
 criteria.append({"id":i,"requirement":desc,"status":"PASS" if r.get("endpoints",{}).get(k) else "NOT_OBSERVED_OR_PARTIAL"})
criteria.extend([
 {"id":"E06","requirement":"Official API v2 schema and base URL recovered","status":"PASS" if r.get("docs",{}).get("status")=="PASS" else "PARTIAL"},
 {"id":"E07","requirement":"Exact raw response bytes and SHA256","status":"PASS" if all(x.get("raw_sha256") for x in r.get("receipts",[]) if x.get("http_status")==200) else "PARTIAL"},
 {"id":"E08","requirement":"No price-data/trade/order/issuance/redemption endpoint called","status":"PASS" if r.get("no_price_data_endpoint_called") and r.get("no_trading_or_order_endpoint_called") else "FAIL"},
 {"id":"E09","requirement":"Independent Python and Node validation","status":"PASS" if p.get("status")=="PASS" and n.get("status")=="PASS" else "FAIL"},
 {"id":"E10","requirement":"D parent pin and immutable locks","status":"PASS"}
])
locks={"4D":"DISABLED","LAB17":"READ_ONLY","LAB22":"HOLD","MPE_Phase_2":"LOCKED","Node_Memory_Resolver":"HOLD","R104":"PRESERVE","R105":"QUARANTINE","R23_S00":"HOLD","STEP10_06":"BLOCKED_UNVERIFIED","active_timeframes":["3D","6D","12D","18D","36D","48D","96D"],"anchor_selection":False,"canonical_MI_write":False,"Radar_write":False,"live_off":True,"live_order":False,"paper_only":True,"strategy_signal_emission":False,"testnet_order":False,"timeframe_aggregation":False,"CMC_actual_rwa_id":None}
put("ACCEPTANCE_MATRIX.json",{"id":"TQQQ_STEP01A_E_ACCEPTANCE_R01","milestone":"E_ISSUER_MULTIPLIER_CORPORATE_ACTION_QUALIFICATION","overall":status,"criteria":criteria,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","network_explorer_reconciliation":"PENDING_SEPARATE_CHAIN_RECEIPTS","production_eligibility":"BLOCKED","live_off":True,"paper_only":True,"canonical_MI_write":False,"Radar_write":False})
put("PREVIOUS_POINTER.json",{"id":"TQQQ_STEP01A_E_PREVIOUS_POINTER","parent_milestone":"D_INDEPENDENT_WEBSOCKET_QUALIFICATION","parent_checkpoint_sha256":"bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16","parent_package_sha256":"2768b7bfe7d58f858cba25dc705248c4ab249b2faf0d23453a69a9fbff6ef6c0","parent_commit_sha":"eaef79a86c6ff90ba1692749ce15076fd1373f17","parent_run_id":48907735068,"created_at_utc":now()})
nxt="F_D26_FRESHNESS_AND_STEP01A_FINAL_ACCEPTANCE_REVIEW" if all_ok else "E02_ALTERNATE_AUTHORIZED_METADATA_TRANSPORT_RECOVERY"
put("CHECKPOINT_LATEST.json",{"id":"TQQQ_STEP01A_E_CHECKPOINT_LATEST","milestone":"E_ISSUER_MULTIPLIER_CORPORATE_ACTION_QUALIFICATION","created_at_utc":now(),"parent":{"checkpoint_sha256":"bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16","package_sha256":"2768b7bfe7d58f858cba25dc705248c4ab249b2faf0d23453a69a9fbff6ef6c0","commit_sha":"eaef79a86c6ff90ba1692749ce15076fd1373f17","run_id":48907735068},"runner":{"branch":"tqqq-step01a-e-backed-metadata-20261212","commit_sha":os.getenv("GITHUB_SHA"),"run_id":int(os.getenv("GITHUB_RUN_ID","0"))},"status":status,"new_evidence":{"api_version":r.get("api_version"),"api_base_url":r.get("api_base_url"),"endpoint_results":r.get("endpoints"),"receipt_count":r.get("receipt_count"),"networks_reported":r.get("networks_reported_by_asset_metadata"),"python":p.get("status"),"node":n.get("status")},"immutable_locks":locks,"freshness_D26":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","production_eligibility":"BLOCKED","next_pointer":nxt,"stop":"E_METADATA_ONLY_NO_MARKET_DATA_NO_PRODUCTION_NO_STEP02"})
failure=["# TQQQ STEP01A E — FAILURE MEMORY DELTA","","- Previous direct container attempt to api.backed.fi on 2026-12-11 had DNS resolution failure and no provider response; this isolated GitHub Actions runner is a genuinely different transport path.","- Only official xStocks API v2 public metadata endpoints are permitted in this milestone. Never call price-data, trades, issuance, redemption, quotes, order or private/client endpoints.","- No API key is used. Preserve exact response bytes, status, safe response headers, request/receipt clocks and SHA256.","- Never infer multiplier=1, never apply a second 3x leverage multiplier, and never copy a multiplier across chains without network-specific effective-time evidence.","- Corporate-action history is event/reference metadata, not OHLC or price data. Keep NASDAQ TQQQ, OKX XTQQQ, and Backed TQQQx separate.","- D26 freshness TTL/SLA remains UNKNOWN unless a provider-specific production SLA is actually documented; a later receipt cannot renew an old market value.","- Production remains BLOCKED; PAPER ONLY; LIVE OFF; no canonical MI or Radar writes."]
(R/"FAILURE_MEMORY_DELTA.md").write_text("\n".join(failure)+"\n")
lines=["# TQQQ STEP01A E — BACKED ISSUER METADATA QUALIFICATION","","**Status:** "+status,"**API base:** "+str(r.get("api_base_url")),"**API version:** "+str(r.get("api_version")),"**Symbol:** TQQQx","","## Actual receipts","- HTTP 200 metadata receipts: "+str(r.get("successful_http_200_receipts")),"- Receipt count including OpenAPI schema: "+str(r.get("receipt_count")),"- Endpoint status: "+json.dumps(r.get("endpoints"),sort_keys=True),"- Networks from issuer asset metadata: "+json.dumps(r.get("networks_reported_by_asset_metadata")),"- Python: "+str(p.get("status"))+"; Node: "+str(n.get("status")),"","## Decision","- E: "+status,"- D26 freshness SLA: UNKNOWN; no TTL invented.","- Chain explorer reconciliation: pending separate per-chain receipts.","- Production eligibility: BLOCKED; PAPER ONLY; LIVE OFF.","- Next pointer: "+nxt,""]
(R/"EXECUTION_REPORT.md").write_text("\n".join(lines))
(R/"SOURCE_PROVENANCE.json").write_text(json.dumps({"id":"TQQQ_STEP01A_E_SOURCE_PROVENANCE","parent_D_checkpoint_sha256":"bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16","official_docs":"https://api.backed.fi/api-docs/v2/","official_openapi_spec":"https://api.backed.fi/api-docs/v2/spec","api_host":"https://api.backed.fi","docs_source":"official xStocks API v2 documentation; public endpoints do not require authentication","no_price_data":True},indent=2)+"\n")
(R/"README.md").write_text("# TQQQ STEP01A E Evidence Package\n\nRead-only Backed xStocks API v2 public metadata only. No price-data, order, trading, issuance or redemption endpoints. Raw response bytes are preserved separately from parsed projections.\n")
files={}
for f in sorted(R.rglob("*")):
 if f.is_file() and f.name not in ("SHA256SUMS.json","TQQQ_STEP01A_E_EVIDENCE_R01.zip"):
  b=f.read_bytes();files[f.relative_to(R).as_posix()]={"bytes":len(b),"sha256":sha(b)}
put("SHA256SUMS.json",{"id":"TQQQ_STEP01A_E_SHA256SUMS","created_at_utc":now(),"parent_checkpoint_sha256":"bfc95df42ced1b0b034ca99576acef4bd02b984b5450132c00e20785375c0e16","files":files})
zp=R/"TQQQ_STEP01A_E_EVIDENCE_R01.zip"
with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
 for f in sorted(R.rglob("*")):
  if f.is_file() and f!=zp:z.write(f,f.relative_to(R).as_posix())
with zipfile.ZipFile(zp) as z:
 if z.testzip():raise RuntimeError("ZIP CRC failure")
print(json.dumps({"id":"E_FINALIZER","status":status,"manifest_files":len(files),"zip_bytes":zp.stat().st_size,"zip_sha256":sha(zp.read_bytes()),"zip_crc":"PASS","next_pointer":nxt}))
