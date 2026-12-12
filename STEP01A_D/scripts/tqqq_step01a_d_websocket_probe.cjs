#!/usr/bin/env node
"use strict";
const fs=require("node:fs"),path=require("node:path"),tls=require("node:tls"),crypto=require("node:crypto");
const OUT=path.resolve("d-artifacts"),HOST="ws.okx.com",PORT=443,WS_PATH="/ws/v5/public",INST="XTQQQ-USDT",GUID="258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
fs.mkdirSync(path.join(OUT,"raw"),{recursive:true});fs.mkdirSync(path.join(OUT,"parsed"),{recursive:true});
const iso=()=>new Date().toISOString(),sha=b=>crypto.createHash("sha256").update(b).digest("hex");
const put=(p,v)=>fs.writeFileSync(path.join(OUT,p),JSON.stringify(v,null,2)+"\n");
function clientFrame(op,payload){
 const p=Buffer.isBuffer(payload)?payload:Buffer.from(payload),m=crypto.randomBytes(4);let h;
 if(p.length<126)h=Buffer.from([128|op,128|p.length]);
 else if(p.length<65536){h=Buffer.alloc(4);h[0]=128|op;h[1]=128|126;h.writeUInt16BE(p.length,2);}
 else{h=Buffer.alloc(10);h[0]=128|op;h[1]=128|127;h.writeBigUInt64BE(BigInt(p.length),2);}
 const x=Buffer.alloc(p.length);for(let i=0;i<p.length;i++)x[i]=p[i]^m[i%4];return Buffer.concat([h,m,x]);
}
function parseFrame(b){
 if(b.length<2)return null;const op=b[0]&15,fin=!!(b[0]&128),masked=!!(b[1]&128);let n=b[1]&127,o=2;
 if(n===126){if(b.length<4)return null;n=b.readUInt16BE(2);o=4;}
 else if(n===127){if(b.length<10)return null;const z=b.readBigUInt64BE(2);if(z>1048576n)throw Error("frame_too_large");n=Number(z);o=10;}
 if(n>1048576)throw Error("frame_too_large");let m=null;if(masked){if(b.length<o+4)return null;m=b.subarray(o,o+4);o+=4;}
 if(b.length<o+n)return null;const raw=Buffer.from(b.subarray(0,o+n)),p=Buffer.from(b.subarray(o,o+n));if(m)for(let i=0;i<p.length;i++)p[i]^=m[i%4];
 return {opcode:op,fin,masked,payload:p,raw,rest:Buffer.from(b.subarray(o+n))};
}
function headers(raw){const a=raw.toString("latin1").split("\r\n"),status=a.shift()||"",h={};for(const s of a){const i=s.indexOf(":");if(i>0)h[s.slice(0,i).trim().toLowerCase()]=s.slice(i+1).trim();}return {status,headers:h};}
async function main(){
 if(process.argv.includes("--self-test")){
  const p=Buffer.from("D01_SYNTHETIC"),f=parseFrame(clientFrame(1,p));
  const a=crypto.createHash("sha1").update("dGhlIHNhbXBsZSBub25jZQ=="+GUID).digest("base64");
  if(!f||f.opcode!==1||!f.masked||!f.payload.equals(p)||a!=="s3pPLMBiTxaQ9kYGzzhZRbK+xOo=")throw Error("self_test_failed");
  console.log(JSON.stringify({id:"D01_NODE_SELF_TEST",status:"PASS",passed:2,failed:0,synthetic:true}));return;
 }
 const r={id:"TQQQ_STEP01A_D_WEBSOCKET_TRANSPORT_REPORT",created_at_utc:iso(),provider:"OKX",endpoint:"wss://ws.okx.com/ws/v5/public",host:HOST,port:PORT,path:WS_PATH,channel:"tickers",instrument:INST,public_only:true,authentication_used:false,api_key_used:false,private_endpoint_used:false,order_endpoint_used:false,rest_receipts_imported:false,parent_checkpoint_sha256:"b8e156f7e4691e95e73d90588f72cc5a69b931538341b3d8adf4ab9270eb7288",handshake:null,frames:[],subscription_ack:false,ticker_frame:false,provider_event_timestamp:null,first_ticker_received_at_utc:null,stable_window_ms:null,close:{reason:null,server_close_frame:false,closed_at_utc:null},transport_error:null,overall:"PARTIAL_WSS_NOT_VERIFIED"};
 let s=null,q=[],w=null,err=null,closed=false;const start=Date.now();
 const next=(ms)=>{if(q.length)return Promise.resolve(q.shift());if(err)return Promise.reject(err);if(closed)return Promise.resolve(null);return new Promise((resolve,reject)=>{const x={resolve,reject,t:null};x.t=setTimeout(()=>{if(w===x)w=null;resolve(null);},Math.max(1,ms));const rr=x.resolve,jj=x.reject;x.resolve=v=>{clearTimeout(x.t);rr(v);};x.reject=e=>{clearTimeout(x.t);jj(e);};w=x;});};
 try{
  r.connection_attempted_at_utc=iso();s=tls.connect({host:HOST,port:PORT,servername:HOST,rejectUnauthorized:true,ALPNProtocols:["http/1.1"]});
  s.on("data",b=>{if(w){const x=w;w=null;x.resolve(b);}else q.push(b);});
  s.on("error",e=>{err=e;if(w){const x=w;w=null;x.reject(e);}});
  s.on("close",()=>{closed=true;if(w){const x=w;w=null;x.resolve(null);}});
  await new Promise((resolve,reject)=>{s.once("secureConnect",resolve);s.once("error",reject);});
  r.tls={authorized:s.authorized,authorization_error:s.authorizationError||null,protocol:s.getProtocol(),alpn:s.alpnProtocol||null,remote_address:s.remoteAddress||null};
  const key=crypto.randomBytes(16).toString("base64"),accept=crypto.createHash("sha1").update(key+GUID).digest("base64");
  r.handshake={request_method:"GET",request_path:WS_PATH,request_host:HOST,request_key:key,expected_accept:accept,request_authentication:false};
  s.write("GET "+WS_PATH+" HTTP/1.1\r\nHost: "+HOST+"\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: "+key+"\r\nSec-WebSocket-Version: 13\r\nUser-Agent: TQQQ-STEP01A-D-READONLY/1.0\r\n\r\n");
  let b=Buffer.alloc(0),end=-1;while(end<0){const c=await next(12000);if(!c)throw Error("handshake_timeout_or_disconnect");b=Buffer.concat([b,c]);if(b.length>65536)throw Error("handshake_header_limit");end=b.indexOf("\r\n\r\n");}
  const raw=Buffer.from(b.subarray(0,end+4));fs.writeFileSync(path.join(OUT,"raw","ws_handshake_response.raw"),raw);
  const h=headers(raw),m=h.status.match(/^HTTP\/1\.[01]\s+(\d{3})/),code=m?Number(m[1]):null;
  r.handshake.response_status=code;r.handshake.response_status_line=h.status;r.handshake.response_headers=h.headers;r.handshake.raw_file="raw/ws_handshake_response.raw";r.handshake.raw_bytes=raw.length;r.handshake.raw_sha256=sha(raw);
  r.handshake.accept_header_valid=h.headers["sec-websocket-accept"]===accept;r.handshake.upgrade_header_valid=(h.headers.upgrade||"").toLowerCase()==="websocket";r.handshake.connection_upgrade_valid=(h.headers.connection||"").toLowerCase().split(",").map(x=>x.trim()).includes("upgrade");r.handshake.http_101=code===101;
  if(code!==101||!r.handshake.accept_header_valid||!r.handshake.upgrade_header_valid||!r.handshake.connection_upgrade_valid){r.overall="PARTIAL_WSS_HANDSHAKE_NOT_ACCEPTED";r.close.reason="handshake_not_accepted";r.close.closed_at_utc=iso();s.end();return r;}
  let fb=Buffer.from(b.subarray(end+4));
  async function readFrame(ms){const deadline=Date.now()+ms;while(true){const f=parseFrame(fb);if(f){fb=f.rest;return f;}const left=deadline-Date.now();if(left<=0)return null;const c=await next(left);if(!c)return null;fb=Buffer.concat([fb,c]);}}
  function save(f){
   const n=String(r.frames.length+1).padStart(3,"0"),rp="raw/ws_frame_"+n+".bin",pp="parsed/ws_frame_"+n+".json";fs.writeFileSync(path.join(OUT,rp),f.raw);
   let msg=null,parseError=null;if(f.opcode===1){try{msg=JSON.parse(f.payload.toString("utf8"));}catch(e){parseError=String(e.message||e);}}
   fs.writeFileSync(path.join(OUT,pp),JSON.stringify(msg===null?{text:f.payload.toString("utf8"),parse_error:parseError}:msg,null,2)+"\n");
   r.frames.push({index:r.frames.length+1,opcode:f.opcode,fin:f.fin,masked:f.masked,raw_file:rp,parsed_file:pp,raw_bytes:f.raw.length,raw_sha256:sha(f.raw),received_at_utc:iso()});return msg;
  }
  r.subscription_request_id="D01READONLY001";s.write(clientFrame(1,Buffer.from(JSON.stringify({id:r.subscription_request_id,op:"subscribe",args:[{channel:"tickers",instId:INST}]}))));r.subscription_sent_at_utc=iso();
  const deadline=Date.now()+20000;
  while(Date.now()<deadline&&(!r.subscription_ack||!r.ticker_frame)){
   const f=await readFrame(deadline-Date.now());if(!f)break;
   if(f.opcode===9){s.write(clientFrame(10,f.payload));continue;}
   if(f.opcode===8){save(f);r.close.server_close_frame=true;r.close.reason="server_close_before_ticker";break;}
   const msg=save(f);
   if(msg&&msg.event==="subscribe"&&msg.arg&&msg.arg.channel==="tickers"&&msg.arg.instId===INST)r.subscription_ack=true;
   if(msg&&msg.arg&&msg.arg.channel==="tickers"&&msg.arg.instId===INST&&Array.isArray(msg.data)&&msg.data.length){
    r.ticker_frame=true;r.provider_event_timestamp=msg.data[0].ts||null;r.first_ticker_received_at_utc=r.frames[r.frames.length-1].received_at_utc;r.ticker_data_fields=Object.keys(msg.data[0]).sort();
   }
   if(msg&&msg.event==="error")r.subscription_error={code:msg.code||null,message:msg.msg||null};
  }
  if(r.ticker_frame){
   const st=Date.now(),limit=st+5000;while(Date.now()<limit){const f=await readFrame(limit-Date.now());if(!f)break;if(f.opcode===9){s.write(clientFrame(10,f.payload));continue;}if(f.opcode===8){save(f);r.close.server_close_frame=true;r.close.reason="server_close_during_stability_window";break;}save(f);}r.stable_window_ms=Date.now()-st;
  }
  if(!r.close.server_close_frame){s.write(clientFrame(8,Buffer.from([3,232])));r.close.reason="client_initiated_normal_close_after_observation";}
  const cf=await readFrame(1500);if(cf&&cf.opcode===8){save(cf);r.close.server_close_frame=true;r.close.reason="server_close_acknowledged";}
  r.close.closed_at_utc=iso();s.end();r.connection_duration_ms=Date.now()-start;
  r.overall=(r.handshake.http_101&&r.handshake.accept_header_valid&&r.subscription_ack&&r.ticker_frame)?"PASS_INDEPENDENT_WSS_TICKER_RECEIPT":"PARTIAL_WSS_INCOMPLETE";return r;
 }catch(e){
  r.transport_error={name:e&&e.name||"Error",message:String(e&&e.message||e).slice(0,500),code:e&&e.code||null};r.close.reason="transport_error_or_timeout";r.close.closed_at_utc=iso();r.connection_duration_ms=Date.now()-start;r.overall="PARTIAL_WSS_TRANSPORT_NOT_VERIFIED";if(s)try{s.destroy();}catch(_){}
  return r;
 }
}
main().then(r=>{if(r){put("D_WEBSOCKET_TRANSPORT_REPORT.json",r);put("D_WEBSOCKET_RECEIPT.json",{id:"TQQQ_STEP01A_D_WEBSOCKET_RECEIPT",overall:r.overall,endpoint:r.endpoint,instrument:r.instrument,handshake:r.handshake,subscription_ack:r.subscription_ack,ticker_frame:r.ticker_frame,provider_event_timestamp:r.provider_event_timestamp,first_ticker_received_at_utc:r.first_ticker_received_at_utc,stable_window_ms:r.stable_window_ms,frames:r.frames,close:r.close,transport_error:r.transport_error});console.log(JSON.stringify({overall:r.overall,handshake:r.handshake&&r.handshake.response_status,ack:r.subscription_ack,ticker:r.ticker_frame,frames:r.frames.length,error:r.transport_error}));}}).catch(e=>{console.error(e);process.exitCode=1;});
