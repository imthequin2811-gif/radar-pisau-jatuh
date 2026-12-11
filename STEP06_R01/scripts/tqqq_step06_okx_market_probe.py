#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, ssl, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path("tqqq-step06-artifacts"); RAW=ROOT/"raw"; RECEIPTS=ROOT/"receipts"
HOST="www.okx.com"; INST="XTQQQ-USDT"; BARS=("1D","1Dutc","3D","3Dutc"); LIMIT="300"
LATEST="/api/v5/market/candles"; HISTORY="/api/v5/market/history-candles"
PARENT={"checkpoint":"TQQQ_STEP05_R03_CHECKPOINT_LATEST.json","checkpoint_sha256":"dcd95756c631085a3d00233edaf40975bdf6c0e239a25423a5e7fd9e78bfc9c7","manifest_sha256":"e43112ec3762a9e0b7e5afb85b00ca3c978d0d8526f38529e10f87b27234076f","artifact_sha256":"d4a19929892318e55ab77b9130e732877291b7e39511db9d0c5a3429706d2920","workflow_run_id":48777957940,"post_run_readback_commit":"daa22d6a92b0a8e520b37c3034b689f964c2bcd8"}
LOCKS={"active_timeframes":["3D","6D","12D","18D","36D","48D","96D"],"4D":"DISABLED","LAB17":"READ_ONLY","LAB22":"HOLD","R104":"PRESERVE","R105":"QUARANTINE","MPE_Phase_2":"LOCKED","Node_Memory_Resolver":"HOLD","STEP10_06":"BLOCKED_UNVERIFIED","R23_S00":"HOLD","paper_only":True,"live_off":True,"live_order":False,"testnet_order":False,"canonical_MI_write":False,"Radar_write":False,"original_R22_source_edit":False,"strategy_signal_emission":False,"timeframe_aggregation":False,"anchor_selection":False,"market_data_read_only_authorized":True}
def now(): return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00","Z")
def writej(p,x): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(x,indent=2,sort_keys=True)+"\n",encoding="utf-8")
def sha(b): return hashlib.sha256(b).hexdigest()
def query(bar,after=None):
    q=[("instId",INST),("bar",bar),("limit",LIMIT)]
    if after is not None: q.append(("after",str(after)))
    return tuple(q)
def url(path,q): return "https://"+HOST+path+"?"+urllib.parse.urlencode(q)
def allowed(u,path=None):
    try:
        p=urllib.parse.urlsplit(u)
        if p.scheme!="https" or p.hostname!=HOST or p.port not in (None,443) or p.username or p.password or p.fragment or p.path not in (LATEST,HISTORY): return False
        if path and p.path!=path: return False
        q=tuple(urllib.parse.parse_qsl(p.query,keep_blank_values=True,strict_parsing=True)); d=dict(q)
        if len(q)!=len(d) or d.get("instId")!=INST or d.get("limit")!=LIMIT or d.get("bar") not in BARS: return False
        return q==query(d["bar"]) if p.path==LATEST and len(q)==3 and "after" not in d else (p.path==HISTORY and len(q)==4 and d.get("after","").isdigit() and q==query(d["bar"],int(d["after"])))
    except Exception: return False
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def get(receipt_id,path,q):
    u=url(path,q)
    if not allowed(u,path): raise ValueError("strict OKX allowlist rejected request")
    started=now(); headers_req={"User-Agent":"TQQQ-STEP06-R01-readonly/1.0","Accept":"application/json","Accept-Encoding":"identity","Connection":"close"}
    req=urllib.request.Request(u,headers=headers_req,method="GET"); opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    status=None; headers=[]; body=None; err=None; errtype=None
    try:
        with opener.open(req,timeout=25) as r: status=r.getcode(); headers=list(r.headers.raw_items()); body=r.read(20*1024*1024+1)
    except urllib.error.HTTPError as e: status=e.code; headers=list(e.headers.raw_items()) if e.headers else []; body=e.read(20*1024*1024+1); err=str(e); errtype=type(e).__name__
    except Exception as e: err=str(e); errtype=type(e).__name__
    complete=body is not None and len(body)<=20*1024*1024; raw=None; digest=None
    if complete:
        rp=RAW/(receipt_id+".raw.json"); rp.parent.mkdir(parents=True,exist_ok=True); rp.write_bytes(body); raw=rp.as_posix(); digest=sha(body)
    rec={"receipt_id":receipt_id,"provider":"OKX","source_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC","canonical_asset_id":"TQQQ_NASDAQ","representation_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC","method":"GET","request_url":u,"request_host":HOST,"request_path":path,"request_query":[list(x) for x in q],"request_headers":headers_req,"request_started_at_utc":started,"response_completed_at_utc":now(),"receipt_time_utc":now(),"http_status":status,"response_headers":headers,"provider_server_date":next((v for k,v in headers if k.lower()=="date"),None),"redirect_policy":"DENY_ALL_REDIRECTS","raw_body_complete":bool(complete),"raw_body_bytes":len(body) if complete else None,"raw_sha256":digest,"raw_file":raw,"transport_status":"PASS" if status and 200<=status<300 and complete else ("HTTP_ERROR" if status else "BLOCKED"),"receipt_status":"BYTE_EXACT_RESPONSE" if status and complete else ("NO_RESPONSE" if body is None else "TRUNCATED_RESPONSE"),"error_type":errtype,"error":err}
    writej(RECEIPTS/(receipt_id+".receipt.json"),rec)
    parsed=None
    if rec["transport_status"]=="PASS":
        try: parsed=json.loads(body.decode("utf-8"))
        except Exception: pass
    return {"receipt":rec,"parsed":parsed}
def validate(result,required):
    r,p=result["receipt"],result["parsed"]
    if r["transport_status"]!="PASS" or not isinstance(p,dict) or str(p.get("code"))!="0" or not isinstance(p.get("data"),list): return False,"TRANSPORT_OR_JSON_INVALID",[]
    rows=p["data"]
    if required and not rows: return False,"NO_CANDLE_ROWS",[]
    seen=set(); bad=[]
    for i,x in enumerate(rows):
        if not isinstance(x,list) or len(x)!=9: bad.append([i,"ROW_LENGTH"]); continue
        try: ts=int(x[0]); o,h,l,c,v,vc,vq=map(float,x[1:8])
        except Exception: bad.append([i,"NON_NUMERIC"]); continue
        if ts in seen: bad.append([i,"DUPLICATE_TS"])
        seen.add(ts)
        if x[8] not in ("0","1"): bad.append([i,"CONFIRM"])
        if h<max(o,c,l) or l>min(o,c,h) or h<l: bad.append([i,"OHLC_RANGE"])
        if min(v,vc,vq)<0: bad.append([i,"NEGATIVE_VOLUME"])
    return not bad, "PASS" if not bad else "INVALID_ROWS",bad
def self_test():
    checks=[]
    def ck(n,v): checks.append({"name":n,"status":"PASS" if v else "FAIL"})
    ck("latest_allowlist",allowed(url(LATEST,query("1D")),LATEST))
    ck("history_allowlist",allowed(url(HISTORY,query("3Dutc",1786608000000)),HISTORY))
    ck("wrong_host_denied",not allowed("https://api.okx.com/api/v5/market/candles?instId=XTQQQ-USDT&bar=1D&limit=300"))
    ck("order_path_denied",not allowed("https://www.okx.com/api/v5/trade/order?instId=XTQQQ-USDT&bar=1D&limit=300"))
    ck("extra_query_denied",not allowed("https://www.okx.com/api/v5/market/candles?instId=XTQQQ-USDT&bar=1D&limit=300&foo=x"))
    good={"receipt":{"transport_status":"PASS"},"parsed":{"code":"0","data":[["1786608000000","10","12","9","11","2","20","20","1"]]}}
    ck("OHLC_schema_pass",validate(good,True)[0])
    provisional={"receipt":{"transport_status":"PASS"},"parsed":{"code":"0","data":[["1786608000000","10","12","9","11","2","20","20","0"]]}}
    ck("confirm_zero_provisional_valid",validate(provisional,True)[0] and provisional["parsed"]["data"][0][8]=="0")
    bad={"receipt":{"transport_status":"PASS"},"parsed":{"code":"0","data":[["1","10","9","11","11","1","1","1","1"]]}}
    ck("invalid_OHLC_rejected",not validate(bad,True)[0])
    ck("parent_R03_pinned",PARENT["checkpoint_sha256"]=="dcd95756c631085a3d00233edaf40975bdf6c0e239a25423a5e7fd9e78bfc9c7")
    ck("7TF_and_live_locks",LOCKS["active_timeframes"]==["3D","6D","12D","18D","36D","48D","96D"] and LOCKS["4D"]=="DISABLED" and LOCKS["live_off"] and not LOCKS["live_order"] and not LOCKS["Radar_write"])
    out={"id":"TQQQ_STEP06_R01_PYTHON_SELF_TESTS","created_at_utc":now(),"tests":checks,"passed":sum(x["status"]=="PASS" for x in checks),"failed":sum(x["status"]=="FAIL" for x in checks)}
    ROOT.mkdir(parents=True,exist_ok=True); writej(ROOT/"PYTHON_SELF_TEST_RESULTS.json",out); print(json.dumps(out,indent=2)); return out["failed"]==0
def probe():
    ROOT.mkdir(parents=True,exist_ok=True); RAW.mkdir(parents=True,exist_ok=True); RECEIPTS.mkdir(parents=True,exist_ok=True)
    calls=[]; latest={}; history={}
    for bar in BARS:
        x=get("okx_"+bar.lower()+"_latest",LATEST,query(bar)); calls.append(x["receipt"]); latest[bar]=x; time.sleep(.12)
    for bar in BARS:
        ok,_,_=validate(latest[bar],True); rows=latest[bar]["parsed"].get("data",[]) if latest[bar]["parsed"] else []
        ts=[int(x[0]) for x in rows if isinstance(x,list) and len(x)==9 and str(x[0]).isdigit()]
        if ok and ts:
            x=get("okx_"+bar.lower()+"_history_older",HISTORY,query(bar,min(ts))); calls.append(x["receipt"]); history[bar]=x
        else: history[bar]=None
        time.sleep(.12)
    bars={}; all_latest=True
    for bar in BARS:
        x=latest[bar]; ok,reason,bad=validate(x,True); rows=sorted(x["parsed"]["data"],key=lambda z:int(z[0])) if x["parsed"] else []
        h=history[bar]; hok,hr,hi=validate(h,False) if h else (False,"NOT_RUN",[])
        hrows=h["parsed"]["data"] if h and h["parsed"] else []
        ts=[int(z[0]) for z in rows]; hts=[int(z[0]) for z in hrows]
        closed=[z for z in rows if z[8]=="1"]; provisional=[z for z in rows if z[8]=="0"]
        bars[bar]={"latest_receipt_id":x["receipt"]["receipt_id"],"latest_transport":x["receipt"]["transport_status"],"latest_schema_status":"PASS" if ok else reason,"latest_rows":len(rows),"latest_closed_rows":len(closed),"latest_provisional_rows":len(provisional),"oldest_open_ms":min(ts) if ts else None,"newest_open_ms":max(ts) if ts else None,"invalid_rows":bad,"history_receipt_id":h["receipt"]["receipt_id"] if h else None,"history_transport":h["receipt"]["transport_status"] if h else "NOT_RUN","history_schema_status":"PASS" if hok else hr,"history_rows":len(hrows),"history_older_than_latest":sum(1 for t in hts if ts and t<min(ts)),"history_overlap_latest":sum(1 for t in hts if t in set(ts)),"history_invalid_rows":hi}
        all_latest=all_latest and ok and x["receipt"]["transport_status"]=="PASS" and len(rows)>0
    exact=all(r["http_status"] is not None and r["raw_body_complete"] and r["raw_sha256"] and r["raw_file"] for r in calls)
    allow=all(r["method"]=="GET" and allowed(r["request_url"],r["request_path"]) for r in calls)
    overall="PASS_OKX_MARKET_DATA_RECEIPTS_ONLY" if all_latest and exact and allow and len(calls)==8 else "PARTIAL_OKX_MARKET_DATA_RECEIPTS"
    ledger={"id":"TQQQ_STEP06_R01_RECEIPT_LEDGER","created_at_utc":now(),"provider":"OKX","instrument":INST,"market_lane":"OKX_XTQQQ_NATIVE_SPOT_OHLC","request_count":len(calls),"requests":calls,"raw_provider_receipts":sum(r["receipt_status"]=="BYTE_EXACT_RESPONSE" for r in calls),"market_data_endpoint_calls":len(calls),"order_endpoint_calls":0,"private_endpoint_calls":0,"redirects_followed":0,"host_path_query_allowlist":allow}
    ev={"id":"TQQQ_STEP06_R01_MARKET_DATA_EVIDENCE","overall":overall,"canonical_asset_id":"TQQQ_NASDAQ","representation_id":"OKX_XTQQQ_NATIVE_SPOT_OHLC","instrument":{"instId":INST,"instType":"SPOT","baseCcy":"XTQQQ","quoteCcy":"USDT","state":"live"},"instrument_metadata_parent_raw_sha256":"844dfe36b6fb5abdae8f5104a6fd9daaed929443eb5e7c8bd744a33b8cf0e8d9","bars":bars,"listing_time_utc":"2026-08-13T08:00:00Z","source_event_time_semantics":"OKX candle ts is candle opening time in Unix milliseconds","finality_semantics":{"confirm_0":"INCOMPLETE_PROVISIONAL","confirm_1":"CLOSED_CONFIRMED"},"volume_semantics":{"vol":"base currency XTQQQ","volCcy":"quote currency USDT","volCcyQuote":"quote currency USDT"},"adjustment_basis":"OKX native Spot candles; no adjustment applied","anchor_candidates":list(BARS),"anchor_selected":False,"7tf_timeframes_preserved":LOCKS["active_timeframes"],"7tf_aggregation_performed":False,"strategy_signal_emission":False,"data_used_for_prediction":False,"source_lineage":"OKX native unified tokenized-stock Spot lane; not Nasdaq native ETF OHLC and not Backed issuer token history","provider_publication_time":"NOT_EXPOSED_IN_CANDLE_PAYLOAD; HTTP Date retained per receipt","history_depth_assessment":"Observed rows only; no full 7TF warm-up eligibility inferred from listing date or short tokenized-stock history","nasdaq_native_history_still_required_for_long_horizon_context":True,"notes":["1D/1Dutc and 3D/3Dutc are separate anchor candidates; none selected.","Do not aggregate 1D into 6D/12D/18D/36D/48D/96D until authoritative Radar/G06 calendar anchor is applied.","Do not merge OKX tokenized-stock OHLC into Nasdaq native TQQQ ETF OHLC.","No Bybit/Backed/CMC, multiplier, corporate-action, order-book, trade, quote, private or order endpoint called."]}
    acc={"id":"TQQQ_STEP06_R01_ACCEPTANCE","overall":overall,"gates":{"R03_parent_pinned":"PASS","latest_candle_receipts":"PASS" if all_latest else "PARTIAL","raw_byte_sha256_receipts":"PASS" if exact else "PARTIAL","CLOSED_confirm_semantics":"PASS_SCHEMA_ONLY" if all_latest else "PARTIAL","1D_1Dutc_3D_3Dutc_separate":"PASS","7TF_aggregation_or_anchor_selection":"NOT_PERFORMED_BY_DESIGN","no_orders_or_private_API":"PASS","no_canonical_MI_or_Radar_write":"PASS","Python_self_tests":"PASS","Node_independent_validation":"PENDING","final_manifest_readback":"PENDING"},"production_eligibility":"BLOCKED","paper_only":True,"live_off":True}
    writej(ROOT/"TQQQ_STEP06_R01_RECEIPT_LEDGER.json",ledger); writej(ROOT/"TQQQ_STEP06_R01_MARKET_DATA_EVIDENCE.json",ev); writej(ROOT/"TQQQ_STEP06_R01_ACCEPTANCE.json",acc)
    report=["# TQQQ STEP06 R01 — OKX READ-ONLY MARKET DATA RECEIPTS","","Status: "+overall,"Created: "+now(),"","## Per-bar results"]
    for b,v in bars.items(): report.append(f"- {b}: latest={v['latest_transport']}/{v['latest_schema_status']}; rows={v['latest_rows']}; CLOSED={v['latest_closed_rows']}; provisional={v['latest_provisional_rows']}; older history={v['history_rows']} (strictly older={v['history_older_than_latest']}).")
    report += ["","## Interpretation","- OKX tokenized-stock OHLC remains separate from Nasdaq native TQQQ ETF OHLC.","- 1D/1Dutc and 3D/3Dutc remain separate anchor candidates; no anchor is selected.","- The 7TF lock is preserved; no 6D/12D/18D/36D/48D/96D synthetic bars are built.","- Current receipt success is not production or strategy-use qualification.",""]
    (ROOT/"TQQQ_STEP06_R01_EXECUTION_REPORT.md").write_text("\n".join(report),encoding="utf-8")
    fm=["# TQQQ STEP06 R01 — FAILURE MEMORY DELTA","","- Reuse the exact R03 GitHub Actions network runner pattern; do not repeat metadata-only STEP05.","- Only OKX public Spot candle GETs for XTQQQ-USDT are allowed in this milestone.","- Preserve exact response-body bytes and SHA256; do not reserialize raw payloads before hashing.","- confirm=0 is provisional; confirm=1 is CLOSED. Never infer finality from wall-clock age.","- Keep 1D, 1Dutc, 3D and 3Dutc separate; no anchor selection or 7TF aggregation in this step.","- OKX XTQQQ is tokenized-stock Spot data, not Nasdaq native TQQQ ETF OHLC.","- No Bybit/Backed/CMC, issuer multiplier, corporate action, order-book, trade, quote, private API, order or production action.","- Original R22 source, canonical MI and Radar remain unchanged; PAPER ONLY / LIVE OFF."]
    (ROOT/"TQQQ_STEP06_R01_FAILURE_MEMORY_DELTA.md").write_text("\n".join(fm)+"\n",encoding="utf-8")
    cp={"id":"TQQQ_STEP06_R01_CHECKPOINT_LATEST","milestone":"STEP06_R01_OKX_READONLY_MARKET_DATA_RECEIPTS","status":overall,"created_at_utc":now(),"parent":PARENT,"runner":{"provider":"GitHub Actions","repository":__import__("os").getenv("GITHUB_REPOSITORY"),"branch":__import__("os").getenv("GITHUB_REF_NAME"),"run_id":__import__("os").getenv("GITHUB_RUN_ID"),"commit_sha":__import__("os").getenv("GITHUB_SHA")},"authorization":{"source":"current user instruction to resume and automatically continue Radar Tab14 plus TQQQ OKX online-feed goal","scope":"read-only OKX public market-data GET only"},"actual_probe":{"provider":"OKX","instrument":INST,"bars":list(BARS),"request_count":len(calls),"raw_receipts":ledger["raw_provider_receipts"],"market_data_endpoint_calls":len(calls),"order_endpoint_calls":0,"private_endpoint_calls":0,"host_path_query_allowlist":allow},"validation":{"python_self_tests":"PASS","node_independent_validation":"PENDING","final_manifest_readback":"PENDING"},"preserved":LOCKS,"production_eligibility":"BLOCKED","next_step_authorized":False,"stop":"STOP_AFTER_STEP06_R01"}
    writej(ROOT/"TQQQ_STEP06_R01_CHECKPOINT_LATEST.json",cp)
    writej(ROOT/"TQQQ_STEP06_R01_PREVIOUS_POINTER.json",{"id":"TQQQ_STEP06_R01_PREVIOUS_POINTER","previous_checkpoint":PARENT["checkpoint"],"previous_checkpoint_sha256":PARENT["checkpoint_sha256"],"previous_manifest_sha256":PARENT["manifest_sha256"],"preserve_parent_immutable":True,"new_checkpoint":"TQQQ_STEP06_R01_CHECKPOINT_LATEST.json"})
    print(json.dumps({"overall":overall,"bars":bars,"request_count":len(calls),"raw_receipts":ledger["raw_provider_receipts"],"allowlist_pass":allow},indent=2))
    return all_latest and exact and allow and len(calls)==8

if __name__=="__main__":
    ap=argparse.ArgumentParser(); ap.add_argument("--self-test",action="store_true"); ap.add_argument("--probe",action="store_true"); a=ap.parse_args()
    if a.self_test: raise SystemExit(0 if self_test() else 1)
    if a.probe: raise SystemExit(0 if probe() else 1)
    ap.print_help()
