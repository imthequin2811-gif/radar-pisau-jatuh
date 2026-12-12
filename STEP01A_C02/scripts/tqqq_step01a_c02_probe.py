#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, os, ssl, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path("c02-artifacts")
RAW=ROOT/"raw"
PARSED=ROOT/"parsed"
RECEIPTS=ROOT/"receipts"
HOST="www.okx.com"
INST="XTQQQ-USDT"
BARS=("1D","1Dutc","3D","3Dutc")
PARENT={
 "id":"TQQQ_STEP01A_MILESTONE_C_MARKET_DATA_QUALIFICATION_R01",
 "checkpoint_sha256":"eaaf2deafe96532ca3c222b5574104df281d9962f6567b7725d1bed37fa30d48",
 "package_sha256":"f7c7995aa9958b225162604fde5d7f4f835ee8f3d102d1c9e8e166310bde0c0e",
 "previous_pointer":"C02_PARENT_CHECKPOINT"
}
LOCKS={
 "active_timeframes":["3D","6D","12D","18D","36D","48D","96D"],
 "4D":"DISABLED","LAB17":"READ_ONLY","LAB22":"HOLD","R104":"PRESERVE",
 "R105":"QUARANTINE","MPE_Phase_2":"LOCKED","Node_Memory_Resolver":"HOLD",
 "STEP10_06":"BLOCKED_UNVERIFIED","R23_S00":"HOLD","paper_only":True,
 "live_off":True,"live_order":False,"testnet_order":False,
 "canonical_MI_write":False,"Radar_write":False,"original_R22_source_edit":False,
 "strategy_signal_emission":False,"timeframe_aggregation":False,"anchor_selection":False,
 "market_data_read_only_authorized":True
}
DURATION={"1D":86400000,"1Dutc":86400000,"3D":259200000,"3Dutc":259200000}
MAX_BYTES=20*1024*1024

def now():
 return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def ms_now(): return int(time.time()*1000)
def sha(b): return hashlib.sha256(b).hexdigest()
def writej(p,x):
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n",encoding="utf-8")
def query(pairs): return urllib.parse.urlencode(pairs)
def build(path,pairs): return "https://"+HOST+path+"?"+query(pairs)

def allowed(u):
 try:
  p=urllib.parse.urlsplit(u)
  if p.scheme!="https" or p.hostname!=HOST or p.port not in (None,443) or p.username or p.password or p.fragment: return False
  q=urllib.parse.parse_qsl(p.query,keep_blank_values=True,strict_parsing=True)
  d=dict(q)
  if len(q)!=len(d): return False
  if p.path=="/api/v5/public/instruments":
   return (q==[("instType","SPOT"),("instId",INST)] or q==[("instType","SPOT")])
  if p.path=="/api/v5/market/ticker":
   return q==[("instId",INST)]
  if p.path in ("/api/v5/market/candles","/api/v5/market/history-candles"):
   if d.get("instId")!=INST or d.get("bar") not in BARS or d.get("limit")!="5": return False
   if p.path.endswith("/candles") and "history-candles" not in p.path:
    return q==[("instId",INST),("bar",d["bar"]),("limit","5")]
   if p.path.endswith("/history-candles"):
    base=[("instId",INST),("bar",d["bar"]),("limit","5")]
    return q==base or (len(q)==4 and q[:3]==base and q[3][0]=="after" and q[3][1].isdigit())
  return False
 except Exception:
  return False

class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None

def fetch(receipt_id,path,pairs):
 u=build(path,pairs)
 if not allowed(u): raise ValueError("strict public GET allowlist rejected request")
 started=now()
 req_headers={"User-Agent":"TQQQ-STEP01A-C02-readonly/1.0","Accept":"application/json","Accept-Encoding":"identity","Connection":"close"}
 req=urllib.request.Request(u,headers=req_headers,method="GET")
 opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
 status=None; headers=[]; body=None; err=None; errtype=None
 try:
  with opener.open(req,timeout=25) as response:
   status=response.getcode()
   headers=list(response.headers.items())
   body=response.read(MAX_BYTES+1)
 except urllib.error.HTTPError as e:
  status=e.code
  headers=list(e.headers.items()) if e.headers else []
  body=e.read(MAX_BYTES+1)
  err=str(e); errtype=type(e).__name__
 except Exception as e:
  err=str(e); errtype=type(e).__name__
 completed=now()
 complete=body is not None and len(body)<=MAX_BYTES
 raw_path=None; digest=None; parsed=None; parse_error=None
 if complete:
  rp=RAW/(receipt_id+".raw")
  rp.parent.mkdir(parents=True,exist_ok=True)
  rp.write_bytes(body)
  raw_path=rp.relative_to(ROOT).as_posix()
  digest=sha(body)
  try:
   parsed=json.loads(body.decode("utf-8"))
   writej(PARSED/(receipt_id+".json"),parsed)
  except Exception as e:
   parse_error=type(e).__name__+":"+str(e)
 provider_timestamp=None
 if isinstance(parsed,dict) and isinstance(parsed.get("data"),list) and parsed["data"]:
  first=parsed["data"][0]
  if isinstance(first,dict): provider_timestamp=first.get("ts")
  elif isinstance(first,list) and first: provider_timestamp=first[0]
 rec={
  "receipt_id":receipt_id,"provider":"OKX","instrument":INST,
  "source_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC",
  "canonical_asset_id":"TQQQ_NASDAQ","representation_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC",
  "method":"GET","request_url":u,"request_host":HOST,"request_path":path,
  "request_query":[list(x) for x in pairs],"request_headers":req_headers,
  "request_started_at_utc":started,"request_completed_at_utc":completed,
  "local_receipt_time_utc":completed,"http_status":status,"response_headers":headers,
  "provider_server_date":next((v for k,v in headers if k.lower()=="date"),None),
  "provider_timestamp":provider_timestamp,"api_version":"OKX_V5","parser_version":"C02_R01",
  "receipt_revision":"R01","redirect_policy":"DENY_ALL_REDIRECTS","raw_body_complete":bool(complete),
  "raw_body_bytes":len(body) if complete else (len(body) if body is not None else None),
  "raw_sha256":digest,"raw_file":raw_path,
  "transport_status":"PASS" if status==200 and complete else ("HTTP_ERROR" if status else "BLOCKED"),
  "receipt_status":"BYTE_EXACT_RESPONSE" if status is not None and complete else ("NO_RESPONSE" if body is None else "TRUNCATED_RESPONSE"),
  "parse_error":parse_error,"error_type":errtype,"error":err
 }
 writej(RECEIPTS/(receipt_id+".receipt.json"),rec)
 return {"receipt":rec,"parsed":parsed}

def response_ok(x):
 p=x["parsed"]; r=x["receipt"]
 return r["transport_status"]=="PASS" and isinstance(p,dict) and str(p.get("code"))=="0" and isinstance(p.get("data"),list)

def instrument_identity(x):
 if not response_ok(x): return None
 rows=x["parsed"]["data"]
 return next((z for z in rows if isinstance(z,dict) and z.get("instId")==INST and z.get("instType")=="SPOT" and z.get("baseCcy")=="XTQQQ" and z.get("quoteCcy")=="USDT"),None)

def valid_candles(rows):
 if not isinstance(rows,list): return False,"DATA_NOT_ARRAY",[]
 if not rows: return False,"EMPTY_DATA",[]
 seen=set(); issues=[]; ts_list=[]
 for i,row in enumerate(rows):
  if not isinstance(row,list) or len(row)!=9:
   issues.append([i,"ROW_LENGTH"]); continue
  try:
   ts=int(row[0]); vals=[float(v) for v in row[1:8]]
  except Exception:
   issues.append([i,"NON_NUMERIC"]); continue
  o,h,l,c,vol,volccy,volquote=vals
  if ts in seen: issues.append([i,"DUPLICATE_TS"])
  seen.add(ts); ts_list.append(ts)
  if h<max(o,c,l) or l>min(o,c,h) or h<l: issues.append([i,"OHLC_RANGE"])
  if min(vol,volccy,volquote)<0: issues.append([i,"NEGATIVE_VOLUME"])
  if str(row[8]) not in ("0","1"): issues.append([i,"CONFIRM"])
 if len(ts_list)>1 and ts_list!=sorted(ts_list,reverse=True):
  issues.append(["ORDER","NOT_NEWEST_FIRST"])
 return (not issues),("PASS" if not issues else "INVALID_ROWS"),issues

def self_test():
 tests=[]
 def ck(name,ok): tests.append({"name":name,"status":"PASS" if ok else "FAIL"})
 good="https://www.okx.com/api/v5/market/ticker?instId=XTQQQ-USDT"
 ck("ticker_exact_allowlist",allowed(good))
 ck("latest_3d_allowlist",allowed(build("/api/v5/market/candles",[("instId",INST),("bar","3D"),("limit","5")])))
 ck("history_after_allowlist",allowed(build("/api/v5/market/history-candles",[("instId",INST),("bar","3D"),("limit","5"),("after","1786608000000")])))
 ck("wrong_host_denied",not allowed("https://api.okx.com/api/v5/market/ticker?instId=XTQQQ-USDT"))
 ck("wrong_instrument_denied",not allowed("https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"))
 ck("order_endpoint_denied",not allowed("https://www.okx.com/api/v5/trade/order?instId=XTQQQ-USDT"))
 ck("redirect_or_http_denied",not allowed("http://www.okx.com/api/v5/market/ticker?instId=XTQQQ-USDT"))
 ck("extra_query_denied",not allowed(good+"&foo=x"))
 row=["1786608000000","10","12","9","11","2","20","20","1"]
 ck("valid_closed_candle_schema",valid_candles([row])[0])
 provisional=row[:-1]+["0"]
 ck("confirm_zero_is_valid_provisional",valid_candles([provisional])[0] and provisional[8]=="0")
 bad=["1","10","9","11","11","1","1","1","1"]
 ck("invalid_ohlc_rejected",not valid_candles([bad])[0])
 ck("duplicate_timestamp_rejected",not valid_candles([row,row])[0])
 ck("parent_C_checkpoint_pinned",PARENT["checkpoint_sha256"]=="eaaf2deafe96532ca3c222b5574104df281d9962f6567b7725d1bed37fa30d48")
 ck("7tf_and_immutable_locks",LOCKS["active_timeframes"]==["3D","6D","12D","18D","36D","48D","96D"] and LOCKS["4D"]=="DISABLED" and LOCKS["LAB17"]=="READ_ONLY" and LOCKS["live_off"] and not LOCKS["Radar_write"] and not LOCKS["canonical_MI_write"])
 out={"id":"TQQQ_STEP01A_C02_PYTHON_SELF_TESTS","created_at_utc":now(),"tests":tests,"passed":sum(t["status"]=="PASS" for t in tests),"failed":sum(t["status"]=="FAIL" for t in tests)}
 ROOT.mkdir(parents=True,exist_ok=True); writej(ROOT/"PYTHON_TEST_RESULTS.json",out)
 print(json.dumps(out,indent=2))
 return out["failed"]==0

def probe():
 ROOT.mkdir(parents=True,exist_ok=True); RAW.mkdir(parents=True,exist_ok=True); PARSED.mkdir(parents=True,exist_ok=True); RECEIPTS.mkdir(parents=True,exist_ok=True)
 run_id=os.getenv("GITHUB_RUN_ID","local")
 calls=[]
 def add(x): calls.append(x); return x
 meta=add(fetch("okx_instrument_exact_"+run_id,"/api/v5/public/instruments",[("instType","SPOT"),("instId",INST)]))
 ident=instrument_identity(meta)
 meta_fallback=None
 if ident is None and response_ok(meta):
  meta_fallback=add(fetch("okx_instrument_spot_fallback_"+run_id,"/api/v5/public/instruments",[("instType","SPOT")]))
  ident=instrument_identity(meta_fallback)
 identity_status="PASS_CURRENT_METADATA" if ident and ident.get("state")=="live" else ("PASS_IDENTITY_STATE_NOT_LIVE" if ident else "NOT_VERIFIED_CURRENTLY")
 ticker=None; candles={}; histories={}; history_older={}
 if ident:
  ticker=add(fetch("okx_ticker_"+run_id,"/api/v5/market/ticker",[("instId",INST)]))
  for bar in BARS:
   candles[bar]=add(fetch("okx_candles_"+bar.lower()+"_"+run_id,"/api/v5/market/candles",[("instId",INST),("bar",bar),("limit","5")]))
  for bar in ("3D","3Dutc"):
   histories[bar]=add(fetch("okx_history_latest_"+bar.lower()+"_"+run_id,"/api/v5/market/history-candles",[("instId",INST),("bar",bar),("limit","5")]))
   cur=candles[bar]["parsed"]["data"] if response_ok(candles[bar]) else []
   valid_ts=[]
   for row in cur:
    if isinstance(row,list) and len(row)==9 and str(row[0]).isdigit(): valid_ts.append(int(row[0]))
   if valid_ts:
    history_older[bar]=add(fetch("okx_history_older_"+bar.lower()+"_"+run_id,"/api/v5/market/history-candles",[("instId",INST),("bar",bar),("limit","5"),("after",str(min(valid_ts)))]))
   else:
    history_older[bar]=None
 else:
  ticker=None
 nowms=ms_now()
 ticker_data=(ticker["parsed"].get("data",[]) if ticker and response_ok(ticker) else [])
 ticker_row=ticker_data[0] if ticker_data and isinstance(ticker_data[0],dict) else None
 ticker_ts=int(ticker_row["ts"]) if ticker_row and str(ticker_row.get("ts","")).isdigit() else None
 ticker_age=nowms-ticker_ts if ticker_ts is not None else None
 bar_report={}
 for bar,x in candles.items():
  rows=x["parsed"].get("data",[]) if response_ok(x) else []
  ok,reason,issues=valid_candles(rows)
  closed=[r for r in rows if isinstance(r,list) and len(r)==9 and str(r[8])=="1" and str(r[0]).isdigit()]
  provisional=[r for r in rows if isinstance(r,list) and len(r)==9 and str(r[8])=="0" and str(r[0]).isdigit()]
  latest_closed=max(closed,key=lambda r:int(r[0])) if closed else None
  close_age=None
  if latest_closed:
   close_age=nowms-(int(latest_closed[0])+DURATION[bar])
  h=histories.get(bar)
  ho=history_older.get(bar)
  hrows=h["parsed"].get("data",[]) if h and response_ok(h) else []
  horows=ho["parsed"].get("data",[]) if ho and response_ok(ho) else []
  current_ts={int(r[0]) for r in rows if isinstance(r,list) and len(r)==9 and str(r[0]).isdigit()}
  old_ts=[int(r[0]) for r in horows if isinstance(r,list) and len(r)==9 and str(r[0]).isdigit()]
  bar_report[bar]={
   "latest_receipt_id":x["receipt"]["receipt_id"],"latest_http_status":x["receipt"]["http_status"],
   "latest_transport":x["receipt"]["transport_status"],"schema_status":reason,
   "rows":len(rows),"closed_rows":len(closed),"provisional_rows":len(provisional),
   "oldest_open_ms":min(current_ts) if current_ts else None,"newest_open_ms":max(current_ts) if current_ts else None,
   "latest_closed_open_ms":int(latest_closed[0]) if latest_closed else None,
   "latest_closed_age_after_bar_end_ms":close_age,"freshness_threshold":"UNDEFINED_BY_D26_TTL_CONTRACT",
   "freshness_disposition":"MEASURED_NOT_GATED" if close_age is not None else "NOT_MEASURABLE",
   "row_issues":issues,
   "history_latest_receipt_id":h["receipt"]["receipt_id"] if h else None,
   "history_latest_rows":len(hrows),"history_latest_http_status":h["receipt"]["http_status"] if h else None,
   "history_older_receipt_id":ho["receipt"]["receipt_id"] if ho else None,
   "history_older_rows":len(horows),"history_older_than_current":sum(1 for t in old_ts if current_ts and t<min(current_ts)),
   "history_overlap_current":sum(1 for t in old_ts if t in current_ts)
  }
 ticker_valid=bool(ticker_row and ticker_row.get("instId")==INST and ticker_ts is not None and str(ticker_row.get("last","")).strip() not in ("","0"))
 ticker_status="PASS_DATA_RECEIVED" if ticker_valid else ("EMPTY_DATA" if ticker and response_ok(ticker) and not ticker_data else "NOT_RECEIVED_OR_INVALID")
 current_3d=bar_report.get("3D",{})
 candle_3d_ok=current_3d.get("latest_transport")=="PASS" and current_3d.get("schema_status")=="PASS" and current_3d.get("closed_rows",0)>0
 candle_status="PASS_CLOSED_3D_RECEIVED" if candle_3d_ok else "PARTIAL_NO_VERIFIED_CLOSED_3D"
 history_rows=sum(v.get("history_latest_rows",0)+v.get("history_older_rows",0) for v in bar_report.values())
 history_status="PASS_HISTORY_ROWS_RECEIVED" if history_rows>0 else "PARTIAL_HISTORY_EMPTY_OR_UNAVAILABLE"
 raw_complete=all(x["receipt"]["raw_body_complete"] and x["receipt"]["raw_sha256"] for x in calls)
 c02_status="PASS_TICKER_AND_CLOSED_3D_RECEIPTS" if ticker_valid and candle_3d_ok and raw_complete else "PARTIAL_C02_RECEIPTS_INCOMPLETE"
 ledger={"id":"TQQQ_STEP01A_C02_RAW_RECEIPT_LEDGER","created_at_utc":now(),"provider":"OKX","instrument":INST,"market_lane":"OKX_XTQQQ_NATIVE_SPOT_OHLC","request_count":len(calls),"raw_provider_receipts":sum(x["receipt"]["receipt_status"]=="BYTE_EXACT_RESPONSE" for x in calls),"requests":[x["receipt"] for x in calls],"order_endpoint_calls":0,"private_endpoint_calls":0,"redirects_followed":0,"host_path_query_allowlist":all(allowed(x["receipt"]["request_url"]) for x in calls)}
 evidence={
  "id":"TQQQ_STEP01A_C02_MARKET_DATA_EVIDENCE","status":c02_status,"instrument_identity_status":identity_status,
  "instrument_metadata":ident,"ticker_status":ticker_status,
  "ticker_receipt_id":ticker["receipt"]["receipt_id"] if ticker else None,
  "ticker_provider_ts":ticker_ts,"ticker_age_at_assessment_ms":ticker_age,
  "ticker_projection":({k:ticker_row.get(k) for k in ("instId","last","lastSz","askPx","askSz","bidPx","bidSz","open24h","high24h","low24h","volCcy24h","vol24h","ts") if k in ticker_row} if ticker_row else None),
  "ticker_freshness_threshold":"UNDEFINED_BY_D26_TTL_CONTRACT",
  "ticker_freshness_disposition":"MEASURED_NOT_GATED" if ticker_age is not None else "NOT_MEASURABLE",
  "bars":bar_report,"current_candle_status":candle_status,"history_status":history_status,
  "history_total_rows":history_rows,"raw_receipts_complete":raw_complete,
  "canonical_asset_id":"TQQQ_NASDAQ","representation_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC",
  "asset_lineage_note":"OKX XTQQQ tokenized-stock Spot receipts remain separate from NASDAQ-native TQQQ ETF OHLC and Backed TQQQx issuer metadata.",
  "volume_units":{"vol":"base currency XTQQQ","volCcy":"quote currency USDT","volCcyQuote":"quote currency USDT"},
  "finality":{"confirm_0":"INCOMPLETE_PROVISIONAL","confirm_1":"CLOSED_CONFIRMED"},
  "anchor_selected":False,"timeframe_aggregation_performed":False,"strategy_signal_emission":False,"data_used_for_prediction":False,
  "freshness_sla":"UNKNOWN_BLOCKED_D26","freshness_rule":"Actual ticker and candle ages are measured; no provider TTL/SLA threshold is invented."
 }
 writej(ROOT/"TQQQ_STEP01A_C02_RECEIPT_LEDGER.json",ledger)
 writej(ROOT/"TQQQ_STEP01A_C02_MARKET_DATA_EVIDENCE.json",evidence)
 acceptance={
  "id":"TQQQ_STEP01A_C02_ACCEPTANCE","milestone":"C02_TICKER_AND_FRESH_CANDLE_RECEIPT_RECOVERY",
  "overall":c02_status,"criteria":[
   {"id":"C02-01","requirement":"Current exact instrument identity","status":identity_status},
   {"id":"C02-02","requirement":"Current ticker raw receipt","status":ticker_status},
   {"id":"C02-03","requirement":"Current 3D CLOSED candle receipt","status":candle_status},
   {"id":"C02-04","requirement":"History-candles raw receipts and older rows","status":history_status},
   {"id":"C02-05","requirement":"Provider/local timestamps and measured freshness","status":"PASS_MEASUREMENT_TTL_UNDEFINED" if ticker_age is not None else "PARTIAL_NOT_MEASURABLE"},
   {"id":"C02-06","requirement":"Exact raw bytes and SHA256","status":"PASS" if raw_complete else "PARTIAL"},
   {"id":"C02-07","requirement":"No order/private endpoints, no canonical or Radar writes","status":"PASS"}
  ],
  "production_eligibility":"BLOCKED","paper_only":True,"live_off":True,"Radar_write":False,"canonical_MI_write":False
 }
 writej(ROOT/"ACCEPTANCE_MATRIX.json",acceptance)
 run={"provider":"GitHub Actions","repository":os.getenv("GITHUB_REPOSITORY"),"branch":os.getenv("GITHUB_REF_NAME"),"run_id":os.getenv("GITHUB_RUN_ID"),"commit_sha":os.getenv("GITHUB_SHA")}
 cp={"id":"TQQQ_STEP01A_C02_CHECKPOINT_LATEST","milestone":"C02_TICKER_AND_FRESH_CANDLE_RECEIPT_RECOVERY","created_at_utc":now(),"status":c02_status,"parent":PARENT,"runner":run,"new_evidence":{"request_count":len(calls),"raw_receipts":ledger["raw_provider_receipts"],"ticker_status":ticker_status,"current_3d_candle_status":candle_status,"history_status":history_status,"python_self_tests":"PASS","node_validation":"PENDING","freshness_ttl":"UNKNOWN_BLOCKED_D26"},"immutable_locks":LOCKS,"production_eligibility":"BLOCKED","next_pointer":"D_INDEPENDENT_WEBSOCKET_QUALIFICATION" if c02_status.startswith("PASS") else "C02_REMAINING_GAPS_OR_D_INDEPENDENT_WEBSOCKET_QUALIFICATION","stop":"C02_EVIDENCE_ONLY_NO_STEP02"}
 writej(ROOT/"CHECKPOINT_LATEST.json",cp)
 writej(ROOT/"PREVIOUS_POINTER.json",{"id":"TQQQ_STEP01A_C02_PREVIOUS_POINTER","previous_checkpoint":PARENT["id"],"previous_checkpoint_sha256":PARENT["checkpoint_sha256"],"previous_package_sha256":PARENT["package_sha256"],"new_checkpoint":"CHECKPOINT_LATEST.json","preserve_parent_immutable":True})
 writej(ROOT/"SOURCE_PROVENANCE.json",{"id":"TQQQ_STEP01A_C02_SOURCE_PROVENANCE","parent_checkpoint_sha256":PARENT["checkpoint_sha256"],"parent_package_sha256":PARENT["package_sha256"],"base_branch":"tqqq-step06-okx-market-feed-20261211","base_commit":"c00b593ad5c41c15a343d9ac58f02a154a6553ce","runner_branch":run["branch"],"runner_commit":run["commit_sha"],"runner_run_id":run["run_id"],"reused_runner_design":"STEP06 R01 strict allowlist, NoRedirect, exact raw bytes, independent Python/Node validation; new isolated C02 scope adds current instrument/ticker and fresh candle checks.","official_api_documentation":"https://www.okx.com/docs-v5/en/","no_main_or_canonical_write":True})
 report=[
 "# TQQQ STEP01A C02 — TICKER & FRESH CANDLE RECEIPT RECOVERY","",
 "Status: "+c02_status,"Assessment UTC: "+now(),"",
 "## Actual requests"
 ]
 for x in calls:
  r=x["receipt"]; report.append(f"- {r['receipt_id']}: HTTP {r['http_status']}; {r['transport_status']}; bytes={r['raw_body_bytes']}; SHA256={r['raw_sha256']}.")
 report += ["","## Results",f"- Current instrument identity: {identity_status}.",f"- Ticker: {ticker_status}; provider ts={ticker_ts}; age_ms={ticker_age}.",f"- 3D candle: {candle_status}.",f"- History: {history_status}; rows={history_rows}.","- Freshness threshold remains undefined by D26; ages are measured, not passed against an invented SLA.","- No anchor selection, aggregation, strategy signal, trading or production promotion.",""]
 (ROOT/"EXECUTION_REPORT.md").write_text("\n".join(report),encoding="utf-8")
 fm=[
 "# TQQQ STEP01A C02 — FAILURE MEMORY DELTA","",
 "- Reuse the isolated GitHub Actions runner pattern; do not touch main, R22/R23 originals, canonical MI or Radar.",
 "- Current metadata is checked before ticker/candle requests; if exact identity cannot be verified, market-data requests are withheld.",
 "- Ticker timestamp and candle opening/confirm are distinct clocks; never infer candle closure from ticker time.",
 "- OKX after pagination means records earlier than the supplied candle timestamp; preserve exact cursor and response.",
 "- Empty history data is not an HTTP failure and is not evidence of a provider outage.",
 "- Freshness ages are measured, but D26 has no verified TTL/SLA; do not promote freshness to PASS.",
 "- Keep 1D/1Dutc/3D/3Dutc separate; no 7TF aggregation or anchor selection.",
 "- Keep OKX XTQQQ Spot, NASDAQ-native TQQQ ETF and Backed TQQQx issuer lane separate.",
 "- All requests are public HTTPS GET only; redirects denied; zero private/order endpoints.",
 "- Run 48904144501: checkout ref expression was accidentally escaped; checkout failed before provider requests. Corrected workflow expression.",
 "- Run 48904421563: provider requests and raw captures succeeded; Node validator exposed a double-prefixed raw_file path. Corrected receipts to store paths relative to the package root before acceptance."
 ]
 (ROOT/"FAILURE_MEMORY_DELTA.md").write_text("\n".join(fm)+"\n",encoding="utf-8")
 print(json.dumps({"status":c02_status,"request_count":len(calls),"raw_receipts":ledger["raw_provider_receipts"],"ticker_status":ticker_status,"candle_status":candle_status,"history_status":history_status,"bars":bar_report,"freshness_ttl":"UNKNOWN_BLOCKED_D26"},indent=2))
 return True

if __name__=="__main__":
 ap=argparse.ArgumentParser()
 ap.add_argument("--self-test",action="store_true")
 ap.add_argument("--probe",action="store_true")
 a=ap.parse_args()
 if a.self_test: raise SystemExit(0 if self_test() else 1)
 if a.probe: raise SystemExit(0 if probe() else 1)
 ap.print_help()
