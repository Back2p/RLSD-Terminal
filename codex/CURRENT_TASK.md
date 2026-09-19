# CURRENT TASK — Formal v2.1 Frozen 48 × 8 Qwen Training-Screen

> Supervisor audit accepts freeze commit:
> `7368c69450b2cd80e1e86c936ce0a37431355078`
>
> Authoritative frozen training-screen window:
> - ranks 1–48
> - ordered indices 14–61
> - 48/48 structurally qualified
> - zero target-model outcomes observed before freeze
>
> This task runs ONLY the preregistered read-only Qwen screening and mechanically freezes the six training tasks.
> It does NOT generate privileged guidelines, instantiate an optimizer, train, run critics/teachers, or evaluate blind tasks.

---

## 1. Frozen inputs — do not change

Preregistration:
- `1a21cd6dd43c6941f709a9cc71aaad932713400b`

Frozen screen-window commit:
- `7368c69450b2cd80e1e86c936ce0a37431355078`

Frozen window manifest:
- `docs/evidence/formal_v21/formal_v21_training_screen_window_frozen.json`

Frozen structural ledger:
- `docs/evidence/formal_v21/formal_v21_training_screen_structural_ledger_v2.jsonl`

Corrected blind manifest:
- `docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json`

TermiGen source:
- `03bddac74ada2fa344df0e93b4a3ace2034294d1`

Student/screen model:
- original read-only Qwen3-8B
- `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`

SkyRL:
- `fc591709e31e215c0147db748cb03208bb1c9e8b`

Runtime pins:
- Python 3.12.14
- Ray 2.44.0
- PyTorch 2.7.0+cu128
- vLLM 0.9.2
- 1 inference engine
- tensor parallel size 4
- dtype bfloat16
- max_num_batched_tokens 1024
- max_num_seqs 4
- enforce_eager=true
- gpu_memory_utilization=0.4
- prefix caching=false
- async_engine=true
- batched=false
- zero_reward_on_non_stop=false

Frozen rollout policy:
- max input length 2048
- max turns 4
- max generated length per turn 256
- temperature 0.7
- top_p 0.95
- min_p 0
- top_k -1
- stop = `["</command>"]`
- include_stop_str_in_output=true
- conversation multi-turn=true

Frozen screening rule:
- screen seed = 42
- exactly 8 independent rollouts per candidate
- process ALL 48 candidates
- qualifier iff success count is in [2, 6], inclusive
- select the FIRST 6 qualifiers in frozen screen-rank order
- no early stop
- no second window
- no adaptive threshold
- if fewer than 6 qualifiers after all 48: `BLOCKED_TRAIN_POOL`

---

## 2. Pre-screen integrity gate

Before ANY Qwen rollout:

1. `git pull origin main`.
2. Verify HEAD contains freeze commit `7368c694...`.
3. Parse the frozen manifest and assert:
   - status = `TRAIN_SCREEN_WINDOW_FROZEN`;
   - exactly 48 candidates;
   - screen ranks exactly 1..48;
   - ordered indices exactly 14..61;
   - 48 unique task IDs;
   - every candidate has target-model/model counters = 0;
   - every SIF path exists;
   - every retained SIF SHA256 and byte size match the frozen manifest.
4. Verify blind primary/alternate SIFs and identities are NOT in the screening input.
5. Measure server free space. Maintain the existing 60GB emergency floor.
6. Verify Qwen3-8B model path and pinned SkyRL/runtime versions.
7. Verify the model is used inference-only:
   - no optimizer;
   - no backward;
   - no gradient update;
   - no teacher;
   - no Hindsight critic;
   - no privileged guideline.

If any frozen identity/hash/SIF mismatch exists, STOP `BLOCKED_SCREENING_INTEGRITY`.

---

## 3. Freeze the screening execution plan BEFORE outcomes

Before the first target-model call create and commit/push:

`docs/evidence/formal_v21/formal_v21_qwen_screening_execution_frozen.json`

It must include:
- parent freeze commit `7368c694...`;
- hashes of the frozen window manifest and structural ledger;
- Qwen model provenance/path;
- SkyRL/runtime pins;
- all sampling parameters above;
- screen seed = 42;
- rank order = 1..48;
- exactly 8 rollout slots per rank;
- fresh episode/reset for every rollout;
- success definition;
- all-48/no-early-stop rule;
- [2,6] qualification threshold;
- first-six selection rule;
- failure/retry policy below;
- counters all zero at plan freeze.

### Seed semantics

Use the preregistered screen seed `42` exactly.

Before any outcome, document how the installed SkyRL/vLLM path implements the eight independent samples from this seed.

- If the existing stack natively supports 8 independent samples under one frozen run seed, use it.
- If it requires deterministic per-rollout seed derivation, define and freeze that derivation BEFORE the first rollout, derived only from seed 42 + frozen screen rank + rollout slot.
- Do NOT choose or alter seeds after seeing any reward.
- Do NOT use task difficulty/name/outcome to choose seeds.

If the stack cannot provide a deterministic, auditable interpretation of the frozen seed without changing the protocol, STOP `BLOCKED_SCREENING_SEED_SEMANTICS`.

No target-model rollout may happen until this execution manifest is successfully pushed.

---

## 4. Exact screening execution

Process screen ranks strictly 1 → 48.

For EACH candidate run exactly 8 independent rollouts.

For EACH rollout:

1. Start from a fresh candidate episode/reset using the already-qualified retained SIF.
2. Confirm student phase cannot see:
   - `/tests/test.sh`;
   - verifier reward files;
   - privileged guideline;
   - blind-task material.
3. Give Qwen only the normal student-visible task instruction/history/observations through the validated TermiGen/SkyRL adapter.
4. Run the frozen multi-turn sampling policy.
5. Preserve raw model output, parsed action, observation chain, termination reason, turn count, token counts where available.
6. At terminal/finalize boundary run the isolated verifier exactly once on that episode state.
7. Record numeric verifier reward.

### Success definition

A rollout success is ONLY:

`numeric verifier reward == 1.0`

A rollout failure is:

`numeric verifier reward == 0.0`

If verifier output is missing, non-numeric, outside the expected binary contract, or the episode cannot be verified, treat it as an engineering/infrastructure failure — do NOT coerce it into success/failure.

Exactly 8 VALID screening outcomes are required for every one of the 48 candidates.

---

## 5. Failure / retry policy — avoid outcome-dependent resampling

Infrastructure recovery must never create selection bias.

### Before model output exists

A generic infrastructure failure before a rollout produces model output may be retried for the same frozen slot/seed.

### After model output exists

Once a rollout has produced model output/action trajectory:
- do NOT resample that slot because its verifier result is inconvenient or because verification infrastructure failed;
- recover and verify the SAME preserved trajectory/episode state if possible;
- if the same outcome cannot be recovered without resampling, STOP `BLOCKED_SCREENING_OUTCOME_RECOVERY`.

### Candidate-level / engine interruption

Do not silently restart with new stochastic samples.

Use the frozen execution seed/slot mapping and append-only evidence to resume exactly. If exact resume is impossible, STOP for Supervisor review.

Never:
- drop a failed rollout;
- replace a rollout;
- run a ninth rollout and choose which eight to keep;
- retry based on reward;
- skip a candidate.

---

## 6. Model immutability

Screening is read-only inference.

Before first rollout and after final rollout, seal enough evidence to prove:
- same Qwen checkpoint/model provenance;
- optimizer objects = 0;
- backward calls = 0;
- parameter updates = 0.

No training state or checkpoint may be written as part of screening.

---

## 7. Append-only outcome evidence

Create:

`docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl`

One row per completed rollout, exactly 384 rows if complete.

Each row must include at least:
- schema version;
- screen rank;
- ordered index;
- task ID;
- frozen task/SIF identity hashes;
- rollout slot 1..8;
- effective seed / seed provenance;
- model provenance;
- sampling config identifier;
- episode start/reset evidence;
- turn count;
- termination/finalize reason;
- verifier reward;
- success boolean;
- trajectory/log artifact SHA256 or compact deterministic evidence reference;
- model_updates=0;
- critic_calls=0;
- teacher_calls=0;
- guideline_used=false.

Do not expose verifier/test content to the model transcript.

Also create a compact per-candidate summary:

`docs/evidence/formal_v21/formal_v21_qwen_screening_summary.json`

For all 48 ranks include:
- rank/index/task;
- 8 rollout rewards in frozen slot order;
- successes / 8;
- qualification boolean = 2 <= successes <= 6.

Process all 48 before selection even if six qualifiers appear early.

---

## 8. Mechanical training-task selection

ONLY after all 384 valid rollout outcomes are sealed:

1. Traverse screen rank 1..48.
2. Qualifier iff success count ∈ {2,3,4,5,6}.
3. Select the FIRST SIX qualifiers.
4. No subjective judgment.
5. No preference for task family/difficulty/runtime.
6. Do not replace a selected task because it looks undesirable.

If fewer than six qualifiers:
- status = `BLOCKED_TRAIN_POOL`;
- select none as a formal six-task set;
- do not extend the 48-window;
- do not alter threshold.

If at least six qualifiers, create:

`docs/evidence/formal_v21/formal_v21_selected_training_tasks_frozen.json`

Include:
- exactly six selected tasks in selected rank order;
- their original screen ranks/ordered indices/task IDs;
- success counts and 8 reward cells;
- task/SIF hashes;
- selection rule;
- count of all qualifiers;
- assertion that all 48 were processed before selection;
- no guideline/teacher/critic/training has occurred.

---

## 9. Storage

Retain all 48 screen SIFs through completion of this screening task.

Do NOT delete unselected SIFs in this task.

Current freeze reference:
- retained 48-window SIF bytes = 23,260,504,064
- server free after freeze = 494,951,206,912
- pre-training minimum gate = 383,982,454,448

Measure current space before/after screening.

If screening itself threatens the 60GB emergency floor, STOP `BLOCKED_SCREENING_STORAGE`.

Do not delete blind SIFs or prior scientific assets.

---

## 10. Hard prohibitions

Absolutely NO:
- optimizer construction;
- backward;
- weight update;
- GRPO training;
- Hindsight critic;
- RLSD privileged teacher;
- privileged guideline generation or use;
- blind primary/alternate rollout;
- formal evaluation;
- reward-conditioned retry;
- adaptive screening threshold;
- second screening window;
- manual task substitution;
- task/Dockerfile/verifier edits;
- inspecting verifier tests to help the student;
- changing Qwen checkpoint after screening begins.

---

## 11. Deliverables

Report:

`docs/70_FORMAL_V21_QWEN_TRAINING_SCREEN.md`

Evidence:
- `docs/evidence/formal_v21/formal_v21_qwen_screening_execution_frozen.json`
- `docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl`
- `docs/evidence/formal_v21/formal_v21_qwen_screening_summary.json`
- if >=6 qualifiers:
  `docs/evidence/formal_v21/formal_v21_selected_training_tasks_frozen.json`

Report:
- exact runtime/model pins;
- 48×8 = 384 valid outcomes;
- success count for every rank;
- number of qualifiers;
- selected first six, if available;
- any infra interruptions and exact recovery semantics;
- model/critic/teacher/optimizer/eval counters;
- server free before/after;
- confirmation blind set untouched.

---

## 12. Allowed final statuses

### `TRAIN_TASKS_FROZEN`

Only if:
- all 48 candidates processed;
- exactly 8 valid outcomes each;
- 384 total valid rollouts;
- first six [2,6]-qualifiers mechanically frozen;
- evidence committed/pushed;
- no training/guideline/critic/teacher/blind eval occurred.

### `BLOCKED_TRAIN_POOL`

All 48 × 8 completed but fewer than six candidates satisfy 2..6 successes.

### `BLOCKED_SCREENING_INTEGRITY`

Frozen identity/SIF/model provenance mismatch.

### `BLOCKED_SCREENING_SEED_SEMANTICS`

Cannot implement the frozen seed-42 independent-rollout contract audibly before outcomes.

### `BLOCKED_SCREENING_OUTCOME_RECOVERY`

A post-output infrastructure failure cannot be recovered without resampling.

### `BLOCKED_SCREENING_STORAGE`

Safe storage floor cannot be maintained.

### `BLOCKED_SCREENING_INFRA`

Other generic infrastructure failure blocks exact continuation.

---

## 13. Supervisor stop

Even if status = `TRAIN_TASKS_FROZEN`, STOP.

Do NOT:
- generate privileged guidelines;
- call teacher;
- call Hindsight critic;
- instantiate optimizer;
- train Hindsight arm;
- train Hierarchical arm;
- evaluate blind tasks.

The next Supervisor task will audit the six frozen training tasks and authorize the next preregistered phase.

---

## 14. Completion format

```text
Formal v2.1 frozen Qwen screening complete.

Commit: <sha>
Overall: TRAIN_TASKS_FROZEN / BLOCKED_TRAIN_POOL / BLOCKED_...
Parent window freeze: 7368c69450b2cd80e1e86c936ce0a37431355078
Screen model: Qwen3-8B read-only
Screen seed: 42
Candidates completed: <n>/48
Valid rollout outcomes: <n>/384
Qualifiers (2..6 successes): <n>
Selected first six ranks: [...]
Selected task IDs: [...]
Non-DEV screening rollouts: <n>
Optimizer updates: 0
Critic calls: 0
Teacher calls: 0
Guidelines used/generated: 0
Blind rollouts/evaluation: 0
Server free before: ...
Server free after: ...
Report: docs/70_FORMAL_V21_QWEN_TRAINING_SCREEN.md
Execution freeze: docs/evidence/formal_v21/formal_v21_qwen_screening_execution_frozen.json
Rollout ledger: docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl
Summary: docs/evidence/formal_v21/formal_v21_qwen_screening_summary.json
Selected training tasks: docs/evidence/formal_v21/formal_v21_selected_training_tasks_frozen.json
```
