"use strict";
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),R=path.resolve("f-artifacts");
const sha=b=>crypto.createHash("sha256").update(b).digest("hex"),read=p=>JSON.parse(fs.readFileSync(path.join(R,p),"utf8"));
const PARENT="f260dbc7f1c729d55a5e5c4903c9cbbd9fff30fa2055239592513defa8ea3b18";
if(process.argv.includes("--verify-final")){
 const m=read("SHA256SUMS.json"),bad=[];
 for(const [n,v] of Object.entries(m.files||{})){const p=path.join(R,n);if(!fs.existsSync(p)){bad.push("missing:"+n);continue;}const b=fs.readFileSync(p);if(b.length!==v.bytes||sha(b)!==v.sha256)bad.push("hash:"+n);}
 const c=read("CHECKPOINT_LATEST.json");if(c.parent.checkpoint_sha256!==PARENT)bad.push("parent");
 if(c.immutable_locks.live_off!==true||c.immutable_locks.canonical_MI_write!==false||c.immutable_locks.Radar_write!==false)bad.push("locks");
 console.log(JSON.stringify({id:"F_NODE_FINAL_READBACK",status:bad.length?"FAIL":"PASS",verified_files:Object.keys(m.files||{}).length,failures:bad}));if(bad.length)process.exitCode=1;
}else{
 const r=read("F_ONCHAIN_AND_FRESHNESS_REPORT.json"),p=read("PYTHON_VALIDATION.json"),ledger=read("F_RECEIPT_LEDGER.json").entries;
 const bad=[];
 if(r.parent_E_checkpoint_sha256!==PARENT)bad.push("E parent");
 if(p.status!=="PASS")bad.push("Python validation");
 if(r.read_only.transactions_sent!==false||r.read_only.signatures_created!==false||r.read_only.orders_sent!==false)bad.push("read-only lock");
 if(ledger.some(x=>!x.raw_sha256))bad.push("raw hash missing");
 for(const name of ["Ethereum","Arbitrum"]){
  const v=r.evm_onchain_reads?.[name],a=r.api_current_multiplier_receipts?.[name];
  if(!v||v.status!=="PASS"||v.abi_output_word_count!==3||!v.matches_api_multiplier)bad.push(name+" ABI/API parity");
  if(!a||a.http_status!==200||a.currentMultiplier==null)bad.push(name+" fresh API receipt");
 }
 if(r.solana_onchain_read?.status!=="PASS"||!r.solana_onchain_read?.matches_api_multiplier)bad.push("Solana API/onchain parity");
 const out={id:"TQQQ_STEP01A_F_NODE_VALIDATION",status:bad.length?"FAIL":"PASS",passed:7-bad.length,failed:bad.length,failures:bad,validated_at_utc:new Date().toISOString()};
 fs.writeFileSync(path.join(R,"NODE_VALIDATION.json"),JSON.stringify(out,null,2)+"\n");console.log(JSON.stringify(out));if(bad.length)process.exitCode=1;
}
