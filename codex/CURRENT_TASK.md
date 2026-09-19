# CURRENT TASK — Formal v2.1 Screening Timeout Recovery + Exact Resume

> Screening parent execution freeze:
> `0eb4b3458e8a551464b6d3fe98589baae747a09e`
>
> Current screening runner:
> `2a3488b252159e112adb3593c5c798db6bc5e8b4`
>
> Formal screening has PAUSED after an unbounded Apptainer exec lifecycle/command hang at rank 30.
>
> Authoritative checkpoint from Supervisor/user report:
> - 232 / 384 VALID rollout rows are retained;
> - GPU / Ray / Apptainer resources from the interrupted run have been released;
> - no training, critic, teacher, guideline, or blind evaluation has started;
> - do NOT resample or alter any of the 232 completed outcomes.

This task has two purposes:
1. make the TermiGen adapter bounded and recoverable without changing task/model/reward semantics;
2. resume the frozen screen exactly from the first missing rank/slot.

---

## 1. Freeze and audit the 232-row checkpoint BEFORE any new model call

On the server output root:

`/mnt/data/ywj/formal_v21_qwen_screening_v21`

Verify and seal:

- rollout ledger exists and parses;
- exactly 232 rows;
- no duplicate (screen_rank, rollout_slot);
- keys are exactly ranks 1–29 × slots 1–8;
- effective seed for every row equals:
  `42 + (screen_rank - 1) * 8 + (rollout_slot - 1)`;
- every row has `valid_outcome=true`;
- every reward is exactly 0.0 or 1.0;
- model_updates=0, critic_calls=0, teacher_calls=0, guideline_used=false;
- frozen model/sampling/task/SIF provenance matches execution freeze `0eb4b34...`.

If the first missing slot is NOT rank 30 / slot 1, STOP and report the actual first gap.

Expected first missing slot if the 232-row checkpoint is exact:
- screen rank = 30
- rollout slot = 1
- effective seed = 274
- task = `sqlmap_injection_exploit_hard`
- ordered index = 43

Create BEFORE any new model call:

`docs/evidence/formal_v21/formal_v21_screening_checkpoint_232.json`

Include:
- ledger SHA256/bytes/row count;
- exact completed key range;
- reward summary only as descriptive evidence;
- first missing key;
- process/GPU/Apptainer stopped assertions;
- scientific counters.

Do not use observed rewards to change any recovery parameter.

---

## 2. Diagnose the interrupted rank30/slot1 without resampling

Inspect retained:
- runner stdout/stderr;
- Ray session logs;
- screening events JSONL;
- `runtime/rank_30_slot_01`;
- Apptainer instance/process logs if any;
- shell/process evidence already captured before cleanup.

Determine:
- whether Qwen had already produced an assistant response;
- which turn hung;
- exact raw assistant text if recoverable;
- exact parsed command if recoverable;
- whether any earlier turns in that slot completed;
- whether any verifier reward was ever produced/observed.

Seal this in:

`docs/evidence/formal_v21/formal_v21_rank30_slot1_interruption.json`

CRITICAL:
- do not claim the raw output is recovered unless bytes/text are actually present in retained evidence;
- do not reconstruct it from memory or infer it from the task;
- no formal model call in this diagnostic phase.

If a verifier reward for slot 30/1 was already observed anywhere, STOP for Supervisor review.

---

## 3. Protocol amendment: activate bounded execution from frozen task metadata

The root cause is visible in current code:

- `TermiGenSkyRLEnv.step()` calls `adapter.step(command)` with no timeout;
- `_finish()` calls `adapter.verify()` with no timeout;
- `TermiGenSifEnv.step/verify` support timeout arguments but formal screening never supplies them.

Do NOT invent a timeout from observed rewards or task difficulty.

Read the frozen source `task.toml` for the screening candidates and seal:
- `[agent].timeout_sec`;
- `[verifier].timeout_sec`.

Because task TOML identity is already frozen, use ONLY those task-declared timeout values.

If the required timeout fields are missing or malformed, STOP
`BLOCKED_SCREENING_TIMEOUT_METADATA`.

Create and COMMIT/PUSH before any resumed formal model call:

`docs/evidence/formal_v21/formal_v21_screening_timeout_recovery_amendment.json`

The amendment must disclose:
- it is post-outcome engineering recovery after 232 valid rows;
- completed rows are immutable;
- no reward from the interrupted slot was used to choose the recovery;
- command/verifier timeout values come only from frozen task metadata;
- rank30/slot1 will retain frozen seed 274;
- selection threshold/window/order/model/sampling config remain unchanged;
- no ninth rollout and no reward-conditioned retry is permitted.

---

## 4. Adapter engineering fix

Implement project-owned changes only. Do not edit pinned SkyRL or TermiGen source tasks.

### 4.1 Persist model output BEFORE executing a command

In the project-owned TermiGen SkyRL wrapper, before any model-generated command is executed:

- append an fsync'd episode-local turn journal entry containing:
  - rank/slot/episode identity when available;
  - turn index;
  - raw assistant text;
  - parsed action type;
  - exact parsed command;
  - timestamp;
- write under the project-owned formal runtime root;
- never include verifier/test contents.

This journal is specifically to make future post-output infrastructure recovery exact.

### 4.2 Inner command timeout

For student commands, enforce the frozen task-declared agent timeout INSIDE the persistent instance, not only on the host-side `apptainer exec` client.

Use a robust in-instance timeout mechanism (e.g. coreutils `timeout`) so the command process itself is terminated when the bound is reached.

Requirements:
- timeout is an environment observation, not an automatic rollout failure;
- return a bounded observation explicitly indicating command timeout;
- mark `timed_out=true`;
- preserve the same episode instance if healthy;
- allow the model to consume the timeout observation on the next turn;
- do not change max_turns=4.

### 4.3 Outer Apptainer lifecycle watchdog

The outer `apptainer exec` must also have a slightly larger lifecycle watchdog than the inner command bound.

If the OUTER lifecycle watchdog fires:
- do NOT convert it silently to an ordinary reward-0 command;
- append recovery evidence;
- force-clean only the task-owned instance if necessary;
- STOP the formal run so the persisted pre-step journal can be used for exact recovery.

No silent resampling.

### 4.4 Verifier timeout

Use the frozen task-declared verifier timeout.

If verifier execution/staging cannot complete safely:
- do not coerce missing reward to 0;
- stop with screening outcome-recovery status.

### 4.5 Teardown

Make close/teardown bounded.
If graceful task-owned instance stop fails, use the narrow Apptainer force-stop path for that exact owned instance and verify zero owned instances remain.

Do not kill other users' instances/processes.

---

## 5. Tests BEFORE formal resume

No formal Qwen rollout until all tests pass.

Required tests:

1. unit: normal command returns unchanged;
2. unit/real adapter: a command exceeding the bound returns timeout observation and rc/timed_out evidence;
3. after an INNER command timeout, the same persistent episode remains usable for a subsequent benign command;
4. outer lifecycle watchdog fails closed and cleans only the owned instance;
5. verifier timeout/missing reward fails closed;
6. pre-step journal is fsync'd before `adapter.step`;
7. no verifier/test path is exposed during student phase;
8. zero owned instances after teardown;
9. existing adapter/DEV regression suite passes.

Also run a DEV-only deterministic replay check with Qwen3-8B:
- same frozen prompt;
- same sampling config;
- same effective seed;
- two fresh inference-engine lifecycles;
- compare the first assistant output byte-for-byte/hash.

This DEV check is only to characterize whether same-seed restart is deterministic on the actual 4×4090 stack. It is NOT a formal screening rollout.

If same-seed replay is not deterministic, STOP
`BLOCKED_SCREENING_REPLAY_NONDETERMINISTIC`.

Commit/push the adapter fix + tests before formal resume.

---

## 6. Recovery rule for the interrupted rank30/slot1

The original frozen failure policy preferred exact preserved-trajectory recovery.

### Case A — exact original model-output prefix is recoverable

If Section 2 recovered the exact raw model-output/action prefix:

- reconstruct a fresh episode using ONLY the same already-sampled actions;
- do not call Qwen for the recovered prefix;
- replay earlier completed commands in original order;
- execute the hung command under the newly frozen timeout;
- verify recovered observations/state as far as retained evidence allows;
- only after the recovered prefix reaches the first not-yet-sampled turn may Qwen be called again with effective seed 274 and the reconstructed history.

If exact reconstruction diverges materially, STOP
`BLOCKED_SCREENING_OUTCOME_RECOVERY`.

### Case B — original raw model output is NOT recoverable

This is a transparent amendment to the original stricter failure policy.

Permit EXACTLY ONE same-slot replay of rank30/slot1 only if ALL are true:
- 232 prior rows are sealed immutable;
- no verifier reward for rank30/slot1 was observed;
- DEV same-seed replay test passed;
- model/checkpoint/sampling config unchanged;
- rank30/slot1 uses the same frozen effective seed 274;
- no alternate sample is retained;
- the replay is explicitly marked
  `same_slot_same_seed_infra_replay=true`;
- the reason is infrastructure hang, never reward.

This replay is NOT an extra ninth sample and must occupy the original slot 30/1.

If it fails again after model output, rely on the new pre-step journal for exact recovery; do not sample a replacement.

---

## 7. Resume the formal screen

After the amendment + code/tests commits are pushed:

- start from the existing 232-row ledger;
- never rewrite/delete rows 1–232;
- fill the first missing slot only;
- continue strict rank/slot order to 384;
- use exactly the original frozen:
  - Qwen3-8B checkpoint;
  - screen seed semantics;
  - sampling params;
  - max turns;
  - success definition;
  - 2..6 / 8 qualifier threshold;
  - all-48 requirement;
  - first-six selection rule.

A student command timeout is part of the trajectory/environment interaction.
It is NOT itself success/failure; final isolated verifier reward remains the only success label.

No training, critic, teacher, guideline, or blind evaluation.

---

## 8. Evidence and report

Append to the existing screening ledger; do not create competing outcome ledgers.

Create:

- `docs/71_FORMAL_V21_SCREENING_TIMEOUT_RECOVERY.md`
- `docs/evidence/formal_v21/formal_v21_screening_checkpoint_232.json`
- `docs/evidence/formal_v21/formal_v21_rank30_slot1_interruption.json`
- `docs/evidence/formal_v21/formal_v21_screening_timeout_recovery_amendment.json`

Final report must state:
- whether rank30/slot1 original model output was recoverable;
- whether same-slot replay was used;
- exact frozen metadata timeout values;
- DEV deterministic replay result;
- adapter timeout tests;
- completed rollout count;
- any command timeouts observed after amendment;
- no completed pre-amendment row changed;
- scientific counters.

---

## 9. Allowed stop statuses

- `SCREENING_RESUMED_AFTER_TIMEOUT_RECOVERY`
- `TRAIN_TASKS_FROZEN` if the full original screening task later completes
- `BLOCKED_SCREENING_TIMEOUT_METADATA`
- `BLOCKED_SCREENING_REPLAY_NONDETERMINISTIC`
- `BLOCKED_SCREENING_OUTCOME_RECOVERY`
- `BLOCKED_SCREENING_ADAPTER_RECOVERY`
- existing screening integrity/storage/infra statuses

Fail closed. Do not skip rank30/slot1 and do not touch rank30/slot2 until slot1 is validly resolved.
