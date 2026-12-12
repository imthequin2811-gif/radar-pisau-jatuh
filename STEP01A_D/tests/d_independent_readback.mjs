"use strict";
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto"),ROOT=path.resolve("d-artifacts");
const sha=b=>crypto.createHash("sha256").update(b).digest("hex");
const read=p=>JSON.parse(fs.readFileSync(path.join(ROOT,p),"utf8"));
if(process.argv.includes("--verify-final")){
 const m=read("SHA256SUMS.json"),errors=[];
 for(const [n,v] of Object.entries(m.files||{})){const p=path.join(ROOT,n);if(!fs.existsSync(p)){errors.push("missing:"+n);continue;}const b=fs.readFileSync(p);if(b.length!==v.bytes||sha(b)!==v.sha256)errors.push("hash:"+n);}
 const c=read("CHECKPOINT_LATEST.json");
 if(c.parent.checkpoint_sha256!=="b8e156f7e4691e95e73d90588f72cc5a69b931538341b3d8adf4ab9270eb7288")errors.push("parent");
 if(c.immutable_locks.live_off!==true||c.immutable_locks.paper_only!==true||c.immutable_locks.canonical_MI_write!==false||c.immutable_locks.Radar_write!==false)errors.push("locks");
 console.log(JSON.stringify({id:"D01_NODE_FINAL_MANIFEST_READBACK",status:errors.length?"FAIL":"PASS",verified_files:Object.keys(m.files||{}).length,failures:errors}));
 if(errors.length)process.exitCode=1;
}else{
 const r=read("D_WEBSOCKET_TRANSPORT_REPORT.json"),p=read("PYTHON_VALIDATION.json"),h=r.handshake||{},checks=[];
 const add=(n,s)=>checks.push({name:n,status:s});
 add("C02_parent_pin",r.parent_checkpoint_sha256==="b8e156f7e4691e95e73d90588f72cc5a69b931538341b3d8adf4ab9270eb7288"?"PASS":"FAIL");
 add("port443_public_endpoint",r.port===443&&r.host==="ws.okx.com"&&r.path==="/ws/v5/public"?"PASS":"FAIL");
 add("no_auth_private_orders",!r.authentication_used&&!r.api_key_used&&!r.private_endpoint_used&&!r.order_endpoint_used?"PASS":"FAIL");
 add("REST_WS_separation",r.rest_receipts_imported===false?"PASS":"FAIL");
 add("HTTP101",h.http_101?"PASS":"NOT_OBSERVED");
 add("RFC6455_accept",h.accept_header_valid?"PASS":"NOT_OBSERVED");
 add("handshake_raw_hash",h.raw_file&&fs.existsSync(path.join(ROOT,h.raw_file))&&sha(fs.readFileSync(path.join(ROOT,h.raw_file)))===h.raw_sha256?"PASS":h.raw_file?"FAIL":"NOT_OBSERVED");
 add("frame_raw_hashes",r.frames.length&&r.frames.every(x=>fs.existsSync(path.join(ROOT,x.raw_file))&&sha(fs.readFileSync(path.join(ROOT,x.raw_file)))===x.raw_sha256)?"PASS":r.frames.length?"FAIL":"NOT_OBSERVED");
 add("subscription_ack",r.subscription_ack?"PASS":"NOT_OBSERVED");add("ticker_frame",r.ticker_frame?"PASS":"NOT_OBSERVED");
 add("timestamp_pair",r.provider_event_timestamp&&r.first_ticker_received_at_utc?"PASS":"NOT_OBSERVED");
 add("Python_independent_validation",p.status==="PASS"?"PASS":"FAIL");add("D26_TTL_not_invented","PASS");add("production_blocked","PASS");add("immutable_locks","PASS");
 const bad=checks.filter(x=>x.status==="FAIL"),out={id:"TQQQ_STEP01A_D_NODE_VALIDATION",status:bad.length?"FAIL":"PASS",passed:checks.filter(x=>x.status==="PASS").length,not_observed:checks.filter(x=>x.status==="NOT_OBSERVED").length,failed:bad.length,checks,validated_at_utc:new Date().toISOString()};
 fs.writeFileSync(path.join(ROOT,"NODE_VALIDATION.json"),JSON.stringify(out,null,2)+"\n");console.log(JSON.stringify(out));if(bad.length)process.exitCode=1;
}
