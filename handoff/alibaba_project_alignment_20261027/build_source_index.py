"""Resolve immutable, local Git evidence without executing project code."""
import hashlib
import json
import subprocess
from pathlib import Path

BASE='b01b1c59779def51948d83a40219770b9e96c768'
SOURCES=[
 ('S00',BASE,'handoff/alibaba_project_alignment_20261027/ALIBABA_PROJECT_SCOPE_AND_CODEX_ALIGNMENT.md'),
 ('S01',BASE,'docs/01_RLSD_TERMINAL_MIGRATION_V0.md'),
 ('S01',BASE,'docs/03_ENDLESS_SKYRL_CODE_AUDIT.md'),
 ('S01',BASE,'docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md'),
 ('S02',BASE,'docs/24_FORMAL_MULTI_SEED_POC_REPORT.md'),
 ('S02',BASE,'docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md'),
 ('S03',BASE,'docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md'),
 ('S03',BASE,'docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md'),
 ('S04',BASE,'docs/49_FORMAL_V2_DATA_GATE_CLOSURE.md'),
 ('S05',BASE,'docs/72_FORMAL_V21_TRAIN_POOL_DIAGNOSIS.md'),
 ('S06',BASE,'docs/78_FORMAL_V22_STAGE0A1_THINKING_ABLATION_RESULT.md'),
 ('S06',BASE,'docs/86_FORMAL_V22_ENDLESS_FRESH_POOL_RESULT.md'),
 ('S07',BASE,'docs/104_FORMAL_V23_FORWARD_ONLY_PHASE_A_RESULT.md'),
 ('S08','0491576','handoff/weekly_20261020/WEEKLY_EXPERIMENT_RESULTS_BRIEF.md'),
 ('S08','0491576','handoff/weekly_20261020/WEEKLY_EVIDENCE_INDEX.md'),
 ('S09','edf8d5f','handoff/task88/TASK88_B_V3_U20_TRAIN_CLOSEOUT.md'),
 ('S09','edf8d5f','handoff/task88/TASK88_B_V3_U20_TRAIN_CLOSEOUT_HASH_ERRATUM.md'),
 ('S09','edf8d5f','handoff/task88/TASK88_B_V3_DEV_COMPARE.md'),
 ('S10','cb5f222','handoff/task89/TASK89_FINAL_CLOSEOUT.md'),
 ('S11','6327421','handoff/task90/phase_b/TASK90_FIXED_DEV_COMPARE.md'),
 ('S12a','45df506','handoff/task92/TASK92_EVAL_FAILURE_CLOSEOUT.md'),
 ('S12b','fb589dc','handoff/task93/TASK93_EVAL_FAILURE_CLOSEOUT.md'),
 ('S12c','497bdfd','handoff/task94/TASK94_EVAL_FAILURE_CLOSEOUT.md'),
 ('S13','3ce5b71','handoff/task96/TASK96_H_FIXED40_DEV_CLOSEOUT.md'),
 ('S14','aa32b68','handoff/task97/TASK97_DATA_AND_RUNTIME_GATE.md'),
 ('S15','85203d7','handoff/task98prod/TASK98_PROD_FINAL_CLOSEOUT.md'),
 ('S16','28a1689','handoff/task35_20261026/R0_INITIALIZATION_PROVENANCE.md'),
 ('S16','28a1689','handoff/task35_20261026/C3_CREDIT_SIGNAL_AUDIT.md'),
 ('S16','28a1689','handoff/task35_20261026/evidence/raw/TASK117_MERGE_RECEIPT.json'),
 ('S16','28a1689','handoff/task35_20261026/evidence/raw/TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json'),
 ('S17','e2b62e0','handoff/task36_20261026/R0_LIVE_PRESERVATION_RESULT.md'),
 ('S17','e2b62e0','handoff/task36_20261026/R0_BYTE_IDENTITY_MANIFEST.json'),
 ('S18','ea3285d','handoff/task37_20261026/PAIRED_EVAL_REPORT.md'),
 ('S19','7d4e1ff','handoff/task38_20261026/TASK37_RESUME_DECISION.md'),
 ('S20','24e5edd','handoff/task41_20261026/PROOF_RECEIPTS_AND_SCIENTIFIC_LIMITS.md'),
 ('S20','24e5edd','handoff/task41_20261026/DELETION_LEDGER.jsonl'),
 ('S20','24e5edd','handoff/task41_20261026/PRESERVE_CORE_ASSETS.md'),
 ('S21','90dddff','handoff/task43_20261027/ROOT_CAUSE_VERDICT.md'),
 ('S21','90dddff','handoff/task43_20261027/U4_UPSTREAM_RCA.md'),
 ('S21','90dddff','handoff/task43_20261027/SAMPLING_AND_SIGNAL_MECHANISM.md'),
 ('S21','90dddff','handoff/task43_20261027/EVIDENCE_INDEX.md'),
 ('S21','90dddff','handoff/task43_20261027/EPISODE_RUNTIME_METADATA.csv'),
 ('S22','6941a1a','scripts/task39_ac_train_runner.py'),
 ('S23','6b82e69','handoff/task39_20261027/REPLACEMENT_POOL_PROGRESS.md'),
 ('S24','6b82e69','docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md'),
 ('S25','170ddd4','handoff/v12_step3_export/STEP3_EXPORT_ONLY_CPU_PLAN.md'),
 ('S26','9512794','handoff/task87/TASK87_VERIFIER_RCA.md'),
]
def git(*args):
 return subprocess.check_output(['git',*args])
if __name__=='__main__':
 root=Path(__file__).resolve().parent
 rows=[]
 for label,ref,path in SOURCES:
  commit=git('rev-parse',ref+'^{commit}').decode().strip()
  raw=git('show',commit+':'+path)
  rows.append({'id':label,'commit':commit,'path':path,'bytes':len(raw),
   'sha256':hashlib.sha256(raw).hexdigest(),'url':f'https://github.com/Back2p/RLSD-Terminal/blob/{commit}/{path}'})
 (root/'evidence/SOURCE_INDEX.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
 text='# 不可变来源索引\n\n引用 Sxx 时，以本表中的完整 commit/path 为准；它证明文件内容与来源，不自动认证报告内所有历史事实。服务器实时观测独立见 `evidence/SERVER_READ_ONLY_METADATA.json`。\n\n| ID | 来源文件 | commit | SHA256 |\n|---|---|---|---|\n'
 for r in rows:text+=f"| {r['id']} | [{r['path']}]({r['url']}) | `{r['commit']}` | `{r['sha256']}` |\n"
 (root/'SOURCE_INDEX.md').write_text(text)
 print(f'Validated {len(rows)} immutable source paths.')
