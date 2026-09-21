# Formal v2.2 Endless Boundary A Freeze

Date: 2026-09-21
Status: `BOUNDARY_A_FROZEN_AWAITING_SUPERVISOR`

This report records the model-free finalization of the Formal v2.2 Endless
fresh-task asset. It does not authorize the 768-rollout Qwen screening.

## Frozen source and ordering

- Upstream Endless repository commit: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- Dataset: `obiwan96/endless-terminals`
- Dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Ordering salt: `formal-v22-endless-credit-v1`
- Ordered-universe SHA256:
  `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc`
- Source inventory: 2,492 tasks; 97 frozen exclusions; 2,395 remaining ordered
  candidates.
- Boundary processed: ordered indices 1–128 only.

The model-free source exclusion and complete ordered-universe snapshots are
committed beside this report. No task was reordered or replaced after the
runtime target was reached.

## Runtime qualification and attrition

The canonical runtime ledger contains 128 ordered rows:

| Outcome | Count |
|---|---:|
| `RUNTIME_QUALIFIED` | 120 |
| `RUNTIME_QUALIFICATION_FAILED` | 6 |
| `TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE` | 2 |
| Total | 128 |

The 120 qualified identities are frozen in qualified-rank order in
`endless_v22_runtime_qualified_120.json`. Their SIF hashes agree with the
runtime evidence. Build evidence covers 115 qualified tasks through the
merged scale build ledger; the first five pre-scale tasks are covered by
direct server build-log SHA256 evidence and their canonical runtime SIF
records. No build identity is inferred without a SIF or log/hash record.

Non-qualified ordered entries:

- indices 27, 47, 87, 123: task-specific reference-solution failures;
- indices 66, 94: final verifier was runnable but remained reward 0 after the
  reference path, so they were not qualified;
- indices 54, 118: pristine verifier returned reward 1 before reference replay,
  classified as task-specific verifier-contract failures.

External verifier transport recoveries were bounded and successful at indices
59, 61, and 62. Each used the frozen task/source/SIF/verifier identity and one
final-verifier-only recovery; no model output or reward screening was involved.

## Leakage gate

The leakage gate is recorded in
`endless_v22_boundary_a_leakage_check.json` and passed with zero overlap.
The 120 qualified identities were checked against:

- the 97-identity frozen source-exclusion manifest;
- the Task 15 exclusion/smoke manifest (25 identities including the two
  engineering-smoke identities);
- the 12 Stage 0A DEV identities;
- the 10-task fresh materialization audit;
- DEV/canary/readiness identities;
- prior model-screening/formal-evaluation identities identified by exclusion
  provenance;
- explicit `task_000000_0363c096` exclusion.

All overlap lists are empty. Blind identities were not difficulty-screened.

## Formal split

The split is assigned only by qualified rank:

- ranks 1–16: `blind_primary` (16);
- ranks 17–24: `blind_alternate` (8);
- ranks 25–120: `training_screen` (96).

All 24 blind identities are marked `target_model_screening_allowed=false`,
`training_allowed=false`, `critic_allowed=false`,
`teacher_allowed=false`, and `formal_evaluation_status=FROZEN_UNSEEN`.

## Frozen 768-key screening manifest

`endless_v22_difficulty_execution_manifest.json` contains exactly 768 unique
canonical keys: 96 training-screen tasks × 8 slots. It freezes:

- Qwen3-8B, native Thinking ON;
- generation budget 4096;
- context limit 40960 and `max_input_length=36608`;
- horizon 4;
- stops `</command>` and `</action>`;
- temperature 0.7, top-p 0.95, min-p 0, top-k -1;
- seed `42000 + (screen_rank - 1) * 8 + (slot - 1)`;
- no early stopping and no reward-conditioned resampling;
- server SIF/source identity, tokenizer/chat-template hashes, runner hash, and
  runtime/recovery contract.

The screening runner SHA256 is:

`7ea0d6cf325d5ae3e3c1d74bca6770481022efb29226cdc70b4f58c966426b68`

The model-free runner/integrity checks passed. The final server-venv test run
reported `24 passed`; it did not import a model engine or make an inference
request.

## Resource and safety preflight

- Server: `lh4090-node031`
- Resolved YWJ root: `/mnt/data/ywj`
- `/mnt/data` total: 3,927,413,760,000 bytes
- `/mnt/data` used: 3,248,367,611,904 bytes
- `/mnt/data` free: 479,467,954,176 bytes
- GPU topology: 8 × NVIDIA GeForce RTX 4090
- Intended later screening topology: 2 inference engines × TP=4
- Boundary A GPU model memory use: 0; no vLLM/Ray screening engine started
- Qualified SIF total: 10,121,871,360 bytes
- Planning envelope for future screening evidence: 53,687,091,200 bytes
- Emergency free-space floor: 64,424,509,440 bytes; current gate passes.

Mutable paths remain under `/mnt/data/ywj`, including the server repository,
model path, SIF root, runtime/evidence paths, and the planned future screening
output root. No sudo, system configuration change, global cleanup, or other
user file/process modification occurred. The only processes stopped during
this finalization were two of this audit's own timed-out recursive read-only
inventory wrappers; no experiment, vLLM, Ray, Apptainer runner, or other-user
process was stopped.

## Scientific counters

All remain zero:

```yaml
target_model_screening_rollouts: 0
qwen_screening_requests: 0
optimizer_updates: 0
rl_training_trajectories: 0
critic_calls: 0
teacher_forwards: 0
privileged_guideline_uses: 0
blind_model_calls: 0
formal_evaluation_trajectories: 0
```

## Mandatory stop

Boundary A is frozen and awaits Supervisor review. Do not start the 768 Qwen
difficulty-screening rollouts until a new authorization commit is issued.
