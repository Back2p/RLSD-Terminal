"""stdlib-only offline audit. No model/environment imports or remote access."""
import csv, hashlib, json, math
from collections import Counter, defaultdict
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def readcsv(p):
    with p.open(newline='') as f: return list(csv.DictReader(f))
def writecsv(p, rows):
    with p.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
def normalized(rewards, sample=True, eps=1e-6):
    if len(rewards)<2: raise ValueError('at least two outcomes required')
    m=sum(rewards)/len(rewards)
    sd=math.sqrt(sum((r-m)**2 for r in rewards)/(len(rewards)-int(sample)))
    return [(r-m)/(sd+eps) for r in rewards]
def turn(a,z): return a*(1+0.5*max(-1,min(1,z)))
def token(a,delta):
    signed=(1 if a>0 else -1 if a<0 else 0)*delta
    # clipping before exponentiation is algebraically equivalent for finite inputs
    return a*(0.5+0.5*math.exp(max(math.log(0.8),min(math.log(1.2),signed))))
def verify_sources(root=ROOT):
    ledger=json.loads((root/'evidence/SOURCE_LEDGER.json').read_text())
    for item in ledger:
        if hashlib.sha256((root/item['snapshot']).read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('source integrity mismatch: '+item['snapshot'])
    return len(ledger)
def validate_turn(t):
    if not math.isclose(turn(t['episode_advantage'],t['critic_z']),t['turn_advantage'],abs_tol=1e-8):
        raise ValueError('turn formula mismatch')
def main():
    source_count=verify_sources()
    source=readcsv(ROOT/'evidence/task35/C3_UPDATE_GROUP_METRICS.csv')
    prov=[json.loads(x) for x in (ROOT/'evidence/task35/v12_provenance.jsonl').read_text().splitlines()]
    diag=[json.loads(x) for x in (ROOT/'evidence/task35/v12_turn_credit_diagnostics.jsonl').read_text().splitlines()]
    rows=[]; checked=0; unique_tasks=set(); group_rows=0
    for u,(s,d) in enumerate(zip(source,diag),1):
        turns=[t for e in d['episodes'] for t in e['turns']]
        for t in turns: validate_turn(t)
        checked+=len(turns)
        assert len(turns)==int(s['turn_records'])
        assert sum(t['action_token_count'] for t in turns)==int(s['total_action_tokens'])
        assert sum(abs(t['turn_advantage'])>1e-8 for t in turns)==int(s['nonzero_turn_advantages'])
        assert sum(t['action_token_count'] for t in turns if abs(t['turn_advantage'])>1e-8)==int(s['nonzero_advantage_action_tokens'])
        rows.append(dict(scope='UPDATE',update=u,task_group='ALL',group_count=4,group_size=4,reward_pattern=s['group_reward_pattern'],reward_variance_population=s['reward_variance_population'],reward_variance_scope='batch',nonzero_episode_A=s['nonzero_episode_advantages'],episodes=16,nonzero_turn_A=s['nonzero_turn_advantages'],turns=len(turns),active_action_tokens=s['nonzero_advantage_action_tokens'],action_tokens=s['total_action_tokens'],optimizer=s['optimizer_update_committed'],evidence_level='VERIFIED_ROWS' if u<4 else 'PARTIAL_REWARD_AGGREGATE_VERIFIED_TURNS',citation=f'evidence/task35/C3_UPDATE_GROUP_METRICS.csv:record{u};v12_turn_credit_diagnostics.jsonl:line{u}'))
        if u==4: continue  # Never synthesize U4 episode rewards/task-group keys
        groups=defaultdict(list); dr={e['rollout_id']:e for e in d['episodes']}
        for e in prov[u-1]['episodes']: groups[e['group_id']].append(e)
        for key,es in groups.items():
            unique_tasks.add(key); group_rows+=1
            rs=[e['terminal_reward'] for e in es]; aa=normalized(rs)
            ts=[t for e in es for t in dr[e['rollout_id']]['turns']]
            for e,a in zip(es,aa):
                for t in dr[e['rollout_id']]['turns']:
                    assert math.isclose(a,t['episode_advantage'],abs_tol=1e-5)
            mean=sum(rs)/len(rs)
            rows.append(dict(scope='TASK_GROUP',update=u,task_group=key,group_count=1,group_size=len(es),reward_pattern=''.join(str(int(x)) for x in rs),reward_variance_population=sum((r-mean)**2 for r in rs)/len(rs),reward_variance_scope='within_task_group',nonzero_episode_A=sum(abs(a)>1e-8 for a in aa),episodes=len(es),nonzero_turn_A=sum(abs(t['turn_advantage'])>1e-8 for t in ts),turns=len(ts),active_action_tokens=sum(t['action_token_count'] for t in ts if abs(t['turn_advantage'])>1e-8),action_tokens=sum(t['action_token_count'] for t in ts),optimizer=True,evidence_level='VERIFIED_ROWS',citation=f'evidence/task35/v12_provenance.jsonl:line{u};group_id={key};v12_turn_credit_diagnostics.jsonl:line{u}'))
    writecsv(ROOT/'SIGNAL_COVERAGE.csv',rows)
    slots=readcsv(ROOT/'evidence/task102/TASK102_SLOT_MATRIX_40.csv')
    fails=readcsv(ROOT/'evidence/task102/TASK102_FAILURE_TAXONOMY_104.csv')
    def key(r):return (r['task_id'],r['eval_seed'],r['eval_slot'],r['model'])
    lookup={key(r):r for r in fails}; assert len(lookup)==104
    models=[c[:-7] for c in slots[0] if c.endswith('_reward')]
    cases=[]; totals=Counter(); pcount=Counter(); tasks=defaultdict(set)
    for n,r in enumerate(slots,1):
        for m in models:
            reward=int(r[m+'_reward']); k=(r['task_id'],r['eval_seed'],r['eval_slot'],m); f=lookup.get(k)
            assert (f is not None)==(reward==0)
            totals[m]+=reward
            event=f['observed_class'] if f else 'SUCCESS_EVENT_DETAILS_NOT_IN_FAILURE_TABLE'
            if f:
                pcount[event]+=1; tasks[event].add(r['task_id'])
            cases.append(dict(task_id_short=r['task_id'][-8:],model=m,eval_seed=r['eval_seed'],eval_slot=r['eval_slot'],final_reward=reward,observed_action_or_event=event,parser_events=f['parser_events'] if f else 'UNKNOWN',proposed_cause='UNKNOWN',alternative_explanation='knowledge;planning;environment;parser;terminal_contract;credit_unidentified',evidence_level='VERIFIED_OUTCOME_AND_RECORDED_EVENT' if f else 'VERIFIED_OUTCOME',causal_status='UNKNOWN',missing_evidence='stdout;stderr;model_visible_observation;terminal_state;verifier_receipt',whether_credit_algorithm_can_address='UNKNOWN',citation=f'evidence/task102/TASK102_SLOT_MATRIX_40.csv:record{n};trajectory_line={r[m+"_trajectory_line"]}'+(';' + f['trajectory_path']+';sha256='+f['trajectory_sha256'] if f else '')))
    writecsv(ROOT/'TASK_FAILURE_CASEBOOK.csv',cases)
    census=[dict(observed_class=c,confirmed_events_as_episodes=n,denominator_failed_model_slots=104,task_clusters=len(tasks[c]),causes_confirmed=0,causes_unknown=n) for c,n in sorted(pcount.items())]
    writecsv(ROOT/'FAILURE_CENSUS.csv',census)
    summary=dict(source_files_verified=source_count,turn_formula_checks=checked,committed_updates=sum(x["optimizer_update_committed"]=="True" for x in source),attempted_batches=4,known_train_tasks_U1_U3=len(unique_tasks),row_reconstructed_groups=group_rows,mixed_groups_all=sum(int(x["mixed_reward_groups"]) for x in source),uniform_groups_all=sum(int(x["uniform_reward_groups"]) for x in source),nonzero_episode_A_trained=[sum(int(x["nonzero_episode_advantages"]) for x in source[:3]),48],nonzero_episode_A_attempted=[sum(int(x["nonzero_episode_advantages"]) for x in source),64],nonzero_turn_A_trained=[sum(int(x["nonzero_turn_advantages"]) for x in source[:3]),sum(int(x["turn_records"]) for x in source[:3])],active_action_tokens_trained=[sum(int(x["nonzero_advantage_action_tokens"]) for x in source[:3]),sum(int(x["total_action_tokens"]) for x in source[:3])],active_action_tokens_attempted=[sum(int(x["nonzero_advantage_action_tokens"]) for x in source),sum(int(x["total_action_tokens"]) for x in source)],dev_tasks=len({r['task_id'] for r in slots}),dev_keys=len(slots),dev_model_slots=len(cases),dev_successes=dict(totals),dev_failures=len(fails),failure_classes=dict(pcount))
    (ROOT/'ANALYSIS_SUMMARY.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
