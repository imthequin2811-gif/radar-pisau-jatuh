#!/usr/bin/env python3
import datetime as dt, hashlib, importlib.util, json, pathlib, shutil, subprocess, sys, zipfile
from decimal import Decimal
ROOT=pathlib.Path.cwd(); OUT=ROOT/'g-artifacts'; F=ROOT/'STEP01A_F/scripts/onchain_probe_f.py'
PROXY='0xfdddb57878ef9d6f681ec4381dcb626b9e69ac86'; SLOT='0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc'
IMPL={'Ethereum':'0xd865ce1b07540b5ede20e8298f48da69770fe22e','Arbitrum':'0x65c40d624af3b18c109fbf87b7deff34cdc5f19b'}
F_BLOCK={'Ethereum':26610997,'Arbitrum':532534671}; CHAIN={'Ethereum':1,'Arbitrum':42161}
URLS={'Ethereum':['https://ethereum-rpc.publicnode.com','https://eth.llamarpc.com'],'Arbitrum':['https://arbitrum-one-rpc.publicnode.com','https://arb1.arbitrum.io/rpc']}
UPGRADE='0x06096fb99111edfd0a4ce4f93d214dbb87a056bbe200510b246314ae3388aca8'; UPGRADE_BLOCK=479569213
UPGRADE_SELECTOR='0x4f1ef286'; INIT_V4='0x944e4469'; LEN_SEL='0x5666795d'; ITEM_SEL='0xd9bef6c3'
UPGRADED_TOPIC='0xbc7cd75a20ee27fd9adebab32041f755214dbc6bffa90cc0225b39da2e5c2d3b'
G_CKPT='3ce7c806ebf8b548b0ee8d2b16e4576bfa1384d05db7b0bc2d834254b56ed4b1'; G_ZIP='6ac8715e1c20a33b12f7a7a45907c8052d09c28f558e53c192ef69af953674b9'
F_CKPT='c1bde165a529761a4da573080246b68208b7130e42f3e6c75271a80b6f35abb1'; F_ZIP='10ba1fcac7b6e27c9f35ac2941b6111688c02cd412433c922363fa6448599adf'
F_COMMIT='a7120e2aa94b87dfcb87df22453496ef25ca1c1f'
EVENTS=[(1000000000000000000,1000603800351800000,1759276500),(1000603800351800000,2001207600703600000,1763629200),(2001207600703600000,2003444222081451000,1767225300),(2003444222081451000,2005746722379927200,1774437600),(2005746722379927200,2008976295242212000,1782261000),(2008976295242212000,2011690597937267500,1790136000)]
LOCKS={'LAB17':'READ_ONLY','LAB22':'HOLD','MPE_Phase_2':'LOCKED','Node_Memory_Resolver':'HOLD','R104':'PRESERVE','R105':'QUARANTINE','R23_S00':'HOLD','STEP10_06':'BLOCKED_UNVERIFIED','active_timeframes':['3D','6D','12D','18D','36D','48D','96D'],'4D':'DISABLED','canonical_MI_write':False,'Radar_write':False,'live_off':True,'live_order':False,'paper_only':True,'strategy_signal_emission':False,'testnet_order':False,'timeframe_aggregation':False,'CMC_actual_rwa_id':None}
def sha(b): return hashlib.sha256(b).hexdigest()
def write(p,o): p.write_text(json.dumps(o,indent=2)+'\n')
def words(v,n=3):
 if not isinstance(v,str) or not v.startswith('0x') or len(v)!=2+n*64: raise ValueError('bad ABI words')
 s=v[2:]; return [int(s[i:i+64],16) for i in range(0,len(s),64)]
def impl_from_slot(v):
 if not isinstance(v,str) or len(v)!=66: raise ValueError('bad EIP1967 slot')
 return '0x'+v[-40:].lower()
def decode_upgrade(inp):
 if not inp.startswith(UPGRADE_SELECTOR): raise ValueError('not upgradeToAndCall')
 b=bytes.fromhex(inp[10:]); new='0x'+b[12:32].hex(); off=int.from_bytes(b[32:64],'big')
 size=int.from_bytes(b[off:off+32],'big'); inner=b[off+32:off+32+size]
 if len(inner)!=size or '0x'+inner[:4].hex()!=INIT_V4: raise ValueError('initialize_v4 calldata missing')
 a=inner[4:]; arr_off=int.from_bytes(a[:32],'big'); count=int.from_bytes(a[arr_off:arr_off+32],'big'); start=arr_off+32
 if start+count*96>len(a): raise ValueError('tuple array truncated')
 entries=[]
 for i in range(count):
  p=start+i*96; entries.append((int.from_bytes(a[p:p+32],'big'),int.from_bytes(a[p+32:p+64],'big'),int.from_bytes(a[p+64:p+96],'big')))
 return new,entries
def parent_helper():
 if not F.exists(): raise FileNotFoundError('Pinned F helper not found')
 spec=importlib.util.spec_from_file_location('parent_f_probe',F); m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
 m.R=OUT; m.ledger.clear(); (OUT/'raw').mkdir(parents=True,exist_ok=True); (OUT/'parsed').mkdir(parents=True,exist_ok=True); return m
def probe():
 ancestry=subprocess.run(['git','merge-base','--is-ancestor',F_COMMIT,'HEAD']).returncode==0
 if not ancestry: raise RuntimeError('Parent F commit is not an ancestor of isolated runner')
 h=parent_helper(); evidence=[]
 def rpc(c,m,p,label):
  item,obj,attempts=h.first_success(URLS[c],label,m,p); result=obj.get('result') if isinstance(obj,dict) else None
  rec={'chain':c,'method':m,'label':label,'params':p,'http_status':item.get('http_status') if item else None,'parse_status':item.get('parse_status') if item else None,'raw_file':item.get('raw_file') if item else None,'raw_sha256':item.get('raw_sha256') if item else None,'attempts':attempts,'result':result,'error':item.get('network_error') if item else None}
  evidence.append(rec); return result,rec
 def chain(c):
  cid,_=rpc(c,'eth_chainId',[],f'RPC_{c}_chain_id'); latest,_=rpc(c,'eth_blockNumber',[],f'RPC_{c}_latest_block')
  sl,_=rpc(c,'eth_getStorageAt',[PROXY,SLOT,'latest'],f'RPC_{c}_impl_slot_latest')
  sf,_=rpc(c,'eth_getStorageAt',[PROXY,SLOT,hex(F_BLOCK[c])],f'RPC_{c}_impl_slot_parent_F')
  code,_=rpc(c,'eth_getCode',[PROXY,'latest'],f'RPC_{c}_proxy_code_latest'); ic,_=rpc(c,'eth_getCode',[IMPL[c],'latest'],f'RPC_{c}_implementation_code_latest')
  try:
   ci=int(cid,16); lb=int(latest,16); il=impl_from_slot(sl); ip=impl_from_slot(sf)
   ok=ci==CHAIN[c] and lb>=F_BLOCK[c] and il==IMPL[c] and ip==IMPL[c] and code not in (None,'0x') and ic not in (None,'0x')
  except Exception as e: return {'status':'PARTIAL','error':str(e)}
  return {'status':'PASS' if ok else 'PARTIAL','chain_id':ci,'latest_block':lb,'parent_F_block':F_BLOCK[c],'latest_implementation':il,'parent_F_implementation':ip,'expected_implementation':IMPL[c],'latest_pin_pass':il==IMPL[c],'parent_F_pin_pass':ip==IMPL[c],'latest_slot_raw':sl,'parent_F_slot_raw':sf,'proxy_code_nonempty':code not in (None,'0x'),'implementation_code_nonempty':ic not in (None,'0x')}
 eth=chain('Ethereum'); arb=chain('Arbitrum'); hist={'status':'NOT_RUN'}
 if arb['status']=='PASS':
  ln,_=rpc('Arbitrum','eth_call',[{'to':PROXY,'data':LEN_SEL},'latest'],'RPC_Arbitrum_multiplier_updates_length_latest')
  lf,_=rpc('Arbitrum','eth_call',[{'to':PROXY,'data':LEN_SEL},hex(F_BLOCK['Arbitrum'])],'RPC_Arbitrum_multiplier_updates_length_parent_F')
  try: n1=int(ln,16); nF=int(lf,16)
  except Exception: n1=nF=-1
  a1=[]; aF=[]
  if 0<=n1<=64 and 0<=nF<=64:
   for i in range(max(n1,nF)):
    data=ITEM_SEL+format(i,'064x')
    if i<n1:
     v,r=rpc('Arbitrum','eth_call',[{'to':PROXY,'data':data},'latest'],f'RPC_Arbitrum_multiplier_update_latest_{i}')
     try: a1.append({'index':i,'values':words(v),'raw_file':r['raw_file'],'raw_sha256':r['raw_sha256']})
     except Exception as e: a1.append({'index':i,'error':str(e)})
    if i<nF:
     v,r=rpc('Arbitrum','eth_call',[{'to':PROXY,'data':data},hex(F_BLOCK['Arbitrum'])],f'RPC_Arbitrum_multiplier_update_parent_F_{i}')
     try: aF.append({'index':i,'values':words(v),'raw_file':r['raw_file'],'raw_sha256':r['raw_sha256']})
     except Exception as e: aF.append({'index':i,'error':str(e)})
  def match(arr):
   if len(arr)!=7 or any('error' in x for x in arr): return False
   exp=[(10**18,10**18,0)]+EVENTS
   return all(tuple(x['values'])==tuple(y) for x,y in zip(arr,exp))
  tx,txr=rpc('Arbitrum','eth_getTransactionByHash',[UPGRADE],'RPC_Arbitrum_upgrade_tx')
  receipt,rr=rpc('Arbitrum','eth_getTransactionReceipt',[UPGRADE],'RPC_Arbitrum_upgrade_receipt')
  txok=False; decoded=None; txblock=None
  try:
   txblock=int(tx['blockNumber'],16); new,entries=decode_upgrade(tx['input'])
   receipt_ok=receipt['status']=='0x1' and int(receipt['blockNumber'],16)==txblock
   upgraded=any(str(x.get('address','')).lower()==PROXY and len(x.get('topics',[]))>1 and str(x['topics'][0]).lower()==UPGRADED_TOPIC and str(x['topics'][1]).lower().endswith(new[2:]) for x in receipt.get('logs',[]))
   calldata_ok=len(entries)==6 and entries==EVENTS
   txok=txblock==UPGRADE_BLOCK and tx.get('to','').lower()==PROXY and new==IMPL['Arbitrum'] and receipt_ok and upgraded and calldata_ok
   decoded={'new_implementation':new,'entry_count':len(entries),'entries':entries,'initialize_v4_selector':INIT_V4}
  except Exception as e: decoded={'error':str(e)}
  hist={'status':'PASS' if match(a1) and match(aF) and txok else 'PARTIAL','length_latest':n1,'length_parent_F':nF,'entries_latest':a1,'entries_parent_F':aF,'array_latest_parity_pass':match(a1),'array_parent_F_parity_pass':match(aF),'upgrade_tx_block':txblock,'upgrade_tx_pass':txok,'upgrade_tx_decode':decoded}
 else: hist={'status':'NOT_RUN_ARBITRUM_IMPLEMENTATION_PIN_FAILED'}
 status='PASS' if eth['status']=='PASS' and arb['status']=='PASS' and hist['status']=='PASS' else 'PARTIAL'
 report={'id':'TQQQ_STEP01A_G_REPAIR01_EXECUTION_REPORT_R01','created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z'),'parent':{'G_checkpoint_sha256':G_CKPT,'G_package_sha256':G_ZIP,'F_checkpoint_sha256':F_CKPT,'F_package_sha256':F_ZIP,'F_run_id':48915992371,'F_commit':F_COMMIT},'source_pin':{'parent_F_commit_is_ancestor':ancestry,'runner_head_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'parent_F_helper_sha256':sha(F.read_bytes())},'proxy':PROXY,'eip1967_slot':SLOT,'ethereum_implementation_pin':eth,'arbitrum_implementation_pin':arb,'arbitrum_v4_historical_proof':hist,'historical_event_proof':'PASS_ARBITRUM_V4_ARRAY_AND_INITIALIZE_V4_MIGRATION' if hist['status']=='PASS' else 'PARTIAL_NOT_PROVEN','provider_freshness_sla':'UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA','solana_historical_proof':'NOT_RUN_PRIMARY_ARBITRUM_V4_PATH','rpc_evidence':evidence,'receipt_count':len(h.ledger),'read_only_boundary':{'methods':['eth_chainId','eth_blockNumber','eth_getStorageAt','eth_getCode','eth_call','eth_getTransactionByHash','eth_getTransactionReceipt'],'transactions_sent':False,'wallets_used':False,'signatures_created':False,'orders_sent':False,'price_data_called':False,'provider_api_called':False,'canonical_MI_write':False,'Radar_write':False},'immutable_locks':LOCKS,'production_eligibility':'BLOCKED','paper_only':True,'live_off':True,'milestone_status':status}
 OUT.mkdir(exist_ok=True); write(OUT/'G_REPAIR01_EXECUTION_REPORT.json',report); write(OUT/'G_REPAIR01_RECEIPT_LEDGER.json',{'entries':h.ledger})
 print(json.dumps({'milestone_status':status,'Ethereum_pin':eth['status'],'Arbitrum_pin':arb['status'],'Arbitrum_history':hist['status'],'raw_receipts':len(h.ledger)}))
def validate():
 r=json.loads((OUT/'G_REPAIR01_EXECUTION_REPORT.json').read_text()); l=json.loads((OUT/'G_REPAIR01_RECEIPT_LEDGER.json').read_text()); checks=[]
 def ck(k,v,d=''): checks.append({'id':k,'status':'PASS' if v else 'FAIL','detail':d})
 bad=[]; n=0
 for x in l['entries']:
  if not x.get('raw_file'): continue
  p=OUT/x['raw_file']; ok=p.exists() and p.stat().st_size==x.get('raw_bytes') and sha(p.read_bytes())==x.get('raw_sha256'); n+=int(ok)
  if not ok: bad.append(x.get('raw_file'))
 ck('RAW_SHA256',not bad,'verified='+str(n)+'; failed='+str(bad))
 ck('F_SOURCE_PIN',r['source_pin']['parent_F_commit_is_ancestor'] and bool(r['source_pin']['parent_F_helper_sha256']))
 for c in ['ethereum','arbitrum']:
  x=r[c+'_implementation_pin']; ck(c+'_LATEST_PIN',x.get('latest_pin_pass') is True); ck(c+'_PARENT_F_PIN',x.get('parent_F_pin_pass') is True)
 h=r['arbitrum_v4_historical_proof']; ck('ARBITRUM_ARRAY_LATEST',h.get('array_latest_parity_pass') is True); ck('ARBITRUM_ARRAY_PARENT_F',h.get('array_parent_F_parity_pass') is True); ck('UPGRADE_INITIALIZE_V4',h.get('upgrade_tx_pass') is True)
 ck('FRESHNESS_NOT_INVENTED',r['provider_freshness_sla']=='UNKNOWN_NO_PROVIDER_SPECIFIC_PRODUCTION_SLA')
 ck('LOCKS',r['immutable_locks']['LAB17']=='READ_ONLY' and r['immutable_locks']['LAB22']=='HOLD' and r['immutable_locks']['live_off'] is True and r['immutable_locks']['canonical_MI_write'] is False and r['immutable_locks']['Radar_write'] is False)
 ck('READ_ONLY',r['read_only_boundary']['transactions_sent'] is False and r['read_only_boundary']['wallets_used'] is False and r['read_only_boundary']['orders_sent'] is False)
 passed=sum(x['status']=='PASS' for x in checks); result={'id':'G_REPAIR01_PYTHON_VALIDATION_R01','status':'PASS' if passed==len(checks) else 'PARTIAL','passed':passed,'total':len(checks),'checks':checks,'raw_receipts_verified':n,'raw_receipt_failures':bad}
 write(OUT/'G_REPAIR01_PYTHON_VALIDATION.json',result); print(json.dumps(result))
def finalize():
 r=json.loads((OUT/'G_REPAIR01_EXECUTION_REPORT.json').read_text()); py=json.loads((OUT/'G_REPAIR01_PYTHON_VALIDATION.json').read_text()); nd=json.loads((OUT/'G_REPAIR01_NODE_VALIDATION.json').read_text())
 status='PASS' if r['milestone_status']=='PASS' and py['status']=='PASS' and nd['status']=='PASS' else 'PARTIAL'
 r['milestone_status']=status; r['validation']={'python':py['status'],'node':nd['status']}; r['overall_G_status']='PARTIAL_PROVIDER_FRESHNESS_UNKNOWN' if status=='PASS' else 'PARTIAL'; write(OUT/'G_REPAIR01_EXECUTION_REPORT.json',r)
 nxt='G_REPAIR02_PROVIDER_FRESHNESS_AND_ISSUER_EVENT_METADATA_REVIEW' if status=='PASS' else 'G_REPAIR01_ALTERNATE_LOG_AND_SOLANA_HISTORICAL_RECOVERY'
 ck={'id':'TQQQ_STEP01A_G_REPAIR01_CHECKPOINT_LATEST_R01','milestone':'G_REPAIR01_DEPLOYED_IMPLEMENTATION_PIN_AND_HISTORICAL_MULTIPLIER_EVENT_PROOF','created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat().replace('+00:00','Z'),'parent':r['parent'],'status':status,'evidence':{'Ethereum_pin':r['ethereum_implementation_pin']['status'],'Arbitrum_pin':r['arbitrum_implementation_pin']['status'],'Arbitrum_array':r['arbitrum_v4_historical_proof']['status'],'historical_event_proof':r['historical_event_proof'],'Python':py['status'],'Node':nd['status']},'provider_freshness_sla':r['provider_freshness_sla'],'immutable_locks':LOCKS,'production_eligibility':'BLOCKED','paper_only':True,'live_off':True,'next_pointer':nxt,'stop':'STOP_AFTER_G_REPAIR01_DO_NOT_RUN_H'}
 write(OUT/'G_REPAIR01_CHECKPOINT_LATEST.json',ck); write(OUT/'G_REPAIR01_PREVIOUS_POINTER.json',{'parent_G_checkpoint_sha256':G_CKPT,'parent_G_package_sha256':G_ZIP,'parent_F_checkpoint_sha256':F_CKPT,'parent_F_package_sha256':F_ZIP,'parent_F_commit':F_COMMIT})
 (OUT/'G_REPAIR01_FAILURE_MEMORY_DELTA.md').write_text('G R02 historical proof gap is addressed only if the Arbitrum v4 array and upgradeToAndCall calldata match all six issuer history entries. If not, keep PARTIAL and continue through an independent logs/Solana route. Provider D26 freshness remains UNKNOWN; do not invent TTL. All canonical MI/Radar, trading, wallet and live actions remain locked.\n')
 (OUT/'G_REPAIR01_NEXT_PROMPT.md').write_text('Next: '+nxt+'. Preserve all evidence and immutable locks. Do not run H.\n')
 src=OUT/'source'; src.mkdir(exist_ok=True)
 for p in [pathlib.Path('STEP01A_G_REPAIR01/scripts/g_repair01.py'),pathlib.Path('STEP01A_G_REPAIR01/tests/verify.mjs'),pathlib.Path('.github/workflows/tqqq-step01a-g-repair01.yml'),F]:
  if p.exists():
   dest=src/p; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
 files={}
 for p in sorted(OUT.rglob('*')):
  if p.is_file() and p.name not in ('G_REPAIR01_SHA256SUMS.json','TQQQ-STEP01A-G-REPAIR01-R01.zip','G_REPAIR01_PACKAGE_RECEIPT.json','G_REPAIR01_FINAL_READBACK_VALIDATION.json'):
   b=p.read_bytes(); files[p.relative_to(OUT).as_posix()]={'bytes':len(b),'sha256':sha(b)}
 write(OUT/'G_REPAIR01_SHA256SUMS.json',{'algorithm':'SHA256','files':files})
 z=OUT/'TQQQ-STEP01A-G-REPAIR01-R01.zip'
 with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as a:
  for p in sorted(OUT.rglob('*')):
   if p.is_file() and p!=z: a.write(p,p.relative_to(OUT).as_posix())
 write(OUT/'G_REPAIR01_PACKAGE_RECEIPT.json',{'package':z.name,'bytes':z.stat().st_size,'sha256':sha(z.read_bytes()),'manifest_files':len(files),'status':status})
 print(json.dumps({'status':status,'package_sha256':sha(z.read_bytes()),'next_pointer':nxt}))
def selftest():
 assert words('0x'+format(10**18,'064x')+format(2005746722379927200,'064x')+format(1774437600,'064x'))==[10**18,2005746722379927200,1774437600]
 inner=bytes.fromhex(INIT_V4[2:])+(32).to_bytes(32,'big')+(1).to_bytes(32,'big')+(10**18).to_bytes(32,'big')+(2005746722379927200).to_bytes(32,'big')+(1774437600).to_bytes(32,'big')
 addr=bytes.fromhex('00'*12+IMPL['Arbitrum'][2:]); args=addr+(64).to_bytes(32,'big')+len(inner).to_bytes(32,'big')+inner+bytes((32-len(inner)%32)%32)
 new,entries=decode_upgrade(UPGRADE_SELECTOR+args.hex()); assert new==IMPL['Arbitrum'] and entries==[(10**18,2005746722379927200,1774437600)]
 print(json.dumps({'id':'G_REPAIR01_SELF_TEST','status':'PASS','passed':2,'total':2,'synthetic':True}))
if __name__=='__main__':
 if '--self-test' in sys.argv: selftest()
 elif '--probe' in sys.argv: probe()
 elif '--validate' in sys.argv: validate()
 elif '--finalize' in sys.argv: finalize()
 else: raise SystemExit('Use --self-test, --probe, --validate or --finalize')
