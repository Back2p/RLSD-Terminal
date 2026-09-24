# Formal v2.3 — Batch-1 Pre-Qwen Freeze Seal and H8 Screening

Date: 2026-09-24

## 0. Current state

Batch-0 is already sealed.

Batch-1 model-free qualification has completed under the corrected r2/staging
contract.

Observed deterministic traversal:

- ordered indices processed: 257..290
- SIF builds: 34 / 34 BUILD_PASS
- RUNTIME_QUALIFIED selected: 32
- candidate-specific exclusions: 2
- qualification retries for those exclusions: 0
- Batch-1 target-model/Qwen calls: 0
- optimizer updates: 0
- critic calls: 0
- teacher forwards: 0
- formal evaluation trajectories: 0
- GPU compute allocation: 0
- free space: approximately 1.507 TB

Excluded identities:

### ordered_index 264

Reference positive control failed:

- reference solution return code: -15
- final verifier reward: 0

Disposition:

`EXCLUDED_REFERENCE_POSITIVE_CONTROL_FAILED`

### ordered_index 272

Reference positive control failed:

- reference solution return code: 1
- final verifier reward: 1

The numeric final verifier reward does NOT override the failed reference
positive-control execution contract.

Disposition:

`EXCLUDED_REFERENCE_POSITIVE_CONTROL_FAILED`

These are model-free candidate-specific exclusions and do not consume
target-model attempts.

---

## 1. Pre-Qwen freeze must be committed first

No Qwen/vLLM target-model screening call is authorized until the completed
Batch-1 qualification/freeze artifacts are committed and pushed to GitHub
`main`.

The committed freeze must include at minimum:

1. 32-task qualification manifest;
2. frozen family/type manifest;
3. frozen source-resolution manifest;
4. frozen Batch-1 screening execution manifest;
5. qualification attempt ledger;
6. build ledger;
7. exclusion/disposition ledger;
8. staging/source/SIF integrity evidence;
9. exact implementation/runtime/relay/base-SIF identities;
10. pre-Qwen state summary.

The server state:

`BATCH1_PRE_QWEN_FREEZE_READY_STOP`

must transition to:

`BATCH1_PRE_QWEN_FREEZE_COMMITTED`

only after GitHub `main` contains the exact frozen artifacts.

Do not edit task identities after the commit.

---

## 2. Required freeze identity

The 32 selected tasks must be exactly the first 32 RUNTIME_QUALIFIED
identities encountered in deterministic ascending ordered_index traversal from
257 onward, after applying only the frozen qualification rules.

The two exclusions at 264 and 272 remain exclusions.

Assign the 32 qualified identities:

- global screen ranks 97..128;
- in ascending qualified ordered_index order;
- exactly one task per rank.

No family-aware reordering is allowed.

No task replacement after the pre-Qwen freeze.

---

## 3. Frozen Batch-1 rollout keys

For every global rank 97..128:

- exactly 8 rollout slots;
- total Batch-1 canonical key universe = 256.

Use the frozen seed formula:

`seed = 70000 + (global_screen_rank - 1) * 8 + (slot - 1)`

Therefore Batch-1 seeds are exactly:

`70768..71023`

Require:

- 256 unique canonical keys;
- 256 unique effective seeds;
- no overlap with Batch-0 seeds;
- task/rank/seed cross-check pass.

---

## 4. Family/source freeze

Before Qwen:

- family labels must come from the unchanged
  `formal_v23_primary_family_rules_v2_instruction_only` classifier;
- no manual family relabeling;
- no use of Batch-0 reward distribution to alter labels;
- source/task-tree/metadata hashes must pass;
- SIF size/hash must pass;
- staging provenance must prove byte-preserving mapping from canonical source;
- verifier bytes must remain unchanged;
- base SIF identity must match the frozen Batch-1 base SIF.

If any identity/hash mismatch occurs:

`BATCH1_PRE_QWEN_FREEZE_INTEGRITY_BLOCKED`

STOP.

---

## 5. Counter discipline

### Batch-local counters before Qwen

Expected:

- Batch-1 target_model_call_attempts = 0
- Batch-1 canonical_valid_outcomes = 0
- optimizer_updates = 0
- critic_calls = 0
- teacher_forwards = 0
- formal_evaluation_trajectories = 0

### Cumulative Formal-v2.3 counters before Batch-1 Qwen

Carry forward Batch-0:

- cumulative canonical_valid_outcomes = 768
- cumulative target_model_call_attempts = 769
- cumulative infrastructure_failed_attempts = 1
- cumulative infrastructure_retries = 1

Do NOT reset cumulative counters merely because Batch-1 is a new output root.

After the first successful Batch-1 rollout:

- cumulative canonical outcomes = 769
- cumulative target-model attempts = 770

assuming no new infrastructure failure occurs.

Qualification/build/reference-solution work does not count as target-model
calls.

---

## 6. Unconfirmed old Apptainer starter

A currently observed old Apptainer starter process was reported as PID
`3399148`, but PID identity may change/recycle.

Before Batch-1 Qwen launch, inspect read-only:

- PID/start time;
- owner;
- full command line;
- cwd;
- parent tree;
- open files;
- mount/instance association;
- GPU usage;
- whether it references Batch-1 output/source/SIF/runtime paths;
- whether it belongs to Formal-v2.3, AgentWorld, or another historical job.

Do NOT kill it merely because it is old or unexplained.

If it has no dependency/resource conflict with Batch-1, record
`NONBLOCKING_UNCONFIRMED_LEGACY_PROCESS_LEFT_UNTOUCHED` and proceed.

If it holds a current Batch-1 asset, GPU resource, or namespace in a way that
can affect screening:

`BATCH1_PROCESS_CONFLICT_BLOCKED`

STOP for review.

---

## 7. GitHub seal verification

After push to `main`, verify from the committed artifacts:

- selected task count = 32;
- exclusions exactly include 264 and 272 with their observed evidence;
- global ranks = 97..128;
- seeds = 70768..71023;
- family manifest frozen before model calls;
- source resolution = 32/32 PASS;
- SIF/source/task hashes pass;
- model/Qwen calls in the freeze = 0;
- no blind identity overlap;
- no Batch-0 identity overlap;
- current free space >=1.1 TB.

Only after these pass is Batch-1 target-model screening authorized.

---

## 8. Authorized Batch-1 H8 screening

Run exactly:

- 32 frozen tasks;
- 8 rollouts/task;
- 256 canonical outcomes if complete;
- global ranks 97..128;
- seeds 70768..71023;
- exact same Qwen3-8B identity as Batch-0;
- H8;
- thinking ON;
- generation budget 4096;
- same frozen sampling/context settings;
- runtime08 + vLLM 0.9.2;
- same stdio-lifecycle repair;
- same source-resolution mechanism;
- same parser/verifier/reward semantics.

No valid outcome may be resampled.

Keep attempt count distinct from canonical-outcome count.

---

## 9. Post-Batch-1 decision

After 256/256 valid Batch-1 outcomes:

1. seal Batch-1;
2. recompute cumulative results across 128 screened tasks;
3. recompute CORE_MIXED count;
4. recompute frozen-family CORE_MIXED distribution;
5. test:
   - cumulative CORE_MIXED >=32;
   - >=6 native families each with >=3 CORE_MIXED;
   - deterministic 32-task balanced subset constructible;
   - max family share <=40%;
6. record cumulative scientific counters;
7. record free bytes.

If all Protocol-109 gates pass:

`FORMAL_H8_DIVERSITY_AWARE_SCREEN_COMPLETE`

STOP. Do not train.

If gates fail and cumulative screened tasks <256, continue Protocol-118 with
the next deterministic +32 qualification -> pre-Qwen freeze -> screening
batch.

---

## 10. Still forbidden

- GRPO/formal training;
- optimizer updates;
- DEV 1-update training benchmark;
- critic;
- teacher;
- privileged guideline use;
- blind model calls;
- H16 screening;
- formal evaluation;
- Terminal-Bench;
- family classifier changes;
- task/seed substitution;
- reward-driven candidate admission;
- fourway deletion;
- unreviewed process killing.

