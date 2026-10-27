"""Bounded READ-ONLY metadata snapshot; no model/SIF/task-content access."""
from pathlib import Path
import os,json,subprocess,datetime,hashlib
R=Path('/mnt/data/ywj/task39_rebuilt_environment_20261026')
out={'observed_at':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),'host':os.uname().nodename,'scope':'process/resource/claim/state/exit metadata only; no task/SIF/model/log content','claims':[],'arms':{}}
def cmd(args):
 try:
  p=subprocess.run(args,capture_output=True,text=True,timeout=8);return {'rc':p.returncode,'stdout':p.stdout.strip()}
 except Exception as e:return {'error_type':type(e).__name__}
def small_json(p):
 if p.stat().st_size>100000:raise ValueError('state size cap')
 b=p.read_bytes();return json.loads(b),hashlib.sha256(b).hexdigest()
for p in sorted((R/'claims').glob('*.json')):
 d,h=small_json(p);allow=('status','run_id','claim_id','arm','created_at','consumed_at','retry_allowed','resume_allowed')
 out['claims'].append({'path':str(p),'sha256':h,'metadata':{k:d[k] for k in allow if k in d}})
for arm,method in [('A','grpo'),('C','hindsight-rlsd')]:
 run=R/'runs'/f'task39-{arm.lower()}-{method}-seed17-three-updates'/'run';v={}
 p=run/'task39_run_state.json'
 if p.exists():
  d,h=small_json(p);v['state']={k:d[k] for k in ('status','run_id','claim_id','returncode','model_loaded') if k in d};v['state_sha256']=h
 p=run/'trainer.exit_code';v['exit_code']=p.read_text().strip() if p.exists() and p.stat().st_size<64 else None
 v['rank0_gate_files']=len(list((run/'metrics/terminal_rlsd_evidence/optimizer_step_events').glob('rank_00_update_*_gate.json')))
 out['arms'][arm]=v
v=os.statvfs(R);out['disk_available_bytes']=v.f_bavail*v.f_frsize
out['memory_kib']={l.split(':')[0]:int(l.split()[1]) for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith(('MemTotal:','MemAvailable:'))}
out['gpu']=cmd(['nvidia-smi','--query-gpu=uuid,memory.used,utilization.gpu','--format=csv,noheader'])
out['compute_apps']=cmd(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,process_name,used_memory','--format=csv,noheader'])
out['task39_user_processes']=[]
for p in Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=os.getuid():continue
  raw=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
  if any(s in raw for s in ('task39','t39-')):
   out['task39_user_processes'].append({'pid':int(p.name),'comm':(p/'comm').read_text().strip(),'classification':'task39_reference_in_cmdline','command_not_exported':True})
 except (OSError,ProcessLookupError):pass
x=cmd(['tmux','list-sessions','-F','#{session_name}']);out['task39_tmux_sessions']=[l for l in x.get('stdout','').splitlines() if 't39' in l or 'task39' in l]
p=R/'replacement_eval_20261027_v2/primary_sif_replacement_pool_20261027_v2';out['replacement_sif_file_count']=len(list(p.glob('*.sif'))) if p.exists() else None
out['no_mutations_performed']=True;out['mentor_container']='NOT_ACCESSED_OR_MODIFIED';print(json.dumps(out,ensure_ascii=False,indent=2))
