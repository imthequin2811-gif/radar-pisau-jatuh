#!/usr/bin/env python3
import base64,hashlib,json,pathlib,struct,sys,datetime
ROOT=pathlib.Path("d-artifacts")
def parse_frame(raw):
 if len(raw)<2: raise ValueError("short_frame")
 op,b1=raw[0]&15,raw[1]; masked=bool(b1&128); n=b1&127; off=2
 if n==126:
  if len(raw)<4: raise ValueError("short_extended")
  n=struct.unpack(">H",raw[2:4])[0];off=4
 elif n==127:
  if len(raw)<10: raise ValueError("short_extended")
  n=struct.unpack(">Q",raw[2:10])[0];off=10
 mask=None
 if masked:
  if len(raw)<off+4: raise ValueError("short_mask")
  mask=raw[off:off+4];off+=4
 if len(raw)!=off+n: raise ValueError("length_mismatch")
 p=bytearray(raw[off:])
 if mask:
  for i in range(len(p)):p[i]^=mask[i%4]
 return op,bytes(p)
def self_test():
 p=b"D01_SYNTHETIC";m=b"\x01\x02\x03\x04";x=bytes(p[i]^m[i%4] for i in range(len(p)));raw=bytes([129,128|len(p)])+m+x
 op,decoded=parse_frame(raw);assert op==1 and decoded==p
 print(json.dumps({"id":"D01_PYTHON_SELF_TEST","status":"PASS","passed":1,"failed":0,"synthetic":True}))
def validate():
 r=json.loads((ROOT/"D_WEBSOCKET_TRANSPORT_REPORT.json").read_text());checks=[];fails=[];msgs=[]
 def add(n,s,d=None):
  checks.append({"name":n,"status":s,"detail":d})
  if s=="FAIL":fails.append(n)
 add("official_port_443_public_endpoint","PASS" if r.get("host")=="ws.okx.com" and r.get("port")==443 and r.get("path")=="/ws/v5/public" else "FAIL")
 add("public_only_no_auth_private_or_order","PASS" if r.get("public_only") is True and not r.get("authentication_used") and not r.get("api_key_used") and not r.get("private_endpoint_used") and not r.get("order_endpoint_used") else "FAIL")
 add("REST_WS_separation","PASS" if r.get("rest_receipts_imported") is False else "FAIL")
 h=r.get("handshake") or {};hp=h.get("raw_file")
 if hp and (ROOT/hp).exists():
  raw=(ROOT/hp).read_bytes();ok=len(raw)==h.get("raw_bytes") and hashlib.sha256(raw).hexdigest()==h.get("raw_sha256")
  add("raw_handshake_SHA256","PASS" if ok else "FAIL")
  text=raw.decode("latin1");lines=text.split("\r\n");accept=[x.split(":",1)[1].strip() for x in lines if x.lower().startswith("sec-websocket-accept:")]
  exp=base64.b64encode(hashlib.sha1((h.get("request_key","")+"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
  add("HTTP101_RFC6455_accept","PASS" if lines[0].startswith("HTTP/1.1 101") and accept and accept[0]==exp and h.get("accept_header_valid") else "FAIL")
 else:
  add("raw_handshake_SHA256","NOT_OBSERVED");add("HTTP101_RFC6455_accept","NOT_OBSERVED")
 for item in r.get("frames",[]):
  p=ROOT/item["raw_file"]
  if not p.exists():add("frame_"+str(item.get("index"))+"_raw","FAIL");continue
  raw=p.read_bytes();ok=len(raw)==item.get("raw_bytes") and hashlib.sha256(raw).hexdigest()==item.get("raw_sha256")
  add("frame_"+str(item.get("index"))+"_SHA256","PASS" if ok else "FAIL")
  if ok:
   try:
    op,payload=parse_frame(raw)
    if op==1:msgs.append(json.loads(payload.decode("utf8")))
   except Exception as e:add("frame_"+str(item.get("index"))+"_parse","FAIL",str(e))
 ack=any(x.get("event")=="subscribe" and (x.get("arg") or {}).get("channel")=="tickers" and (x.get("arg") or {}).get("instId")=="XTQQQ-USDT" for x in msgs)
 tick=next((x for x in msgs if (x.get("arg") or {}).get("channel")=="tickers" and (x.get("arg") or {}).get("instId")=="XTQQQ-USDT" and isinstance(x.get("data"),list) and x["data"]),None)
 add("exact_subscription_ack","PASS" if ack else "NOT_OBSERVED");add("exact_ticker_frame","PASS" if tick else "NOT_OBSERVED")
 ts=(tick or {}).get("data",[{}])[0].get("ts") if tick else None
 add("provider_timestamp_local_receive","PASS" if ts and r.get("first_ticker_received_at_utc") else "NOT_OBSERVED")
 add("C02_parent_checkpoint_pin","PASS" if r.get("parent_checkpoint_sha256")=="b8e156f7e4691e95e73d90588f72cc5a69b931538341b3d8adf4ab9270eb7288" else "FAIL")
 result={"id":"TQQQ_STEP01A_D_PYTHON_VALIDATION","status":"PASS" if not fails else "FAIL","transport_status":"PASS" if h.get("http_101") and h.get("accept_header_valid") and ack and tick else "PARTIAL","passed":sum(x["status"]=="PASS" for x in checks),"not_observed":sum(x["status"]=="NOT_OBSERVED" for x in checks),"failed":len(fails),"checks":checks,"failures":fails,"provider_event_timestamp":ts,"validated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
 (ROOT/"PYTHON_VALIDATION.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
 if fails:raise SystemExit(1)
if "--self-test" in sys.argv:self_test()
elif "--validate" in sys.argv:validate()
else:raise SystemExit("Use --self-test or --validate")
