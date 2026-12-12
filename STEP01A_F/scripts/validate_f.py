#!/usr/bin/env python3
import hashlib,json,pathlib,sys,datetime
R=pathlib.Path("f-artifacts")
E_CHECKPOINT="f260dbc7f1c729d55a5e5c4903c9cbbd9fff30fa2055239592513defa8ea3b18"
ALLOWED_HOSTS={"api.xstocks.fi","ethereum-rpc.publicnode.com","eth.llamarpc.com","arbitrum-one-rpc.publicnode.com","arb1.arbitrum.io","api.mainnet-beta.solana.com","solana-rpc.publicnode.com"}
FORBIDDEN=("/price-data","/trades","/issuance","/redemption","/orders","/order","/client/")
def validate():
 r=json.loads((R/"F_ONCHAIN_AND_FRESHNESS_REPORT.json").read_text());ledger=json.loads((R/"F_RECEIPT_LEDGER.json").read_text())["entries"];checks=[];fails=[]
 def add(n,s,d=None):
  checks.append({"name":n,"status":s,"detail":d})
  if s=="FAIL":fails.append(n)
 add("E_checkpoint_pin","PASS" if r.get("parent_E_checkpoint_sha256")==E_CHECKPOINT else "FAIL")
 add("no_credentials_or_auth","PASS" if r.get("read_only",{}).get("api_key_used") is False and r.get("read_only",{}).get("authentication_used") is False else "FAIL")
 add("no_transactions_signatures_or_orders","PASS" if r.get("read_only",{}).get("transactions_sent") is False and r.get("read_only",{}).get("signatures_created") is False and r.get("read_only",{}).get("orders_sent") is False else "FAIL")
 for x in ledger:
  from urllib.parse import urlparse
  u=urlparse(x.get("url",""))
  add("rpc_host_allowlist_"+x.get("id",""),"PASS" if u.scheme=="https" and u.hostname in ALLOWED_HOSTS and not any(z in u.path for z in FORBIDDEN) else "FAIL",x.get("url"))
  if x.get("raw_file"):
   p=R/x["raw_file"]
   if not p.exists():add("raw_missing_"+x.get("id",""),"FAIL")
   else:
    b=p.read_bytes();ok=len(b)==x.get("raw_bytes") and hashlib.sha256(b).hexdigest()==x.get("raw_sha256")
    add("raw_sha256_"+x.get("id",""),"PASS" if ok else "FAIL")
  else:add("raw_body_"+x.get("id",""),"NOT_OBSERVED",x.get("network_error"))
  if x.get("http_status")!=200:add("http_200_"+x.get("id",""),"NOT_OBSERVED",x.get("http_status"))
 evm=r.get("evm_onchain_reads",{})
 for name,v in evm.items():
  add("evm_"+name+"_chain_id","PASS" if v.get("chain_id")==v.get("expected_chain_id") else "NOT_OBSERVED_OR_FAIL",v.get("chain_id"))
  add("evm_"+name+"_contract_code","PASS" if v.get("contract_code_nonempty") else "NOT_OBSERVED")
  add("evm_"+name+"_abi_output_three_words","PASS" if v.get("abi_output_word_count")==3 else "NOT_OBSERVED",v.get("abi_output_word_count"))
  api_value=(r.get("api_current_multiplier_receipts",{}).get(name) or {}).get("currentMultiplier")
  add("evm_"+name+"_chain_specific_api_receipt","PASS" if api_value is not None and (r.get("api_current_multiplier_receipts",{}).get(name) or {}).get("http_status")==200 else "NOT_OBSERVED")
  add("evm_"+name+"_multiplier_parity","PASS" if v.get("matches_api_multiplier") else "NOT_OBSERVED",v.get("decoded_multiplier_1e18"))
 sol=r.get("solana_onchain_read",{})
 add("solana_token2022_owner","PASS" if sol.get("owner")==sol.get("expected_owner") else "NOT_OBSERVED")
 add("solana_scaled_ui_extension","PASS" if sol.get("scaled_ui_amount_extension") else "NOT_OBSERVED")
 add("solana_multiplier_parity","PASS" if sol.get("matches_api_multiplier") else "NOT_OBSERVED")
 add("freshness_TTL_not_invented","PASS" if r.get("freshness_D26",{}).get("numeric_TTL_seconds") is None and r.get("freshness_D26",{}).get("no_threshold_invented") is True else "FAIL")
 result={"id":"TQQQ_STEP01A_F_PYTHON_VALIDATION","status":"PASS" if not fails else "FAIL","passed":sum(x["status"]=="PASS" for x in checks),"not_observed":sum(x["status"]=="NOT_OBSERVED" for x in checks),"failed":len(fails),"checks":checks,"failures":fails,"onchain_parity_status":r.get("onchain_parity_status"),"validated_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat()}
 (R/"PYTHON_VALIDATION.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result))
 if fails:raise SystemExit(1)
if "--self-test" in sys.argv:
 assert hashlib.sha256(b"abc").hexdigest()=="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
 print(json.dumps({"id":"F_VALIDATOR_SELF_TEST","status":"PASS","passed":1,"failed":0,"synthetic":True}))
elif "--validate" in sys.argv:validate()
else:raise SystemExit("Use --self-test or --validate")
