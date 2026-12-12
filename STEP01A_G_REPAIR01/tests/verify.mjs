import fs from 'node:fs'; import path from 'node:path'; import crypto from 'node:crypto';
const O=path.join(process.cwd(),'g-artifacts'), R=JSON.parse(fs.readFileSync(path.join(O,'G_REPAIR01_EXECUTION_REPORT.json'),'utf8')), L=JSON.parse(fs.readFileSync(path.join(O,'G_REPAIR01_RECEIPT_LEDGER.json'),'utf8'));
const P='0xfdddb57878ef9d6f681ec4381dcb626b9e69ac86', IMPL={Ethereum:'0xd865ce1b07540b5ede20e8298f48da69770fe22e',Arbitrum:'0x65c40d624af3b18c109fbf87b7deff34cdc5f19b'};
const E=[[1000000000000000000n,1000603800351800000n,1759276500n],[1000603800351800000n,2001207600703600000n,1763629200n],[2001207600703600000n,2003444222081451000n,1767225300n],[2003444222081451000n,2005746722379927200n,1774437600n],[2005746722379927200n,2008976295242212000n,1782261000n],[2008976295242212000n,2011690597937267500n,1790136000n]];
const checks=[], sha=b=>crypto.createHash('sha256').update(b).digest('hex'), ck=(id,ok,d='')=>checks.push({id,status:ok?'PASS':'FAIL',detail:d}), ev=R.rpc_evidence||[];
function raw(label){const x=ev.find(y=>y.label===label);if(!x||!x.raw_file)throw Error('missing raw '+label);const b=fs.readFileSync(path.join(O,x.raw_file));if(sha(b)!==x.raw_sha256)throw Error('raw hash mismatch '+label);const j=JSON.parse(b.toString());if(j.error)throw Error('rpc error '+label);return j.result;}
if(process.argv.includes('--verify-final')){
 const M=JSON.parse(fs.readFileSync(path.join(O,'G_REPAIR01_SHA256SUMS.json'),'utf8')), Q=JSON.parse(fs.readFileSync(path.join(O,'G_REPAIR01_PACKAGE_RECEIPT.json'),'utf8'));let n=0;
 for(const [p,s] of Object.entries(M.files)){const b=fs.readFileSync(path.join(O,p));if(b.length!==s.bytes||sha(b)!==s.sha256)throw Error('manifest mismatch '+p);n++;}
 const b=fs.readFileSync(path.join(O,Q.package));if(b.length!==Q.bytes||sha(b)!==Q.sha256)throw Error('package SHA mismatch');
 const v={id:'G_REPAIR01_FINAL_READBACK_VALIDATION_R01',status:'PASS',manifest_files:n,package_sha256:sha(b)};fs.writeFileSync(path.join(O,'G_REPAIR01_FINAL_READBACK_VALIDATION.json'),JSON.stringify(v,null,2)+'\n');console.log(JSON.stringify(v));process.exit(0);
}
try{
 let n=0,bad=[];for(const x of L.entries||[]){if(!x.raw_file)continue;const p=path.join(O,x.raw_file),ok=fs.existsSync(p)&&fs.statSync(p).size===x.raw_bytes&&sha(fs.readFileSync(p))===x.raw_sha256;if(ok)n++;else bad.push(x.raw_file);}
 ck('RAW_RECEIPT_SHA256',bad.length===0,'verified='+n+'; failed='+bad.join(','));
 for(const c of ['Ethereum','Arbitrum']){const a=raw('RPC_'+c+'_impl_slot_latest'),b=raw('RPC_'+c+'_impl_slot_parent_F'),id=BigInt(raw('RPC_'+c+'_chain_id'));ck(c+'_LATEST_SLOT',('0x'+a.slice(-40)).toLowerCase()===IMPL[c]);ck(c+'_PARENT_F_SLOT',('0x'+b.slice(-40)).toLowerCase()===IMPL[c]);ck(c+'_CHAIN_ID',id===BigInt(c==='Ethereum'?1:42161));}
 const n1=Number(BigInt(raw('RPC_Arbitrum_multiplier_updates_length_latest'))),nf=Number(BigInt(raw('RPC_Arbitrum_multiplier_updates_length_parent_F')));ck('ARBITRUM_ARRAY_LENGTH',n1===7&&nf===7,'latest='+n1+'; parentF='+nf);
 function tuple(label){const v=raw(label),s=v.slice(2);if(s.length!==192)throw Error('bad tuple '+label);return [BigInt('0x'+s.slice(0,64)),BigInt('0x'+s.slice(64,128)),BigInt('0x'+s.slice(128,192))];}
 let arr=true;for(let i=0;i<7;i++){const a=tuple('RPC_Arbitrum_multiplier_update_latest_'+i),b=tuple('RPC_Arbitrum_multiplier_update_parent_F_'+i),e=i===0?[10n**18n,10n**18n,0n]:E[i-1];if(a.some((v,j)=>v!==b[j])||a.some((v,j)=>v!==e[j]))arr=false;}ck('ARBITRUM_ARRAY_HISTORICAL_VALUES',arr);
 const tx=raw('RPC_Arbitrum_upgrade_tx'),rec=raw('RPC_Arbitrum_upgrade_receipt');let ok=false;
 try{const b=Buffer.from(tx.input.slice(10),'hex'),impl='0x'+b.subarray(12,32).toString('hex'),off=Number(BigInt('0x'+b.subarray(32,64).toString('hex'))),size=Number(BigInt('0x'+b.subarray(off,off+32).toString('hex'))),inner=b.subarray(off+32,off+32+size),a=inner.subarray(4),ao=Number(BigInt('0x'+a.subarray(0,32).toString('hex'))),count=Number(BigInt('0x'+a.subarray(ao,ao+32).toString('hex'))),t=[];
 for(let i=0;i<count;i++){const p=ao+32+i*96;t.push([BigInt('0x'+a.subarray(p,p+32).toString('hex')),BigInt('0x'+a.subarray(p+32,p+64).toString('hex')),BigInt('0x'+a.subarray(p+64,p+96).toString('hex'))]);}
 const match=count===6&&t.every((x,i)=>x.every((v,j)=>v===E[i][j])), up=rec.logs.some(x=>x.address.toLowerCase()===P&&x.topics?.[0]?.toLowerCase()==='0xbc7cd75a20ee27fd9adebab32041f755214dbc6bffa90cc0225b39da2e5c2d3b'&&x.topics?.[1]?.toLowerCase().endsWith(impl.slice(2)));
 ok=tx.to.toLowerCase()===P&&impl===IMPL.Arbitrum&&Number(BigInt(tx.blockNumber))===479569213&&inner.subarray(0,4).toString('hex')==='944e4469'&&rec.status==='0x1'&&up&&match;
 }catch(e){checks.push({id:'UPGRADE_TX_DECODE',status:'FAIL',detail:String(e)});}
 if(!checks.some(x=>x.id==='UPGRADE_TX_DECODE'))ck('UPGRADE_TX_DECODE',ok);
 ck('FRESHNESS_UNKNOWN',R.provider_freshness_sla==='UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA');ck('PRODUCTION_LOCK',R.production_eligibility==='BLOCKED'&&R.paper_only===true&&R.live_off===true);
}catch(e){checks.push({id:'NODE_VALIDATOR_EXCEPTION',status:'FAIL',detail:String(e)});}
const passed=checks.filter(x=>x.status==='PASS').length, v={id:'G_REPAIR01_NODE_VALIDATION_R01',status:passed===checks.length?'PASS':'PARTIAL',passed,total:checks.length,checks};fs.writeFileSync(path.join(O,'G_REPAIR01_NODE_VALIDATION.json'),JSON.stringify(v,null,2)+'\n');console.log(JSON.stringify(v));
