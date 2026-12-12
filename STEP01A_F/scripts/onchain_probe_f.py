#!/usr/bin/env python3
import base64,datetime,hashlib,json,pathlib,struct,sys,time,urllib.error,urllib.parse,urllib.request
from decimal import Decimal,InvalidOperation
R=pathlib.Path("f-artifacts")
for d in ("raw","parsed"): (R/d).mkdir(parents=True,exist_ok=True)
E_CHECKPOINT_SHA="f260dbc7f1c729d55a5e5c4903c9cbbd9fff30fa2055239592513defa8ea3b18"
E_PACKAGE_SHA="40fdad4f1d7dbe0d5fc0f9fbe966f0747f4a3bc249ece1ec2dbf0728af46f482"
E_ARTIFACT_SHA="d6e4fd6f0443e634df29e4c434769d52bc25f9a6a89dafd4583d5081d6f819ed"
E_RUN_ID=48911450763
API="https://api.xstocks.fi/api/v2"
EXPECTED_E_MULTIPLIER="2.0116905979372675"
EVM_ADDRESS="0xfdddb57878ef9d6f681ec4381dcb626b9e69ac86"
SOL_MINT="XsjQP3iMAaQ3kQScQKthQpx9ALRbjKAjQtHg6TFomoc"
TOKEN_2022_OWNER="TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"
GET_CURRENT_MULTIPLIER_SELECTOR="0x2b63c300"
TOL=Decimal("1e-12")
ledger=[]
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z")
def sha(b): return hashlib.sha256(b).hexdigest()
def dec(v):
 try:return Decimal(str(v))
 except (InvalidOperation,TypeError,ValueError):return None
def put(n,x):(R/n).write_text(json.dumps(x,indent=2)+"\n")
def safe_headers(h):
 out={}
 for k,v in h.items():
  if k.lower() in ("set-cookie","cookie","authorization","proxy-authorization","x-api-key"):continue
  out[k]=v
 return out
def request(url,label,method="GET",payload=None):
 start=utc();data=None if payload is None else json.dumps(payload,separators=(",",":")).encode()
 headers={"Accept":"application/json","User-Agent":"TQQQ-STEP01A-F-READONLY/1.0"}
 if data is not None:headers["Content-Type"]="application/json"
 req=urllib.request.Request(url,data=data,method=method,headers=headers)
 status=None;rh={};body=None;err=None
 try:
  with urllib.request.urlopen(req,timeout=30) as resp:
   status=getattr(resp,"status",None);rh=safe_headers(resp.headers);body=resp.read()
 except urllib.error.HTTPError as e:
  status=e.code;rh=safe_headers(e.headers or {});body=e.read()
 except Exception as e:
  err={"type":type(e).__name__,"message":str(e)[:500]}
 end=utc();raw_rel=pathlib.Path("raw")/(label+".raw")
 item={"id":label,"url":url,"method":method,"request_payload":payload,"request_started_at_utc":start,"request_completed_at_utc":end,"local_receipt_at_utc":end,"http_status":status,"response_headers":rh,"headers_redacted":True,"raw_file":None,"raw_bytes":None,"raw_sha256":None,"parse_status":"NO_BODY","network_error":err}
 parsed=None
 if body is not None:
  (R/raw_rel).write_bytes(body);item.update({"raw_file":raw_rel.as_posix(),"raw_bytes":len(body),"raw_sha256":sha(body)})
  try:
   parsed=json.loads(body.decode("utf-8"));item["parse_status"]="JSON_PASS"
   (R/"parsed"/(label+".json")).write_text(json.dumps(parsed,indent=2)+"\n")
  except Exception as e:item["parse_status"]="JSON_PARSE_FAIL";item["parse_error"]=str(e)[:300]
 ledger.append(item);return item,parsed
def rpc_call(url,label,method,params):
 return request(url,label,"POST",{"jsonrpc":"2.0","id":1,"method":method,"params":params})
def first_success(candidates,label,method,params):
 attempts=[]
 for i,url in enumerate(candidates):
  item,obj=rpc_call(url,label+"_TRY"+str(i+1),method,params)
  attempts.append({"url":url,"http_status":item.get("http_status"),"parse_status":item.get("parse_status"),"raw_sha256":item.get("raw_sha256"),"error":item.get("network_error")})
  if item.get("http_status")==200 and isinstance(obj,dict) and "error" not in obj and obj.get("result") is not None:
   return item,obj,attempts
 return (ledger[-1] if ledger else None),None,attempts
def decode_get_current_multiplier(raw):
 if not isinstance(raw,str) or not raw.startswith("0x"): raise ValueError("eth_call result is not hex")
 data=raw[2:]
 if len(data)!=192: raise ValueError("getCurrentMultiplier ABI result must contain exactly 3 uint256 words")
 words=[int(data[i:i+64],16) for i in range(0,len(data),64)]
 scaled=Decimal(words[0])/Decimal(10**18)
 return {"abi_output_word_count":len(words),"raw_return_words_uint256":[str(x) for x in words],"raw_current_multiplier_uint256":str(words[0]),"decoded_multiplier_1e18":str(scaled),"opaque_return_words_uint256":[str(x) for x in words[1:]]}
def evm_chain(name,chain_id,urls,expected):
 out={"network":name,"expected_chain_id":chain_id,"contract":EVM_ADDRESS,"method":"getCurrentMultiplier()","selector":GET_CURRENT_MULTIPLIER_SELECTOR,"rpc_attempts":{}}
 vals={}
 for method,params in [
  ("eth_chainId",[]),("eth_blockNumber",[]),("eth_getCode",[EVM_ADDRESS,"latest"]),("eth_call",[{"to":EVM_ADDRESS,"data":GET_CURRENT_MULTIPLIER_SELECTOR},"latest"])
 ]:
  item,obj,attempts=first_success(urls,"EVM_"+name+"_"+method,method,params)
  out["rpc_attempts"][method]=attempts
  vals[method]=(obj or {}).get("result") if obj else None
 out["chain_id_hex"]=vals.get("eth_chainId")
 try:out["chain_id"]=int(vals["eth_chainId"],16) if vals.get("eth_chainId") else None
 except Exception:out["chain_id"]=None
 out["block_number_hex"]=vals.get("eth_blockNumber")
 try:out["block_number"]=int(vals["eth_blockNumber"],16) if vals.get("eth_blockNumber") else None
 except Exception:out["block_number"]=None
 code=vals.get("eth_getCode")
 out["contract_code_nonempty"]=bool(code and code not in ("0x","0x0"))
 out["eth_call_result"]=vals.get("eth_call")
 out["api_expected_multiplier"]=str(expected) if expected is not None else None
 try:
  decoded=decode_get_current_multiplier(vals.get("eth_call"))
  out.update(decoded)
  out["matches_api_multiplier"]=expected is not None and abs(Decimal(decoded["decoded_multiplier_1e18"])-dec(expected))<=TOL
 except Exception as e:
  out.update({"abi_output_word_count":None,"raw_return_words_uint256":None,"raw_current_multiplier_uint256":None,"decoded_multiplier_1e18":None,"opaque_return_words_uint256":None,"matches_api_multiplier":False,"decode_error":str(e)[:300]})
 out["status"]="PASS" if out["chain_id"]==chain_id and out["contract_code_nonempty"] and out["matches_api_multiplier"] else "PARTIAL"
 return out
def parse_solana_scaled_ui(data,block_time):
 # Token-2022 extended Mint: base/padding/account-type occupies bytes 0..165; TLV starts at 166.
 off=166;found=None;tlv=[]
 while off+4<=len(data):
  et=int.from_bytes(data[off:off+2],"little");ln=int.from_bytes(data[off+2:off+4],"little")
  if et==0 and ln==0:break
  if off+4+ln>len(data):break
  tlv.append({"offset":off,"extension_type":et,"length":ln})
  if et==25 and ln==56:
   payload=data[off+4:off+4+ln]
   authority=payload[:32]
   multiplier=struct.unpack("<d",payload[32:40])[0]
   effective=struct.unpack("<q",payload[40:48])[0]
   new=struct.unpack("<d",payload[48:56])[0]
   current=new if block_time is not None and block_time>=effective else multiplier
   found={"extension_offset":off,"extension_type":et,"extension_length":ln,"authority_hex":authority.hex(),"multiplier":multiplier,"new_multiplier_effective_timestamp":effective,"new_multiplier":new,"block_time_unix":block_time,"active_multiplier_by_token2022_rule":current}
   break
  off+=4+ln
 return found,tlv
def main():
 api={}
 for net in ("Ethereum","Arbitrum","Solana"):
  item,obj=request(API+"/public/assets/TQQQx/multiplier?network="+urllib.parse.quote(net,safe=""),"API_CURRENT_MULTIPLIER_"+net)
  d=(obj or {}).get("data",obj or {})
  api[net]={"http_status":item.get("http_status"),"raw_sha256":item.get("raw_sha256"),"currentMultiplier":d.get("currentMultiplier"),"newMultiplier":d.get("newMultiplier"),"activationDateTime":d.get("activationDateTime"),"reason":d.get("reason"),"response_fields":sorted(d.keys()) if isinstance(d,dict) else []}
 # EVM read-only contract calls; each chain is compared to its own fresh issuer API receipt.
 evm={
  "Ethereum":evm_chain("Ethereum",1,["https://ethereum-rpc.publicnode.com","https://eth.llamarpc.com"],api["Ethereum"].get("currentMultiplier")),
  "Arbitrum":evm_chain("Arbitrum",42161,["https://arbitrum-one-rpc.publicnode.com","https://arb1.arbitrum.io/rpc"],api["Arbitrum"].get("currentMultiplier"))
 }
 # Solana Token-2022 Scaled UI Amount extension read; no transaction or signature.
 sol_item,sol_obj,sol_attempts=first_success(["https://api.mainnet-beta.solana.com","https://solana-rpc.publicnode.com"],"SOLANA_TQQQX_GET_ACCOUNT_INFO","getAccountInfo",[SOL_MINT,{"encoding":"base64","commitment":"confirmed"}])
 sol={"mint":SOL_MINT,"expected_owner":TOKEN_2022_OWNER,"rpc_attempts":sol_attempts,"http_status":sol_item.get("http_status") if sol_item else None}
 if sol_obj:
  val=((sol_obj.get("result") or {}).get("value") or {})
  ctx=(sol_obj.get("result") or {}).get("context") or {}
  sol["slot"]=ctx.get("slot");sol["owner"]=val.get("owner");sol["space"]=val.get("space")
  arr=val.get("data")
  try:raw=base64.b64decode(arr[0]) if isinstance(arr,list) else None
  except Exception:raw=None
  sol["account_data_bytes"]=len(raw) if raw else None
  if raw:
   bt_item,bt_obj=rpc_call("https://api.mainnet-beta.solana.com","SOLANA_TQQQX_GET_BLOCK_TIME","getBlockTime",[sol["slot"]])
   sol["block_time_http_status"]=bt_item.get("http_status")
   sol["block_time_unix"]=(bt_obj or {}).get("result")
   ext,tlv=parse_solana_scaled_ui(raw,sol.get("block_time_unix"))
   sol["tlv_extensions"]=tlv;sol["scaled_ui_amount_extension"]=ext
   if ext:
    api_value=dec(api["Solana"].get("currentMultiplier"))
    chain_value=dec(ext.get("active_multiplier_by_token2022_rule"))
    sol["matches_api_multiplier"]=bool(api_value is not None and chain_value is not None and abs(api_value-chain_value)<=TOL)
   else:sol["matches_api_multiplier"]=False
  else:sol["matches_api_multiplier"]=False
 else:sol["matches_api_multiplier"]=False
 sol["status"]="PASS" if sol.get("owner")==TOKEN_2022_OWNER and sol.get("scaled_ui_amount_extension") and sol.get("matches_api_multiplier") else "PARTIAL"
 evm_all=all(x.get("status")=="PASS" for x in evm.values())
 sol_ok=sol.get("status")=="PASS"
 api_ok=len(api)==3 and all(x.get("http_status")==200 and x.get("currentMultiplier") is not None for x in api.values())
 report={"id":"TQQQ_STEP01A_F_ONCHAIN_AND_FRESHNESS_REPORT","created_at_utc":utc(),"parent_E_checkpoint_sha256":E_CHECKPOINT_SHA,"parent_E_package_sha256":E_PACKAGE_SHA,"parent_E_artifact_sha256":E_ARTIFACT_SHA,"parent_E_run_id":E_RUN_ID,"api_current_multiplier_receipts":api,"evm_onchain_reads":evm,"solana_onchain_read":sol,"api_fresh_receipts_ok":api_ok,"evm_onchain_parity":evm_all,"solana_onchain_parity":sol_ok,"onchain_networks_verified":sum(1 for x in evm.values() if x.get("status")=="PASS")+(1 if sol_ok else 0),"onchain_networks_total":3,"onchain_parity_status":"PASS" if evm_all and sol_ok else "PARTIAL","freshness_D26":{"status":"UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA","numeric_TTL_seconds":None,"provider_last_updated_field_present":False,"evidence":"The public multiplier response exposes currentMultiplier, newMultiplier, activationDateTime and reason but no provider last-updated timestamp or documented maximum-age/SLA. HTTP Date and local receipt time do not establish data-generation time.","no_threshold_invented":True},"read_only":{"api_key_used":False,"authentication_used":False,"json_rpc_methods_only":["eth_chainId","eth_blockNumber","eth_getCode","eth_call","getAccountInfo","getBlockTime"],"transactions_sent":False,"wallets_used":False,"signatures_created":False,"orders_sent":False,"price_data_endpoint_called":False,"canonical_MI_write":False,"Radar_write":False},"e_parent_data_quality":{"status":"PARTIAL","missing_corporate_action_history_event":{"effectiveTimeUtc":"2026-03-25T11:20:00.000Z","reason":"Dividend","previousMultiplier":2.003444222081451,"multiplier":2.0057467223799272},"stale_upcoming_event_effective_times":["2026-06-24T00:30:00.000Z","2026-09-23T04:00:00.000Z"]},"production_eligibility":"BLOCKED"}
 put("F_ONCHAIN_AND_FRESHNESS_REPORT.json",report)
 put("F_RECEIPT_LEDGER.json",{"id":"TQQQ_STEP01A_F_RECEIPT_LEDGER","created_at_utc":utc(),"entries":ledger})
 print(json.dumps({"id":"F_PROBE_RESULT","api":api,"evm":evm,"solana":sol,"onchain_parity_status":report["onchain_parity_status"],"freshness_D26":report["freshness_D26"]["status"]}))
if "--self-test" in sys.argv:
 assert GET_CURRENT_MULTIPLIER_SELECTOR=="0x2b63c300"
 assert len(E_CHECKPOINT_SHA)==64 and len(E_PACKAGE_SHA)==64
 sample="0x"+format(int(Decimal("2.0116905979372675")*Decimal(10**18)),"064x")+format(1,"064x")+format(6,"064x")
 decoded=decode_get_current_multiplier(sample)
 assert decoded["abi_output_word_count"]==3 and decoded["decoded_multiplier_1e18"]=="2.0116905979372675"
 assert decoded["opaque_return_words_uint256"]==["1","6"]
 sample=bytearray(166+4+56);sample[166:168]=(25).to_bytes(2,"little");sample[168:170]=(56).to_bytes(2,"little")
 sample[170+32:170+40]=struct.pack("<d",2.5);sample[170+40:170+48]=struct.pack("<q",2**62);sample[170+48:170+56]=struct.pack("<d",0.0)
 ext,_=parse_solana_scaled_ui(bytes(sample),100)
 assert ext and ext["active_multiplier_by_token2022_rule"]==2.5
 print(json.dumps({"id":"F_PYTHON_SELF_TEST","status":"PASS","passed":3,"failed":0,"synthetic":True}))
elif "--probe" in sys.argv:main()
else:raise SystemExit("Use --self-test or --probe")
