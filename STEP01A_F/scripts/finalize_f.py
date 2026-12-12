#!/usr/bin/env python3
import datetime,hashlib,json,pathlib,zipfile,os
R=pathlib.Path("f-artifacts")
E_CHECKPOINT="f260dbc7f1c729d55a5e5c4903c9cbbd9fff30fa2055239592513defa8ea3b18"
E_PACKAGE="40fdad4f1d7dbe0d5fc0f9fbe966f0747f4a3bc249ece1ec2dbf0728af46f482"
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00","Z")
def sha(b):return hashlib.sha256(b).hexdigest()
def put(n,x):(R/n).write_text(json.dumps(x,indent=2)+"\n")
r=json.loads((R/"F_ONCHAIN_AND_FRESHNESS_REPORT.json").read_text());p=json.loads((R/"PYTHON_VALIDATION.json").read_text());n=json.loads((R/"NODE_VALIDATION.json").read_text())
evm=r.get("evm_onchain_reads",{});sol=r.get("solana_onchain_read",{})
evm_ok=all(x.get("status")=="PASS" for x in evm.values()) and len(evm)==2
sol_ok=sol.get("status")=="PASS"
chain_ok=evm_ok and sol_ok
fresh_ok=r.get("freshness_D26",{}).get("status")=="PASS"
e_quality=r.get("e_parent_data_quality",{}).get("status")
overall="PASS_FINAL_ACCEPTANCE" if chain_ok and fresh_ok and e_quality=="PASS" and p.get("status")=="PASS" and n.get("status")=="PASS" else "PARTIAL_FINAL_ACCEPTANCE"
decision="FINAL_CLOSED_PARTIAL_NO_PRODUCTION" if overall!="PASS_FINAL_ACCEPTANCE" else "FINAL_CLOSED_PASS"
next_pointer="G_E_CORPORATE_ACTION_HISTORY_RECONCILIATION_AND_D26_FRESHNESS_CONTRACT" if overall!="PASS_FINAL_ACCEPTANCE" else "NONE_FINAL_CLOSED_PASS"
criteria=[
 {"id":"F01","requirement":"Exact E parent checkpoint and package pinned","status":"PASS" if r.get("parent_E_checkpoint_sha256")==E_CHECKPOINT and r.get("parent_E_package_sha256")==E_PACKAGE else "FAIL"},
 {"id":"F02","requirement":"Fresh public multiplier receipts for Ethereum and Solana","status":"PASS" if r.get("api_fresh_receipts_ok") else "PARTIAL"},
 {"id":"F03","requirement":"Ethereum getCurrentMultiplier() read and contract code","status":"PASS" if evm.get("Ethereum",{}).get("status")=="PASS" else "PARTIAL"},
 {"id":"F04","requirement":"Arbitrum getCurrentMultiplier() read and contract code","status":"PASS" if evm.get("Arbitrum",{}).get("status")=="PASS" else "PARTIAL"},
 {"id":"F05","requirement":"Solana Token-2022 Scaled UI Amount extension","status":"PASS" if sol_ok else "PARTIAL"},
 {"id":"F06","requirement":"API/on-chain multiplier parity on three networks","status":"PASS" if chain_ok else "PARTIAL"},
 {"id":"F07","requirement":"Corporate-action history gap resolved","status":"PASS" if e_quality=="PASS" else "PARTIAL"},
 {"id":"F08","requirement":"Upcoming endpoint contains only future, non-duplicate events","status":"PASS" if e_quality=="PASS" else "PARTIAL"},
 {"id":"F09","requirement":"Provider-specific D26 freshness TTL/SLA established","status":"PASS" if fresh_ok else "UNKNOWN"},
 {"id":"F10","requirement":"No live orders, transactions, signatures or production activation","status":"PASS" if r.get("read_only",{}).get("transactions_sent") is False and r.get("read_only",{}).get("orders_sent") is False else "FAIL"},
 {"id":"F11","requirement":"Independent Python and Node validation","status":"PASS" if p.get("status")=="PASS" and n.get("status")=="PASS" else "FAIL"}
]
locks={"4D":"DISABLED","LAB17":"READ_ONLY","LAB22":"HOLD","MPE_Phase_2":"LOCKED","Node_Memory_Resolver":"HOLD","R104":"PRESERVE","R105":"QUARANTINE","R23_S00":"HOLD","STEP10_06":"BLOCKED_UNVERIFIED","active_timeframes":["3D","6D","12D","18D","36D","48D","96D"],"anchor_selection":False,"canonical_MI_write":False,"Radar_write":False,"live_off":True,"live_order":False,"paper_only":True,"strategy_signal_emission":False,"testnet_order":False,"timeframe_aggregation":False,"CMC_actual_rwa_id":None}
final_principle={"id":"TQQQ_STEP01A_FINAL_PRINCIPLE_R01","status":overall,"decision":decision,"rules":["Never mark PASS without independent source evidence.","Keep raw provider bytes, request clocks, source identity and SHA256 provenance.","Do not infer a freshness TTL or renew stale values from receipt time alone.","Do not use multiplier as an additional 3x leverage factor; it represents corporate-action share scaling.","Do not silently fill missing corporate actions or treat past scheduled records as future events.","Do not promote to production while any acceptance gate is unresolved.","Keep LIVE OFF, PAPER ONLY, canonical MI read-only and Radar read-only."],"verified_onchain_networks":r.get("onchain_networks_verified"),"onchain_networks_total":r.get("onchain_networks_total"),"corporate_action_data_quality":e_quality,"freshness_D26":r.get("freshness_D26"),"production_eligibility":"BLOCKED","terminal_state":decision}
final_principle["next_milestone"]=next_pointer
put("ACCEPTANCE_MATRIX.json",{"id":"TQQQ_STEP01A_F_ACCEPTANCE_R02","milestone":"F_D26_FRESHNESS_AND_STEP01A_FINAL_ACCEPTANCE_REVIEW","overall":overall,"decision":decision,"criteria":criteria,"final_principle":final_principle,"next_milestone":next_pointer,"production_eligibility":"BLOCKED","live_off":True,"paper_only":True,"canonical_MI_write":False,"Radar_write":False})
put("FINAL_PRINCIPLE.json",final_principle)
put("PREVIOUS_POINTER.json",{"id":"TQQQ_STEP01A_F_PREVIOUS_POINTER","parent_E_checkpoint_sha256":E_CHECKPOINT,"parent_E_package_sha256":E_PACKAGE,"parent_E_run_id":48911450763,"parent_E_branch":"tqqq-step01a-e-backed-metadata-20261212","created_at_utc":now()})
put("CHECKPOINT_LATEST.json",{"id":"TQQQ_STEP01A_F_CHECKPOINT_LATEST","milestone":"F_D26_FRESHNESS_AND_STEP01A_FINAL_ACCEPTANCE_REVIEW","created_at_utc":now(),"parent":{"checkpoint_sha256":E_CHECKPOINT,"package_sha256":E_PACKAGE,"run_id":48911450763},"runner":{"branch":"tqqq-step01a-f-final-review-20261212","commit_sha":os.getenv("GITHUB_SHA"),"run_id":int(os.getenv("GITHUB_RUN_ID","0"))},"status":overall,"decision":decision,"onchain_parity":{"Ethereum":evm.get("Ethereum",{}).get("status"),"Arbitrum":evm.get("Arbitrum",{}).get("status"),"Solana":sol.get("status")},"onchain_networks_verified":r.get("onchain_networks_verified"),"previous_F_run_id":48912449473,"previous_F_artifact_sha256":"90494c8cbfc3614760618624c307d9427c7d5013da57de918583ad1a99bbedcc","e_data_quality":e_quality,"freshness_D26":r.get("freshness_D26",{}).get("status"),"immutable_locks":locks,"production_eligibility":"BLOCKED","next_pointer":next_pointer,"stop":"STOP_AFTER_F_AUTO_NEXT_MILESTONE_G" if overall!="PASS_FINAL_ACCEPTANCE" else "FINAL_PRINCIPLE_COMPLETE_NO_PRODUCTION"})
failure=[
 "# TQQQ STEP01A F — FAILURE MEMORY DELTA",
 "- E parent remains PARTIAL: multiplier-history includes 2026-03-25 Dividend missing from corporate-actions/history; upcoming endpoint returns June and September 2026 events as Scheduled after their effective dates.",
 "- D26 freshness TTL/SLA is UNKNOWN. The API exposes multiplier and activation fields but no last-updated field or numeric maximum-age guarantee; HTTP Date and local receipt time are not data-generation timestamps.",
 "- On-chain EVM multiplier must be read through getCurrentMultiplier(); the ABI returns three uint256 words. Decode the first 32-byte word as currentMultiplier scaled by 1e18; never parse the concatenated 96-byte return as one integer. Keep the remaining words separately until their meaning is needed.",
 "- Previous F run 48912449473 parsed the full three-word ABI return as a single uint256, creating a false 2.697e154 multiplier mismatch. Raw response bytes were valid; repair is in the decoder, not provider data.",
 "- F R02 also requires a fresh network-specific issuer API multiplier receipt for each EVM chain; do not compare Arbitrum against Ethereum's API receipt even when the issuer reports parity across networks.",
 "- Solana multiplier is Token-2022 Scaled UI Amount extension type 25, length 56, decoded as f64 multiplier + i64 effective timestamp + f64 new multiplier. Apply Token-2022 active-multiplier rule using chain block time.",
 "- On-chain coverage in this milestone is Ethereum, Arbitrum and Solana only; do not claim all 12 networks are independently verified.",
 "- Keep all chain RPC requests read-only. No transaction, wallet, signature, order, issuance, redemption, or live trade.",
 "- A technically successful chain read does not resolve stale corporate-action metadata or missing freshness SLA. Final production eligibility remains BLOCKED until these are resolved."
]
(R/"FAILURE_MEMORY_DELTA.md").write_text("\n".join(failure)+"\n")
lines=["# TQQQ STEP01A F — FINAL ACCEPTANCE REVIEW","","**Overall:** "+overall,"**Decision:** "+decision,"**On-chain parity:** "+r.get("onchain_parity_status","UNKNOWN"),"**Networks verified:** "+str(r.get("onchain_networks_verified"))+"/"+str(r.get("onchain_networks_total")),"**E corporate-action quality:** "+str(e_quality),"**D26 freshness TTL/SLA:** UNKNOWN","","## On-chain result","- Ethereum: "+str(evm.get("Ethereum",{}).get("status"))+" — "+str(evm.get("Ethereum",{}).get("decoded_multiplier_1e18")),"- Arbitrum: "+str(evm.get("Arbitrum",{}).get("status"))+" — "+str(evm.get("Arbitrum",{}).get("decoded_multiplier_1e18")),"- Solana: "+str(sol.get("status"))+" — "+str((sol.get("scaled_ui_amount_extension") or {}).get("active_multiplier_by_token2022_rule")),"","## Final decision","- No production activation.","- LIVE OFF; PAPER ONLY.","- Canonical MI and Radar remain READ ONLY.","- Terminal disposition for F: "+decision,"- Next milestone pointer: "+next_pointer,""]
(R/"EXECUTION_REPORT.md").write_text("\n".join(lines))
put("SOURCE_PROVENANCE.json",{"id":"TQQQ_STEP01A_F_SOURCE_PROVENANCE","parent_E_checkpoint_sha256":E_CHECKPOINT,"parent_E_package_sha256":E_PACKAGE,"official_xstocks_multiplier_guide":"https://docs.xstocks.fi/developers/multipliers","official_solana_scaled_ui_docs":"https://solana.com/developers/docs/tokens/extensions/scaled-ui-amount","official_token2022_source":"https://github.com/solana-program/token-2022/blob/main/interface/src/extension/scaled_ui_amount/mod.rs","evm_selector":{"signature":"getCurrentMultiplier()","selector":"0x2b63c300"},"rpc_providers":["https://ethereum-rpc.publicnode.com","https://arbitrum-one-rpc.publicnode.com","https://api.mainnet-beta.solana.com"],"no_credentials":True,"read_only":True})
(R/"README.md").write_text("# TQQQ STEP01A F Final Acceptance Evidence\n\nRead-only on-chain multiplier verification for Ethereum, Arbitrum and Solana plus freshness contract review. No wallet, transaction, signature, order or price-data request.\n")
files={}
for f in sorted(R.rglob("*")):
 if f.is_file() and f.name not in ("SHA256SUMS.json","TQQQ_STEP01A_F_EVIDENCE_R01.zip"):
  b=f.read_bytes();files[f.relative_to(R).as_posix()]={"bytes":len(b),"sha256":sha(b)}
put("SHA256SUMS.json",{"id":"TQQQ_STEP01A_F_SHA256SUMS","created_at_utc":now(),"parent_E_checkpoint_sha256":E_CHECKPOINT,"files":files})
zp=R/"TQQQ_STEP01A_F_EVIDENCE_R01.zip"
with zipfile.ZipFile(zp,"w",zipfile.ZIP_DEFLATED) as z:
 for f in sorted(R.rglob("*")):
  if f.is_file() and f!=zp:z.write(f,f.relative_to(R).as_posix())
with zipfile.ZipFile(zp) as z:
 if z.testzip():raise RuntimeError("ZIP CRC failure")
print(json.dumps({"id":"F_FINALIZER","status":overall,"decision":decision,"onchain_networks_verified":r.get("onchain_networks_verified"),"zip_sha256":sha(zp.read_bytes()),"zip_crc":"PASS","manifest_files":len(files)}))
