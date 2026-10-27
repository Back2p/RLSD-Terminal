"""Run via SSH stdin only. stdlib, read-only, exact historical TRAIN roots.
No model/environment imports, no verifier execution, no hidden task inputs.
Output only allowlisted metadata; never raw assistant/command/observation text.
"""
from pathlib import Path
import collections,hashlib,json,re
R=Path('/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates')
S=Path('/mnt/data/ywj/task86_sft_grpo_20261018/manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json')
ledger=[];total=0

def read(p,cap=2000000):
 global total
 size=p.stat().st_size
 if size>cap: raise ValueError('size cap exceeded: '+str(p))
 b=p.read_bytes();total+=len(b);ledger.append(dict(path=str(p),bytes=len(b),sha256=hashlib.sha256(b).hexdigest()));return b
schedule=json.loads(read(S))
entries=[{k:e[k] for k in ('update','row_index','task_id','rollouts','sif_path','sif_sha256','task_input_sha256') if k in e} for e in schedule['entries'] if int(e['update'])<=4]
config=json.loads(read(R/'artifacts/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json'))
manifest=json.loads(read(R/'artifacts/TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json'))
meta={'schedule':entries,'schedule_rule':schedule['schedule_rule'],'reward_independent_selection':schedule['reward_independent_selection'],'reward_values_read_for_selection':schedule['reward_values_read_for_selection'],'sampling_params':config['generator']['sampling_params'],'env_id':config['task86']['environment_id'],'execution_commit':config['task86']['execution_commit'],'model_identity':config['task86']['model_identity'],'source_file_sha256':manifest['source_file_sha256']}
rows=[]
for e in entries:
 task=e['task_id'];u=int(e['update']);base=R/'run/runtime'/f'update_{u:02}'/task
 for n in range(1,5):
  sample=base/f'sample_{n:02}';epdir=sample/'episodes';eps=sorted(epdir.iterdir()) if epdir.exists() else []
  row=dict(update=u,task_id=task,sample=n,runtime_path=str(sample),episode_count=len(eps),episodes=[],journal_present=False,journal_rows=[])
  for ep in eps:
   reward=ep/'logs/verifier/reward.txt';er={'episode_id':ep.name,'reward_file_present':reward.exists()}
   if reward.exists():
    er['reward_file']=str(reward);er['reward']=float(read(reward,128).decode().strip());er['reward_sha256']=ledger[-1]['sha256']
   er['log_directory_inventory']=[]
   # filenames only, bounded exactly this historical episode log; do not open verifier assertions.
   logs=ep/'logs'
   if logs.exists():
    for d in sorted(logs.iterdir()):
     er['log_directory_inventory'].append({'name':d.name,'directory':d.is_dir(),'files':[x.name for x in d.iterdir()] if d.is_dir() else []})
   row['episodes'].append(er)
  j=sample/'terminal_env_journal.jsonl'
  if j.exists():
   ds=[json.loads(l) for l in read(j,200000).decode().splitlines()];row['journal_present']=True;row['journal_source_sha256']=ledger[-1]['sha256'];row['journal_key_union']=sorted(set().union(*(set(d) for d in ds)))
   for ln,d in enumerate(ds,1):
    safe={k:d[k] for k in ('task_id','episode_id','effective_seed','rollout_slot','screen_rank','timestamp','turn_index','action_type','tests_exposed_to_student') if k in d}
    # Only shape/repetition fingerprints, no content or target task text.
    cmd=str(d.get('command',''));raw=str(d.get('raw_assistant_text',''))
    safe.update(line=ln,command_sha256=hashlib.sha256(cmd.encode()).hexdigest(),command_characters=len(cmd),raw_characters=len(raw),raw_sha256=hashlib.sha256(raw.encode()).hexdigest())
    row['journal_rows'].append(safe)
  rows.append(row)
logpath=R/'run/runtime/TASK117_V12_TRAINING.log';b=read(logpath);lines=b.decode().split('\n')
patterns=['avg_raw_rewards','reward/avg_pass_at_4','Number of sequences','no nonzero GRPO','sync_weights_to_inference_engines','Saving model to','Saving optim to','Successfully saved checkpoint','Finished: \'generate\'','Started: \'generate\'','Finished: \'policy_train\'','policy update','INTENDED_SYSTEM_EXIT','does not support per-request generators','CUDA out of memory','EngineCore encountered','Error cancelling worker task','kl_loss','policy_entropy']
excerpts=[]
for i,l in enumerate(lines,1):
 if any(p in l for p in patterns):
  clean=re.sub(r'\x1b\[[0-9;]*m','',l)
  if len(clean)<1800:excerpts.append(dict(line=i,text=clean))
# Copy only short actual-production wrapper sources, never verifier/solution.
sources={}
paths={k:config['task86']['source_file_sha256'][k]['path'] for k in ('task86_n20_adapter','skyrl:skyrl_train/utils/ppo_utils.py','skyrl:skyrl_train/trainer.py')}
paths['env_wrapper']=str(R/'code_bfd3740/src/terminal_rlsd/termigen_skyrl_env.py')
paths['train_runner']=str(R/'code_bfd3740/scripts/turn_credit_pilot_train.py')
for key,p in paths.items():
 sources[key]=dict(path=p,text=read(Path(p),300000).decode(),sha256=ledger[-1]['sha256'])
print(json.dumps(dict(schema='task43_readonly_allowlisted_metadata_v1',metadata=meta,runtime_rows=rows,log_excerpts=excerpts,source_text=sources,source_ledger=ledger,total_bytes_read=total),ensure_ascii=False,indent=2))
