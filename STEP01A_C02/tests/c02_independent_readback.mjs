import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
const ROOT="c02-artifacts";
const sha=b=>crypto.createHash("sha256").update(b).digest("hex");
const read=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),"utf8"));
const safe=p=>typeof p==="string"&&!path.isAbsolute(p)&&!p.split(/[\\/]+/).includes("..");
const checks=[];
const add=(name,ok,detail=null)=>checks.push({name,status:ok?"PASS":"FAIL",detail});
function allowed(r){
 try{
  const u=new URL(r.request_url),q=[...u.searchParams.entries()],d=Object.fromEntries(q);
  if(u.protocol!=="https:"||u.hostname!=="www.okx.com"||u.port!==""||u.username||u.password||u.hash||q.length!==Object.keys(d).length)return false;
  if(u.pathname==="/api/v5/public/instruments"){
   return JSON.stringify(q)===JSON.stringify([["instType","SPOT"],["instId","XTQQQ-USDT"]])||JSON.stringify(q)===JSON.stringify([["instType","SPOT"]]);
  }
  if(u.pathname==="/api/v5/market/ticker")return JSON.stringify(q)===JSON.stringify([["instId","XTQQQ-USDT"]]);
  if(u.pathname==="/api/v5/market/candles"||u.pathname==="/api/v5/market/history-candles"){
   if(d.instId!=="XTQQQ-USDT"||!["1D","1Dutc","3D","3Dutc"].includes(d.bar)||d.limit!=="5")return false;
   const base=[["instId","XTQQQ-USDT"],["bar",d.bar],["limit","5"]];
   if(u.pathname==="/api/v5/market/candles")return JSON.stringify(q)===JSON.stringify(base);
   return JSON.stringify(q)===JSON.stringify(base)||(q.length===4&&JSON.stringify(q.slice(0,3))===JSON.stringify(base)&&q[3][0]==="after"&&/^\d+$/.test(q[3][1]));
  }
  return false;
 }catch{return false;}
}
function validateRows(rows){
 if(!Array.isArray(rows))return {ok:false,reason:"NOT_ARRAY"};
 if(!rows.length)return {ok:true,reason:"EMPTY_DATA"};
 const seen=new Set(),ts=[];
 for(const row of rows){
  if(!Array.isArray(row)||row.length!==9||!/^\d+$/.test(String(row[0])))return {ok:false,reason:"ROW_SCHEMA"};
  const vals=row.slice(1,8).map(Number);
  if(!vals.every(Number.isFinite))return {ok:false,reason:"NON_NUMERIC"};
  const [o,h,l,c,v,vc,vq]=vals;
  if(h<Math.max(o,c,l)||l>Math.min(o,c,h)||h<l||Math.min(v,vc,vq)<0)return {ok:false,reason:"OHLC_VOLUME"};
  if(!["0","1"].includes(String(row[8])))return {ok:false,reason:"CONFIRM"};
  if(seen.has(String(row[0])))return {ok:false,reason:"DUPLICATE_TS"};
  seen.add(String(row[0]));ts.push(Number(row[0]));
 }
 if(ts.length>1&&ts.some((v,i)=>i>0&&v>ts[i-1]))return {ok:false,reason:"ORDER"};
 return {ok:true,reason:"PASS"};
}
function verify(){
 const ledger=read("TQQQ_STEP01A_C02_RECEIPT_LEDGER.json");
 const evidence=read("TQQQ_STEP01A_C02_MARKET_DATA_EVIDENCE.json");
 const cp=read("CHECKPOINT_LATEST.json");
 const prev=read("PREVIOUS_POINTER.json");
 add("parent_C_checkpoint_pinned",cp.parent.checkpoint_sha256==="eaaf2deafe96532ca3c222b5574104df281d9962f6567b7725d1bed37fa30d48"&&prev.previous_checkpoint_sha256===cp.parent.checkpoint_sha256);
 add("7TF_and_immutable_locks",JSON.stringify(cp.immutable_locks.active_timeframes)===JSON.stringify(["3D","6D","12D","18D","36D","48D","96D"])&&cp.immutable_locks["4D"]==="DISABLED"&&cp.immutable_locks.LAB17==="READ_ONLY"&&cp.immutable_locks.LAB22==="HOLD"&&cp.immutable_locks.R104==="PRESERVE"&&cp.immutable_locks.R105==="QUARANTINE"&&cp.immutable_locks.MPE_Phase_2==="LOCKED"&&cp.immutable_locks.Node_Memory_Resolver==="HOLD"&&cp.immutable_locks.STEP10_06==="BLOCKED_UNVERIFIED"&&cp.immutable_locks.R23_S00==="HOLD"&&cp.immutable_locks.paper_only&&cp.immutable_locks.live_off&&!cp.immutable_locks.live_order&&!cp.immutable_locks.testnet_order&&!cp.immutable_locks.canonical_MI_write&&!cp.immutable_locks.Radar_write);
 add("no_strategy_or_anchor_mutation",evidence.anchor_selected===false&&evidence.timeframe_aggregation_performed===false&&evidence.strategy_signal_emission===false&&evidence.data_used_for_prediction===false);
 add("request_ledger_nonempty",ledger.request_count===ledger.requests.length&&ledger.request_count>=2);
 add("GET_only_exact_public_allowlist",ledger.requests.every(r=>r.method==="GET"&&allowed(r)&&r.redirect_policy==="DENY_ALL_REDIRECTS"));
 add("no_order_or_private_endpoints",ledger.order_endpoint_calls===0&&ledger.private_endpoint_calls===0&&ledger.requests.every(r=>!r.request_path.includes("/trade/")&&!r.request_path.includes("/account/")));
 const ids=new Set();let rawOk=true,jsonOk=true,candleOk=true;
 for(const r of ledger.requests){
  if(ids.has(r.receipt_id))rawOk=false;ids.add(r.receipt_id);
  if(!r.raw_file||!safe(r.raw_file)||!fs.existsSync(path.join(ROOT,r.raw_file))||!r.raw_body_complete||!r.raw_sha256){rawOk=false;continue;}
  const b=fs.readFileSync(path.join(ROOT,r.raw_file));
  if(b.length!==r.raw_body_bytes||sha(b)!==r.raw_sha256){rawOk=false;continue;}
  try{
   const p=JSON.parse(b.toString("utf8"));
   if(r.http_status===200&&(String(p.code)!=="0"||!Array.isArray(p.data)))jsonOk=false;
   if(r.http_status===200&&r.request_path.includes("/candles")&&Array.isArray(p.data)){
    const v=validateRows(p.data);if(!v.ok)candleOk=false;
   }
  }catch{jsonOk=false;}
 }
 add("unique_receipt_ids",ids.size===ledger.requests.length);
 add("raw_bytes_and_SHA256_readback",rawOk);
 add("OKX_JSON_code_and_schema",jsonOk);
 add("candle_OHLC_volume_confirm_order_schema",candleOk);
 add("exact_instrument_identity_lane",evidence.canonical_asset_id==="TQQQ_NASDAQ"&&evidence.representation_id==="OKX_XTQQQ_NATIVE_SPOT_OHLC"&&evidence.instrument_identity_status!==undefined);
 add("ticker_and_candle_status_recorded",typeof evidence.ticker_status==="string"&&typeof evidence.current_candle_status==="string");
 add("freshness_not_promoted_without_TTL",evidence.freshness_sla==="UNKNOWN_BLOCKED_D26"&&evidence.ticker_freshness_threshold==="UNDEFINED_BY_D26_TTL_CONTRACT");
 const syntheticRow=["1","10","12","9","11","2","20","20","0"];
 add("SYNTHETIC_confirm0_not_closed",syntheticRow[8]==="0"&&validateRows([syntheticRow]).ok);
 const syntheticBad=["1","10","9","11","11","1","1","1","1"];
 add("SYNTHETIC_invalid_OHLC_rejected",!validateRows([syntheticBad]).ok);
 const failed=checks.filter(x=>x.status==="FAIL");
 const out={id:"TQQQ_STEP01A_C02_NODE_INDEPENDENT_VALIDATION",status:failed.length?"FAIL":"PASS",passed:checks.length-failed.length,failed:failed.length,checks,validated_at_utc:new Date().toISOString()};
 fs.writeFileSync(path.join(ROOT,"NODE_VALIDATION.json"),JSON.stringify(out,null,2)+"\n");
 console.log(JSON.stringify(out,null,2));
 return failed.length===0;
}
function verifyFinal(){
 const manifest=read("SHA256SUMS.json"),failures=[];let verified=0;
 for(const [rel,expected] of Object.entries(manifest.files||{})){
  if(!safe(rel)){failures.push("unsafe "+rel);continue;}
  const full=path.join(ROOT,rel);
  if(!fs.existsSync(full)){failures.push("missing "+rel);continue;}
  const b=fs.readFileSync(full);
  if(b.length!==expected.bytes||sha(b)!==expected.sha256)failures.push("hash/bytes "+rel);else verified++;
 }
 const cp=read("CHECKPOINT_LATEST.json"),node=read("NODE_VALIDATION.json"),latest=read("LATEST_POINTER.json");
 const cpBytes=fs.readFileSync(path.join(ROOT,"CHECKPOINT_LATEST.json"));
 const ok=!failures.length&&cp.validation?.node_independent_validation===node.status&&node.status==="PASS"&&latest.checkpoint_sha256===sha(cpBytes)&&latest.parent_checkpoint_sha256===cp.parent.checkpoint_sha256;
 const out={status:ok?"PASS":"FAIL",verified_files:verified,failures,node_independent_validation:node.status,manifest_sha256:sha(fs.readFileSync(path.join(ROOT,"SHA256SUMS.json")))};
 console.log(JSON.stringify(out,null,2));
 return ok;
}
process.exit((process.argv.includes("--verify-final")?verifyFinal():verify())?0:1);
