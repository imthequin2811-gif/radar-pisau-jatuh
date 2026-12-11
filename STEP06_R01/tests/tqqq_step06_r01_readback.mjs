import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
const ROOT="tqqq-step06-artifacts", sha=b=>crypto.createHash("sha256").update(b).digest("hex");
const read=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),"utf8"));
const checks=[], add=(name,ok)=>checks.push({name,status:ok?"PASS":"FAIL"});
const safe=p=>typeof p==="string"&&!path.isAbsolute(p)&&!p.split(/[\\/]+/).includes("..");
const bars=["1D","1Dutc","3D","3Dutc"], host="www.okx.com", latest="/api/v5/market/candles", history="/api/v5/market/history-candles";
function allowed(r){
 try{
  const u=new URL(r.request_url), q=[...u.searchParams.entries()], d=Object.fromEntries(q);
  if(u.protocol!=="https:"||u.hostname!==host||u.port!==""||![latest,history].includes(u.pathname)||q.length!==Object.keys(d).length)return false;
  if(d.instId!=="XTQQQ-USDT"||d.limit!=="300"||!bars.includes(d.bar))return false;
  if(u.pathname===latest)return q.length===3&&!d.after&&JSON.stringify(r.request_query)===JSON.stringify(q);
  return q.length===4&&/^\\d+$/.test(d.after||"")&&JSON.stringify(r.request_query)===JSON.stringify(q);
 }catch{return false}
}
function validRows(rows){
 if(!Array.isArray(rows))return false; const seen=new Set();
 for(const x of rows){
  if(!Array.isArray(x)||x.length!==9||!/^\\d+$/.test(String(x[0])))return false;
  const [o,h,l,c,v,vc,vq]=x.slice(1,8).map(Number);
  if(![o,h,l,c,v,vc,vq].every(Number.isFinite)||h<Math.max(o,c,l)||l>Math.min(o,c,h)||h<l||Math.min(v,vc,vq)<0||!["0","1"].includes(String(x[8]))||seen.has(String(x[0])))return false;
  seen.add(String(x[0]));
 }
 return true;
}
function verify(){
 const ledger=read("TQQQ_STEP06_R01_RECEIPT_LEDGER.json"), ev=read("TQQQ_STEP06_R01_MARKET_DATA_EVIDENCE.json"), cp=read("TQQQ_STEP06_R01_CHECKPOINT_LATEST.json"), prev=read("TQQQ_STEP06_R01_PREVIOUS_POINTER.json");
 add("exact_eight_requests",ledger.request_count===8&&ledger.requests.length===8);
 add("OKX_instrument_lane",ledger.provider==="OKX"&&ledger.instrument==="XTQQQ-USDT"&&ledger.market_lane==="OKX_XTQQQ_NATIVE_SPOT_OHLC");
 add("GET_only_host_path_query_allowlist",ledger.requests.every(r=>r.method==="GET"&&allowed(r)));
 add("redirects_denied",ledger.redirects_followed===0&&ledger.requests.every(r=>r.redirect_policy==="DENY_ALL_REDIRECTS"));
 add("no_orders_or_private_API",ledger.order_endpoint_calls===0&&ledger.private_endpoint_calls===0);
 add("R03_parent_hash_pinned",cp.parent.checkpoint_sha256==="dcd95756c631085a3d00233edaf40975bdf6c0e239a25423a5e7fd9e78bfc9c7"&&cp.parent.artifact_sha256==="d4a19929892318e55ab77b9130e732877291b7e39511db9d0c5a3429706d2920");
 add("previous_pointer_pinned",prev.previous_checkpoint_sha256===cp.parent.checkpoint_sha256&&prev.previous_manifest_sha256===cp.parent.manifest_sha256);
 add("7TF_and_immutable_locks",JSON.stringify(cp.preserved.active_timeframes)===JSON.stringify(["3D","6D","12D","18D","36D","48D","96D"])&&cp.preserved["4D"]==="DISABLED"&&cp.preserved.LAB17==="READ_ONLY"&&cp.preserved.LAB22==="HOLD"&&cp.preserved.R104==="PRESERVE"&&cp.preserved.R105==="QUARANTINE"&&cp.preserved.MPE_Phase_2==="LOCKED"&&cp.preserved.Node_Memory_Resolver==="HOLD"&&cp.preserved.STEP10_06==="BLOCKED_UNVERIFIED"&&cp.preserved.R23_S00==="HOLD"&&cp.preserved.paper_only&&cp.preserved.live_off&&!cp.preserved.live_order&&!cp.preserved.testnet_order&&!cp.preserved.canonical_MI_write&&!cp.preserved.Radar_write);
 add("no_anchor_aggregation_or_signals",ev.anchor_selected===false&&ev["7tf_aggregation_performed"]===false&&ev.strategy_signal_emission===false&&ev.data_used_for_prediction===false);
 add("all_four_bars_separate",JSON.stringify(Object.keys(ev.bars).sort())===JSON.stringify([...bars].sort()));
 let raw=true, schema=true, latestSeen=new Set(), historySeen=new Set();
 for(const r of ledger.requests){
  if(!r.raw_file||!safe(r.raw_file)||!fs.existsSync(r.raw_file)||r.http_status!==200||!r.raw_body_complete){raw=false;continue}
  const b=fs.readFileSync(r.raw_file); if(b.length!==r.raw_body_bytes||sha(b)!==r.raw_sha256){raw=false;continue}
  try{const p=JSON.parse(b.toString("utf8"));if(String(p.code)!=="0"||!validRows(p.data))schema=false;}catch{schema=false}
  const u=new URL(r.request_url),bar=u.searchParams.get("bar"); if(u.pathname===latest)latestSeen.add(bar);if(u.pathname===history)historySeen.add(bar);
 }
 add("raw_bytes_SHA256_readback",raw);
 add("OHLC_volume_confirm_schema",schema);
 add("latest_four_bars_received",bars.every(b=>latestSeen.has(b)));
 add("history_four_bars_probed",bars.every(b=>historySeen.has(b)));
 add("canonical_identity_representation",ev.canonical_asset_id==="TQQQ_NASDAQ"&&ev.representation_id==="OKX_XTQQQ_NATIVE_SPOT_OHLC"&&ev.instrument.instId==="XTQQQ-USDT"&&ev.instrument.state==="live");
 const failed=checks.filter(x=>x.status!=="PASS");
 const out={id:"TQQQ_STEP06_R01_NODE_INDEPENDENT_VALIDATION",status:failed.length?"FAIL":"PASS",passed:checks.length-failed.length,failed:failed.length,checks,validated_at_utc:new Date().toISOString()};
 fs.writeFileSync(path.join(ROOT,"NODE_INDEPENDENT_VALIDATION.json"),JSON.stringify(out,null,2)+"\n");
 console.log(JSON.stringify(out,null,2));return failed.length===0;
}
function verifyFinal(){
 const m=read("TQQQ_STEP06_R01_SHA256SUMS.json"), failures=[];let verified=0;
 for(const [rel,expected] of Object.entries(m.files||{})){
  if(!safe(rel)){failures.push("unsafe "+rel);continue}
  const full=path.join(ROOT,rel);if(!fs.existsSync(full)){failures.push("missing "+rel);continue}
  const b=fs.readFileSync(full);if(b.length!==expected.bytes||sha(b)!==expected.sha256)failures.push("hash/bytes "+rel);else verified++;
 }
 const cp=read("TQQQ_STEP06_R01_CHECKPOINT_LATEST.json"),node=read("NODE_INDEPENDENT_VALIDATION.json");
 const ok=!failures.length&&cp.validation.node_independent_validation===node.status&&cp.parent.checkpoint_sha256==="dcd95756c631085a3d00233edaf40975bdf6c0e239a25423a5e7fd9e78bfc9c7";
 const out={status:ok?"PASS":"FAIL",verified_files:verified,failures,node_independent_validation:node.status,final_manifest_sha256:sha(fs.readFileSync(path.join(ROOT,"TQQQ_STEP06_R01_SHA256SUMS.json")))};
 console.log(JSON.stringify(out,null,2));return ok;
}
process.exit((process.argv.includes("--verify-final")?verifyFinal():verify())?0:1);
