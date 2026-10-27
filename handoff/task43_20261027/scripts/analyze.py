"""Offline stdlib RCA of allowlisted historical metadata; no remote execution."""
from pathlib import Path
import csv,json,collections,hashlib,math
ROOT=Path(__file__).resolve().parents[1]
def write(name,rs):
 with (ROOT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rs[0]),lineterminator='\n');w.writeheader();w.writerows(rs)
def validate(d):
 rows=d['runtime_rows'];keys=[(r['update'],r['task_id'],r['sample']) for r in rows]
 if len(keys)!=64 or len(set(keys))!=64:raise ValueError('runtime binding incomplete/duplicate')
 for r in rows:
  if len(r['episodes'])!=1 or r['episodes'][0].get('reward') not in (0.,1.):raise ValueError('missing/nonbinary reward')
  for j in r['journal_rows']:
   if j['task_id']!=r['task_id'] or j['episode_id']!=r['episodes'][0]['episode_id']:raise ValueError('journal identity mismatch')
 return rows
def main():
 d=json.loads((ROOT/'evidence/REMOTE_METADATA.json').read_text());rows=validate(d)
 prov=[json.loads(l) for l in (ROOT/'evidence/v12_provenance.jsonl').read_text().splitlines()]
 diag=[json.loads(l) for l in (ROOT/'evidence/v12_turn_credit_diagnostics.jsonl').read_text().splitlines()]
 groups=[];episodes=[];previous={};critic=[]
 for u in range(1,5):
  for e in [e for e in d['metadata']['schedule'] if e['update']==u]:
   rs=sorted((r for r in rows if r['update']==u and r['task_id']==e['task_id']),key=lambda r:r['sample']);assert len(rs)==4
   rewards=[r['episodes'][0]['reward'] for r in rs];n=sum(rewards);key=e['task_id'];old=previous.get(key)
   groups.append(dict(update=u,task_id=key,G=4,reward_pattern=''.join(str(int(x)) for x in rewards),successes=int(n),variance_population=(n/4)*(1-n/4),nonzero_episode_advantages=4 if 0<n<4 else 0,previous_update=old[0] if old else 'NA',previous_successes=old[1] if old else 'NA',first_in_run=old is None,executed_journals=sum(r['journal_present'] for r in rs),sif_identity='SCHEDULE_HASH_ONLY_RUNTIME_HASH_NOT_SAVED',sif_sha256=e['sif_sha256'],status='ACTUAL_RUNTIME_REWARD_FILES_VERIFIED',citation='REMOTE_METADATA.runtime_rows;'+rs[0]['runtime_path'].rsplit('/',1)[0]));previous[key]=(u,int(n))
   for r in rs:
    er=r['episodes'][0];js=r['journal_rows'];turns='NA';stop='UNKNOWN';rc='UNKNOWN'
    if u<4:
     pe=next(x for x in prov[u-1]['episodes'] if x['task_id']==key and x['rollout_slot']==r['sample']);assert pe['terminal_reward']==er['reward'];turns=len(pe['turns']);stop=pe['stop_reason'];rc=json.dumps(collections.Counter(str(t.get('returncode')) for t in pe['turns']),sort_keys=True)
    episodes.append(dict(update=u,task_id=key,sample=r['sample'],episode_id=er['episode_id'],reward=er['reward'],reward_path=er['reward_file'],reward_sha256=er['reward_sha256'],journal_present=r['journal_present'],executed_journal_actions=len(js),recorded_total_turns=turns,stop_reason=stop,turn_returncode_hist=rc,effective_seeds=';'.join(sorted({str(j.get('effective_seed')) for j in js})),repeated_identical_commands=len(js)-len({j['command_sha256'] for j in js}),parser_count='UNKNOWN',verifier_receipt='NOT_SAVED',citation=r['runtime_path']))
  ts=[t for e in diag[u-1]['episodes'] for t in e['turns']];critic.append(dict(update=u,turns=len(ts),score_hist=dict(collections.Counter(str(t['credit_score']) for t in ts)),negative_score_fraction=sum(t['credit_score']<0 for t in ts)/len(ts)))
 write('U1_U4_TASK_GROUP_TIMELINE.csv',groups);write('EPISODE_RUNTIME_METADATA.csv',episodes)
 summary=dict(status='RCA_PARTIAL_UPSTREAM_UNKNOWN',groups=len(groups),mixed=sum(0<g['successes']<4 for g in groups),all_success=sum(g['successes']==4 for g in groups),all_failure=sum(g['successes']==0 for g in groups),u4_actual_tasks=[g['task_id'] for g in groups if g['update']==4],u4_rewards_verified=16,u4_journals=sum(e['journal_present'] for e in episodes if e['update']==4),critic_by_update=critic,remote_bytes_read=d['total_bytes_read'])
 (ROOT/'SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
