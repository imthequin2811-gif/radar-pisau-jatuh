#!/usr/bin/env python3
"""Read-only network and public market-data probe for BTC spot providers."""
import hashlib, json, os, socket, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

OUT = Path("probe-artifacts")
OUT.mkdir(exist_ok=True)

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def write_json(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, sort_keys=True), encoding="utf-8")

def dns_probe(host):
    started = utc_now()
    try:
        rows = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        addresses = sorted({x[4][0] for x in rows})
        return {"host": host, "status": "PASS", "addresses": addresses, "started_at": started, "completed_at": utc_now()}
    except Exception as e:
        return {"host": host, "status": "FAIL", "error_type": type(e).__name__, "error": str(e), "started_at": started, "completed_at": utc_now()}

def get_json(name, base_url, params=None):
    params = params or {}
    url = base_url + (("?" + urllib.parse.urlencode(params)) if params else "")
    start = utc_now()
    item = {"name": name, "url": url, "request_started_at": start}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "BTC-Multi-WMA-M01-readonly-probe/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read()
            headers = {k.lower(): v for k, v in resp.headers.items() if k.lower() in ("date","content-type","cache-control","age","etag","last-modified","retry-after")}
            status = resp.status
        raw_hash = hashlib.sha256(raw).hexdigest()
        raw_path = OUT / (name + ".raw.json")
        raw_path.write_bytes(raw)
        try:
            parsed = json.loads(raw.decode("utf-8"))
            parse_status = "PASS"
        except Exception as e:
            parsed = None
            parse_status = "FAIL:" + repr(e)
        item.update({
            "transport_status": "PASS" if 200 <= status < 300 else "HTTP_ERROR",
            "http_status": status,
            "response_headers": headers,
            "response_completed_at": utc_now(),
            "raw_file": raw_path.name,
            "raw_bytes": len(raw),
            "raw_sha256": raw_hash,
            "json_parse": parse_status,
            "json": parsed,
        })
    except urllib.error.HTTPError as e:
        raw = e.read()
        raw_path = OUT / (name + ".raw.json")
        raw_path.write_bytes(raw)
        item.update({"transport_status":"HTTP_ERROR","http_status":e.code,"response_completed_at":utc_now(),
                     "raw_file":raw_path.name,"raw_bytes":len(raw),"raw_sha256":hashlib.sha256(raw).hexdigest(),
                     "error":str(e)})
    except Exception as e:
        item.update({"transport_status":"BLOCKED","response_completed_at":utc_now(),
                     "error_type":type(e).__name__,"error":str(e)})
    write_json(name + ".evidence.json", item)
    return item

def valid_ohlc(o,h,l,c,v):
    try:
        o,h,l,c,v = map(float,(o,h,l,c,v))
        return all(map(lambda x: x == x and abs(x) != float("inf"), (o,h,l,c,v))) and h >= max(o,c,l) and l <= min(o,c,h) and v >= 0
    except Exception:
        return False

def summarize_okx(item, interval_ms):
    j=item.get("json") or {}
    data=j.get("data") or []
    rows=[]
    for r in data:
        if len(r) < 9: continue
        rows.append({"ts":r[0],"open":r[1],"high":r[2],"low":r[3],"close":r[4],"volume":r[5],"confirm":r[8],
                     "ohlc_valid":valid_ohlc(r[1],r[2],r[3],r[4],r[5])})
    closed=[r for r in rows if r["confirm"] == "1"]
    stamps=sorted(int(r["ts"]) for r in rows)
    unique=sorted(set(stamps))
    deltas=[unique[i]-unique[i-1] for i in range(1,len(unique))]
    gaps=[{"from_ts":unique[i-1],"to_ts":unique[i],"missing_intervals":max(0,d//interval_ms-1)}
          for i,d in enumerate(deltas,1) if d != interval_ms]
    aligned=all(t % interval_ms == 0 for t in stamps)
    return {"api_code":j.get("code"),"rows":len(rows),"closed_rows":len(closed),
            "latest_rows":rows[:3],"latest_closed":closed[0] if closed else None,
            "ohlc_valid_all":bool(rows) and all(x["ohlc_valid"] for x in rows),
            "duplicate_timestamps":len(stamps)-len(unique),"timestamp_aligned":aligned,
            "continuity_pass":len(unique)>=2 and not gaps,"gap_or_interval_anomalies":gaps,
            "oldest_ts":unique[0] if unique else None,"newest_ts":unique[-1] if unique else None}
def compare_native_3d_to_daily(daily_item, native_item):
    from decimal import Decimal
    daily=((daily_item.get("json") or {}).get("data") or [])
    native=((native_item.get("json") or {}).get("data") or [])
    day_ms=86400000
    daily_by_ts={int(r[0]):r for r in daily if len(r)>=9}
    if not daily_by_ts:
        return {"status":"BLOCKED","reason":"No daily constituents"}
    lo,hi=min(daily_by_ts),max(daily_by_ts)
    checked=0
    mismatches=[]
    outside_window=0
    incomplete=[]
    aligned=True
    def eq(a,b,tol):
        return abs(Decimal(str(a))-Decimal(str(b))) <= Decimal(str(tol))
    for n in native:
        if len(n)<9 or n[8]!="1":
            continue
        start=int(n[0])
        if start % (3*day_ms) != 0:
            aligned=False
        if start < lo or start+2*day_ms > hi:
            outside_window += 1
            continue
        parts=[daily_by_ts.get(start+i*day_ms) for i in range(3)]
        if any(x is None or x[8]!="1" for x in parts):
            incomplete.append(start)
            continue
        agg={
            "open":parts[0][1],
            "high":str(max(Decimal(x[2]) for x in parts)),
            "low":str(min(Decimal(x[3]) for x in parts)),
            "close":parts[2][4],
            "volume":str(sum((Decimal(x[5]) for x in parts),Decimal("0")))
        }
        fields=("open","high","low","close","volume")
        tol={"open":"0.0000001","high":"0.0000001","low":"0.0000001","close":"0.0000001","volume":"0.00000001"}
        failed=[f for f in fields if not eq(n[{"open":1,"high":2,"low":3,"close":4,"volume":5}[f]],agg[f],tol[f])]
        checked += 1
        if failed:
            mismatches.append({"start_ts":start,"fields":failed,"native":n[1:6],"daily_aggregate":agg})
    return {"status":"PASS" if checked>0 and not mismatches and not incomplete and aligned else "PARTIAL",
            "checked_closed_native_3d_bars":checked,"mismatch_count":len(mismatches),
            "incomplete_constituent_bars":incomplete,"native_bars_outside_daily_window":outside_window,
            "three_day_utc_anchor_aligned":aligned,"mismatch_examples":mismatches[:5]}


def summarize_bybit(item):
    j=item.get("json") or {}
    result=j.get("result") or {}
    rows=[]
    for r in result.get("list") or []:
        if len(r) < 7: continue
        rows.append({"start_ms":r[0],"open":r[1],"high":r[2],"low":r[3],"close":r[4],"volume":r[5],"turnover":r[6],
                     "ohlc_valid":valid_ohlc(r[1],r[2],r[3],r[4],r[5])})
    return {"retCode":j.get("retCode"),"category":result.get("category"),"symbol":result.get("symbol"),
            "rows":len(rows),"latest_rows":rows[:3],"ohlc_valid_all":bool(rows) and all(x["ohlc_valid"] for x in rows)}

def ws_probe(name, url, subscribe):
    try:
        import websocket
        ws=websocket.create_connection(url, timeout=12, enable_multithread=True)
        connected=True
        ws.send(json.dumps(subscribe))
        messages=[]
        deadline=time.time()+12
        while time.time()<deadline and len(messages)<8:
            try:
                msg=ws.recv()
                if not msg: break
                try: parsed=json.loads(msg)
                except Exception: parsed={"raw":msg}
                messages.append(parsed)
                if isinstance(parsed,dict) and parsed.get("event") in ("subscribe","error"):
                    # Keep listening briefly for market data after subscription acknowledgement.
                    pass
            except Exception as e:
                if "timed out" in str(e).lower(): break
                messages.append({"receive_error":type(e).__name__,"error":str(e)})
                break
        ws.close()
        finality=[]
        for m in messages:
            if isinstance(m,dict):
                for d in m.get("data",[]) or []:
                    if isinstance(d,dict) and "confirm" in d: finality.append(d.get("confirm"))
                    elif isinstance(d,list) and len(d)>=9: finality.append(d[8])
        subscription_ack=any(
            (isinstance(m,dict) and m.get("event")=="subscribe") or
            (isinstance(m,dict) and m.get("op")=="subscribe" and m.get("success") is True)
            for m in messages
        )
        subscription_errors=[m for m in messages if isinstance(m,dict) and
                             (m.get("event")=="error" or m.get("success") is False)]
        status="PASS" if connected and subscription_ack and not subscription_errors else "SUBSCRIPTION_FAILED"
        result={"status":status,"connected":connected,"subscription_ack":subscription_ack,
                "subscription_errors":subscription_errors,"messages":messages,"finality_markers":finality,
                "closed_marker_observed":any(x in (True,"1",1) for x in finality),"completed_at":utc_now()}
    except Exception as e:
        result={"status":"BLOCKED","error_type":type(e).__name__,"error":str(e),"completed_at":utc_now()}
    write_json(name+".websocket.json",result)
    return result

summary={
 "probe_id":"BTC_MULTI_WMA_R02_M01_GITHUB_ACTIONS_PROBE_R01",
 "started_at":utc_now(),
 "environment":{"runner_os":os.getenv("RUNNER_OS"),"github_run_id":os.getenv("GITHUB_RUN_ID"),
                "github_sha":os.getenv("GITHUB_SHA"),"github_ref":os.getenv("GITHUB_REF")},
 "dns":[],
 "okx":{},
 "bybit":{},
 "decision":"NO_PROVIDER_PROMOTED_UNTIL_ACTUAL_RECEIPT_AND_FINALITY_PASS"
}
for host in ("example.com","www.google.com","www.okx.com","ws.okx.com","api.bybit.com","stream.bybit.com","api.gateio.ws"):
    summary["dns"].append(dns_probe(host))

# OKX public REST: query parameters are encoded by urlencode; ampersands are not double-encoded.
okx={
 "server_time":get_json("okx_server_time","https://www.okx.com/api/v5/public/time"),
 "instrument":get_json("okx_spot_instrument","https://www.okx.com/api/v5/public/instruments",{"instType":"SPOT","instId":"BTC-USDT"}),
 "ticker":get_json("okx_spot_ticker","https://www.okx.com/api/v5/market/ticker",{"instId":"BTC-USDT"}),
 "candles_1Dutc":get_json("okx_spot_candles_1Dutc","https://www.okx.com/api/v5/market/candles",{"instId":"BTC-USDT","bar":"1Dutc","limit":"100"}),
 "candles_3Dutc":get_json("okx_spot_candles_3Dutc","https://www.okx.com/api/v5/market/candles",{"instId":"BTC-USDT","bar":"3Dutc","limit":"100"}),
 "history_3Dutc":get_json("okx_spot_history_3Dutc","https://www.okx.com/api/v5/market/history-candles",{"instId":"BTC-USDT","bar":"3Dutc","limit":"5"}),
}
okx["summary_1Dutc"]=summarize_okx(okx["candles_1Dutc"],86400000)
okx["summary_3Dutc"]=summarize_okx(okx["candles_3Dutc"],259200000)
okx["native_3D_vs_daily"]=compare_native_3d_to_daily(okx["candles_1Dutc"],okx["candles_3Dutc"])
okx["ws_3Dutc"]=ws_probe("okx_ws_3Dutc","wss://ws.okx.com/ws/v5/business",
                          {"op":"subscribe","args":[{"channel":"candle1Dutc","instId":"BTC-USDT"},{"channel":"candle3Dutc","instId":"BTC-USDT"}]})
summary["okx"]=okx

# Bybit Spot public REST and WebSocket. REST does not itself provide a confirm field.
bybit={
 "server_time":get_json("bybit_server_time","https://api.bybit.com/v5/market/time"),
 "instrument":get_json("bybit_spot_instrument","https://api.bybit.com/v5/market/instruments-info",{"category":"spot","symbol":"BTCUSDT"}),
 "ticker":get_json("bybit_spot_ticker","https://api.bybit.com/v5/market/tickers",{"category":"spot","symbol":"BTCUSDT"}),
 "kline_D":get_json("bybit_spot_kline_D","https://api.bybit.com/v5/market/kline",{"category":"spot","symbol":"BTCUSDT","interval":"D","limit":"5"}),
}
bybit["summary_D"]=summarize_bybit(bybit["kline_D"])
bybit["ws_D"]=ws_probe("bybit_ws_D","wss://stream.bybit.com/v5/public/spot",
                        {"op":"subscribe","args":["kline.D.BTCUSDT"]})
summary["bybit"]=bybit

# Gate.io Spot is tested as a tertiary/backup candidate. It provides native 1D,
# not native 3D; any 3D series must be derived and separately validated.
gateio={
 "instrument":get_json("gateio_spot_instrument","https://api.gateio.ws/api/v4/spot/currency_pairs/BTC_USDT"),
 "ticker":get_json("gateio_spot_ticker","https://api.gateio.ws/api/v4/spot/tickers",{"currency_pair":"BTC_USDT"}),
 "candles_1d":get_json("gateio_spot_candles_1d","https://api.gateio.ws/api/v4/spot/candlesticks",{"currency_pair":"BTC_USDT","interval":"1d","limit":"100"}),
}
def summarize_gateio(item):
    j=item.get("json") or []
    rows=[]
    for r in j:
        if len(r)<7: continue
        marker=r[7] if len(r)>7 else None
        rows.append({"ts":r[0],"open":r[5],"high":r[3],"low":r[4],"close":r[2],
                     "base_volume":r[6],"quote_volume":r[1],"window_closed":marker,
                     "ohlc_valid":valid_ohlc(r[5],r[3],r[4],r[2],r[6])})
    stamps=sorted(int(x["ts"]) for x in rows)
    unique=sorted(set(stamps))
    gaps=[{"from_ts":unique[i-1],"to_ts":unique[i],"delta_s":unique[i]-unique[i-1]}
          for i in range(1,len(unique)) if unique[i]-unique[i-1]!=86400]
    closed=[x for x in rows if str(x["window_closed"]).lower()=="true"]
    return {"rows":len(rows),"closed_rows":len(closed),"closed_marker_available":bool(rows) and all(x["window_closed"] is not None for x in rows),
            "ohlc_valid_all":bool(rows) and all(x["ohlc_valid"] for x in rows),
            "duplicate_timestamps":len(stamps)-len(unique),"continuity_pass":len(unique)>=2 and not gaps,
            "gap_or_interval_anomalies":gaps,"latest_rows":rows[-3:] if rows else [],
            "latest_closed":closed[-1] if closed else None}
gateio["summary_1d"]=summarize_gateio(gateio["candles_1d"])
summary["gateio"]=gateio

# Derive transport and eligibility separately; a completed test is not a provider PASS.
okx_rest=[okx[k].get("transport_status")=="PASS" for k in ("server_time","instrument","ticker","candles_1Dutc","candles_3Dutc")]
okx_closed=(okx["summary_1Dutc"].get("closed_rows",0)>0 and okx["summary_1Dutc"].get("ohlc_valid_all") and
            okx["summary_3Dutc"].get("closed_rows",0)>0 and okx["summary_3Dutc"].get("ohlc_valid_all"))
bybit_rest=[bybit[k].get("transport_status")=="PASS" for k in ("server_time","instrument","ticker","kline_D")]
summary["assessment"]={
 "okx_rest_transport_pass":all(okx_rest),
 "okx_instrument_identity_pass":any(x.get("instId")=="BTC-USDT" and x.get("instType")=="SPOT" and x.get("state")=="live" for x in ((okx["instrument"].get("json") or {}).get("data") or [])),
 "okx_native_1D_3D_closed_evidence":bool(okx_closed),
 "okx_1D_continuity_pass":okx["summary_1Dutc"].get("continuity_pass",False),
 "okx_3D_continuity_pass":okx["summary_3Dutc"].get("continuity_pass",False),
 "okx_native_3D_vs_daily_parity":okx["native_3D_vs_daily"].get("status"),
 "okx_ws_connected":okx["ws_3Dutc"].get("connected",False),
 "okx_ws_subscription_pass":okx["ws_3Dutc"].get("status")=="PASS",
 "bybit_rest_transport_pass":all(bybit_rest),
 "bybit_ws_connected":bybit["ws_D"].get("connected",False),
 "bybit_ws_subscription_pass":bybit["ws_D"].get("status")=="PASS",
 "bybit_ws_closed_marker_observed":bybit["ws_D"].get("closed_marker_observed",False),
 "gateio_rest_transport_pass":all(gateio[k].get("transport_status")=="PASS" for k in ("instrument","ticker","candles_1d")),
 "gateio_1D_closed_evidence":gateio["summary_1d"].get("closed_marker_available",False) and gateio["summary_1d"].get("closed_rows",0)>0,
 "gateio_1D_continuity_pass":gateio["summary_1d"].get("continuity_pass",False),
 "gateio_native_3D_available":False,
 "provider_promoted":False,
 "production_activated":False,
 "note":"Provider qualification is separate from production activation. Bybit HTTP 403 must be classified by its actual response body and runner egress region."
}
summary["completed_at"]=utc_now()
write_json("SUMMARY.json",summary)
lines=[
 "# M01 BTC Spot Provider Probe",
 "",
 f"- Started: {summary['started_at']}",
 f"- Completed: {summary['completed_at']}",
 f"- Runner OS: {summary['environment']['runner_os']}",
 f"- GitHub run: {summary['environment']['github_run_id']}",
 "",
 "## DNS",
 *[f"- {x['host']}: {x['status']} ({', '.join(x.get('addresses',[])) or x.get('error','')})" for x in summary["dns"]],
 "",
 "## Assessment",
 *[f"- {k}: {v}" for k,v in summary["assessment"].items()],
 "",
 "See SUMMARY.json and per-endpoint evidence JSON/raw payloads for full receipts."
]
with open(os.getenv("GITHUB_STEP_SUMMARY","/tmp/step-summary.md"),"w",encoding="utf-8") as f:
    f.write("\n".join(lines))
print(json.dumps(summary["assessment"],indent=2))
