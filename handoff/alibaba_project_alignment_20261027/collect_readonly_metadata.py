"""Collect named training/build receipts and live resources, without asset execution.

Does not read model/SIF bytes, staged task files, solutions, tests or quarantined
directories. Writes only local documentation evidence. No import of project
runtime, CUDA, Ray, builders or models.
"""
import json
import subprocess
from pathlib import Path

REMOTE = r'''
from pathlib import Path
import ast,datetime,hashlib,json,re,shutil,socket,subprocess
root=Path('/mnt/data/ywj/task39_rebuilt_environment_20261026')
out={'observed_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'host':socket.gethostname(),'scope':'named metadata only; no weight/SIF/task-content reads',
 'evidence_class':'LIVE_READ_ONLY_METADATA','actions_launched':[]}
def small_json(p):
 if not p.is_file():return None
 if p.stat().st_size>8*1024*1024:raise RuntimeError('metadata size ceiling exceeded')
 return json.loads(p.read_text())
def identity(p):
 if not p.is_file():return {'path':str(p),'exists':False}
 return {'path':str(p),'exists':True,'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
for loc in ['/mnt/data','/dev/shm']:
 s=shutil.disk_usage(loc);out[loc]={'total_bytes':s.total,'used_bytes':s.used,'free_bytes':s.free}
mem={l.split(':',1)[0]:l.split(':',1)[1].strip() for l in Path('/proc/meminfo').read_text().splitlines()}
out['MemAvailable']=mem.get('MemAvailable')
for name,args in [('gpu',['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits']),
 ('compute_apps',['nvidia-smi','--query-compute-apps=pid,gpu_uuid,used_memory','--format=csv,noheader,nounits']),
 ('tmux',['tmux','list-sessions','-F','#{session_name}']),
 ('mentor_listing',['docker','ps','--filter','id=c1635be4f670','--format','{{.ID}} {{.Names}} {{.Status}}'])]:
 try:
  p=subprocess.run(args,text=True,capture_output=True,timeout=6)
  out[name]={'exit':p.returncode,'stdout':p.stdout.strip(),'error':p.stderr.strip()[:160]}
 except Exception as e:out[name]={'unknown':type(e).__name__}
out['claim_namespace']={'path':str(root/'claims'),'filenames':sorted(p.name for p in (root/'claims').iterdir() if p.is_file()),'scope_limit':'not a whole-server search for unknown Claims'}
out['arms']={}
for arm in ['task39-a-grpo-seed17-three-updates','task39-c-hindsight-rlsd-seed17-three-updates']:
 p=root/'runs'/arm/'run';state=small_json(p/'task39_run_state.json')
 a={'run_root':str(p),'exit_code':(p/'trainer.exit_code').read_text().strip(),'state_status':state.get('status'),
 'claim_id':state.get('claim_id'),'claim_receipt':small_json(Path(state['claim_path'])),
 'startup_identity':state['preflight']['identity'],'state_file_identity':identity(p/'task39_run_state.json')}
 config=root/'training_protocol_locked_v2'/(arm+'_RESOLVED.json');a['config_identity']=identity(config)
 c=small_json(config);a['config_matches_startup_receipt']=a['config_identity']['sha256']==a['startup_identity']['config_sha256']
 a['rlsd_config']=c['trainer']['terminal_rlsd']
 prov=p/'metrics/provenance.jsonl';a['provenance_identity']=identity(prov)
 rows=[json.loads(l) for l in prov.read_text().splitlines() if l.strip()]
 a['updates']=[{'global_step':r['global_step'],'episodes':len(r['episodes']),
  'positive_rewards':sum(e['terminal_reward']>0 for e in r['episodes']),
  'diagnostics':r['diagnostics']} for r in rows]
 eroot=p/'metrics/terminal_rlsd_evidence'
 a['rank_summaries']={str(f.relative_to(p)):small_json(f) for f in eroot.rglob('*summary*.json')}
 log=p/'logs/trainer.log';a['trainer_log_identity']=identity(log)
 lines=log.read_text(errors='replace').split('\n');a['save_log_excerpts']=[];a['worker_update_metrics']=[]
 for i,l in enumerate(lines,1):
  clean=re.sub(r'\x1b\[[0-9;]*m','',l)
  if any(s in clean for s in ['Successfully saved checkpoint for global_step_3','Successfully saved checkpoint for global_step_4','Successfully saved model to','Removed old checkpoint:']):
   a['save_log_excerpts'].append({'lf_line':i,'text':clean[:850]})
  if ' - {' in clean and "'policy_loss':" in clean:
   try:
    d=ast.literal_eval(clean.split(' - ',1)[1]);a['worker_update_metrics'].append({k:v for k,v in d.items() if k in ['policy_loss','raw_grad_norm','policy_update_steps'] or k.startswith('terminal_rlsd/')})
   except (ValueError,SyntaxError):pass
 hf=p/'exports/global_step_4/policy';idx=hf/'model.safetensors.index.json';index=small_json(idx)
 a['hf_export']={'path':str(hf),'index_identity':identity(idx),'tensor_keys':len(index['weight_map']),
  'weight_shards':[{'name':n,'bytes':(hf/n).stat().st_size,'sha256_fresh':'NOT_READ'} for n in sorted(set(index['weight_map'].values()))],
  'small_files':[identity(f) for f in hf.iterdir() if f.is_file() and f.suffix in ['.json','.jinja','.txt'] and f.stat().st_size<16*1024*1024],
  'checkpoint_names':sorted(f.name for f in (p/'checkpoints').iterdir())}
 out['arms'][arm]=a
r=root/'replacement_eval_20261027_v2';lock=small_json(r/'replacement_environment_lock.json');manifest=small_json(r/'replacement_primary_manifest.json')
sif={'lock_identity':identity(r/'replacement_environment_lock.json'),'primary_manifest_identity':identity(r/'replacement_primary_manifest.json'),
 'declared_primary_manifest_sha256':lock['source_dataset'].get('primary_manifest_sha256'),
 'task_order':[{'task_id':x['task_id'],'source_tree_sha256':x['task_tree_sha256'],'ordered_index':x['ordered_index'],'rank':x.get('rank')} for x in manifest['records']],
 'attempt_id':lock['final_build_attempt_id'],'comparison_label':lock.get('comparison_label')}
ledger=r/'evidence/primary_sif_builds_replacement_pool_20261027_v2.jsonl';sif['build_ledger_identity']=identity(ledger)
allowed=['task_id','ordered_index','status','returncode','sif_path','sif_bytes','sif_sha256','source_tree_sha256','base_sif_sha256','started_at_unix','finished_at_unix','model_calls','rollouts','verifier_calls','test_sections_executed','log_path']
records=[json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
sif['build_records']=[{k:x[k] for k in allowed if k in x} for x in records]
for x in sif['build_records']:
 q=Path(x.get('sif_path','/nonexistent'));x['file_exists_at_observation']=q.is_file();x['current_bytes']=q.stat().st_size if q.is_file() else None;x['content_rehash']='NOT_PERFORMED'
cont=r/'continuation_replacement_pool_20261027_v2_cont11_20261027a';receipt=cont/'build_receipts.jsonl'
sif['continuation_receipt_identity']=identity(receipt)
if receipt.is_file():
 cr=[json.loads(l) for l in receipt.read_text().splitlines() if l.strip()]
 sif['continuation_records']=[{k:x[k] for k in allowed if k in x} for x in cr]
 for x in sif['continuation_records']:
  if 'log_path' in x:
   q=Path(x['log_path']);x['log_identity']=identity(q)
   text=q.read_text(errors='replace') if q.is_file() else ''
   x['http_502_count']=len(re.findall(r'\b502\b',text));x['http_503_count']=len(re.findall(r'\b503\b',text))
   x['snapshot_timestamp_present']='20261026T000000Z' in text
 sif['continuation_record_keys']=[list(x) for x in cr]
out['replacement16']=sif
trainer=Path('/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/trainer.py')
out['fixed_trainer_source']=identity(trainer)
tl=trainer.read_text().split('\n');out['end_of_training_source']=[{'lf_line':i+1,'text':l} for i,l in enumerate(tl) if 320<=i+1<=410]
print(json.dumps(out,ensure_ascii=False,indent=2))
'''

if __name__ == '__main__':
    target=Path(__file__).resolve().parent/'evidence'
    target.mkdir(exist_ok=True)
    command=['ssh','-o','BatchMode=yes','-o','ConnectTimeout=10','-o','ConnectionAttempts=1',
             '-p','56015','ywj@120.221.130.26','python3 -']
    result=subprocess.run(command,input=REMOTE,text=True,capture_output=True,timeout=60,check=True)
    data=json.loads(result.stdout)
    (target/'SERVER_READ_ONLY_METADATA.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'observed_at_utc':data['observed_at_utc'],'host':data['host'],
      'arms':{k:{'exit':v['exit_code'],'updates':len(v['updates'])} for k,v in data['arms'].items()},
      'sif_records':len(data['replacement16']['build_records']),
      'continuation_records':data['replacement16'].get('continuation_records')},ensure_ascii=False,indent=2))
