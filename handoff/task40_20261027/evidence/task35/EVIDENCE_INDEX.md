# Task35 Evidence Index

所有 `evidence/raw/` 文件是只读快照；统计程序不覆写它们。Source paths in server records are preserved as recorded and are not proof that those assets remain mounted today.

## 原始证据快照

| Snapshot | Bytes | SHA256 | 原始来源/用途 |
|---|---:|---|---|
| `evidence/raw/TASK117_MERGE_RECEIPT.json` | 5,676 | `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9` | Task117 CPU merge receipt；M0/adapter/历史 merge 输出 lineage |
| `evidence/raw/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json` | 26,756 | `06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b` | v12 frozen config；actual run/model/data/optimizer/method fields |
| `evidence/raw/TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json` | 4,027 | `cc7dc45f1d4dc6577f4e5c958766fd05d9d549ec2534023f97ccf2bd42824d10` | source file hashes and resolved-config binding |
| `evidence/raw/TASK117_V12_GPU_TRAINING_CLAIM.json` | 683 | `60e05dd91523f7fc73a58fc194164847358563e27037a6473fa7647c425b1adb` | v12 one-shot identity/status; not altered |
| `evidence/raw/v12_critic_events.jsonl` | 18,047 | `25c4b019be412db1b861c5780892e07843cf8c46ab00a965c884842c63122ae5` | 22 Critic request batches, each start/completion event |
| `evidence/raw/v12_critic_response_diagnostics.jsonl` | 87,232 | `dc9081a1fbc9c0c78baf5cd7b032cc766f6b2eb9dda068cb34f2d85ec727912c` | 64 raw JSON responses, per-rollout scores, parser/stop state and response hashes |
| `evidence/raw/v12_provenance.jsonl` | 463,903 | `077662140d525af8c2f8cdd59278168875e983a247d0ac02af0f4ef880a0d5c0` | 3 committed update outcomes; action token hashes/counts and Episode rewards |
| `evidence/raw/v12_turn_credit_diagnostics.jsonl` | 144,549 | `f48b753e01260509335e984f01289fc77f02d9663dafa3f285a64a9a6a71957a` | U1–U4 Critic score, z, A_episode/A_turn, Action token counts and quality-gate status |

## Trainer log (not copied in full)

- Server/log snapshot path recorded by extraction: `/tmp/task35-evidence.2GfQPu/TASK117_V12_TRAINING.log`
- SHA256: `311d387faa2e571d16011a6d457b88f8d29264e38a3696f43d3339399311e29e`
- LF physical line numbering, 1-based.
- Lines 845–872: vLLM worker loading `/dev/shm/rlsd_task117_rebuild`.
- Line 1: recorded context budget (`student_prompt_plus_action=40,704`, `teacher_prompt_plus_sampled_action=40,704`, model context 40,960; Critic prompt plus max JSON output 37,632).
- Lines 916 / 1752 / 2660: policy update summaries for U1/U2/U3; parsed metric blocks at 978 / 1844 / 2783.
- Lines 2708–2715: global_step_3 policy/optimizer/trainer checkpoint saved.
- Lines 3501 / 3636: 4th batch `avg_raw_rewards: 0.0`, 16 sequences.
- Lines 3540–3541 and 3673–3677: `Task159-P2 rollout group has no nonzero GRPO advantage signal`; no fourth optimizer update.
- Full log is not committed; the selected metrics and relevant line references are preserved in `derived/trainer_metrics_extract.json`.

## Actual production implementation references

Checked-out base commit: `f694c604f30d70866f85400df57b33d5e3a2528e`. The relevant v12 files have exact SHA matches to the v12 config manifest:

| File | SHA256 | Relevant code locations |
|---|---|---|
| `scripts/turn_credit_pilot_train.py` | `e99c7998669a728fcc1e548da5256e75f8435df536cc2a8d097a1cefb9157d01` | Critic prompt builder 1317–1348; Hindsight group z/A formula 2114–2163; turn/action token metrics 2164–2174; Student chunk loss/action masks 943–1065, RLSD metric aggregation 1149–1170; actual worker call/status 3150–3258. |
| `src/terminal_rlsd/advantages.py` | `f2d209dfa2b90522215d738871aa81a4e36dfb213d82dd290b9efed6bbf6d3ca` | RLSD delta, sign, exp, clip, interpolation, action mask, metrics 55–98. |
| `src/terminal_rlsd/task86_turnwise.py` | `9a138de43ea91ba9fbdcc43c875f792fc121648f67b88060de67d2bf67f9abb4` | Turn packing, Teacher target/action position binding; see specific implementation in this pinned file. |

Historical comparison sources: `docs/TASK158_TRAIN_GO_NO_GO.md` lines 19–31 documents Task115/117 post-hoc status and cross-initialization boundary; `docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md` lines 7, 22, 24–33 records Step3 R4 28/40, length/parser failures and `INIT_IDENTITY_UNPROVEN`.

## Derived outputs

After the final analysis run, the following generated output hashes are recorded here:

| Output | SHA256 |
|---|---|
| `derived/C3_ANALYSIS_SUMMARY.json` | `e4b774b5bcc2d6aa23294d191a0bb56e633a52c9b7218576e2419b1f38d66fdb` |
| `derived/C3_TOKEN_CREDIT_EVIDENCE.jsonl` | `a5246e3b2aad16309f93e2239a38f4063b25c5aa944cae9798b96374864237df` |
| `derived/C3_UPDATE_GROUP_METRICS.csv` | `980812e7b3ce8f9d7cd722c66475a0258c59071faa79c2b492aa6ead87db88e8` |
| `derived/trainer_metrics_extract.json` | `5ea03240dd2919c3290338144f862af5896c3d13887ea16ec0c123c6d1088c82` |

## Reproducibility code

| File | SHA256 | Purpose |
|---|---|---|
| `scripts/analyze_task35.py` | `fa4c2b0fa6a65aa9a9a5a0bea91251a91b3c6787c9ff1877bc08eb98778caf77` | Deterministic extraction and aggregation from the preserved raw snapshots. |
| `tests/test_analyze_task35.py` | `1599cb399669657057dc26692cf628c491a0ef862acce124415ac5b6bf420a54` | Positive aggregation and negative controls for action hash, raw Critic hash, and Turn formula mismatch. |
