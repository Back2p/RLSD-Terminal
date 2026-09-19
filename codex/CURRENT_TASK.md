# CURRENT TASK — Stage 0A Integrity Amendment 001: Async Instrumentation Regression + One Same-Slot Replay

> Supervisor decision:
> **APPROVE ONE NARROW DEV-ONLY INTEGRITY RECOVERY**
>
> Incident commit:
> `6f8864cb8d76b0ed3bf3c205c5a45a8a7cc52e2f`
>
> Parent execution freeze:
> `538765acf86b01762c804b3a028499fad1fbbaf1`
>
> Affected canonical slot:
> - G = 256
> - DEV index = 0
> - task = `R_package_dependency_missing_medium`
> - rollout slot = 1
> - effective seed = 42
>
> The interrupted request produced NO valid Stage 0A outcome:
> - model requests started = 1
> - completed rollouts = 0
> - raw assistant output fsynced = false
> - environment actions executed = 0
> - reward outcome accepted = 0
> - training/critic/teacher/blind evaluation = 0
>
> Stage 0A remains DEV-only engineering calibration.
>
> This amendment authorizes exactly ONE same-slot / same-seed infrastructure
> replay, but ONLY AFTER the regression tests below pass and are committed.

---

## 1. Why this replay is scientifically acceptable

The first seed-42 request is classified as an **aborted engineering request**,
not a completed rollout, because the runner failed before the evidence boundary:

`model response → exact token metadata → raw-output fsync → parser classification → env.step`

The failure occurred before:
- raw output was sealed;
- parser action was accepted;
- any environment action;
- any verifier reward.

Therefore the Stage 0A canonical outcome set still has zero completed keys.

The recovery policy is:

- preserve the incident permanently;
- never pretend the first request did not happen;
- replay the SAME canonical slot with SAME seed exactly once;
- the replay occupies the original canonical rollout key;
- the aborted request remains separately counted as an infrastructure request;
- do not add a ninth/fifth/replacement scientific rollout.

If Stage 0A G=256 eventually completes 48 canonical rollouts, the total Qwen
request count will be at least 49 because the aborted request must remain
visible.

This is permitted because Stage 0A is an engineering calibration, not a
confirmatory algorithm endpoint.

---

## 2. FIRST: add regression tests before any model call

Current tests do NOT yet directly cover the incident.

Update:

`tests/test_formal_v22_stage0a.py`

or add a dedicated test file.

Before replay, tests MUST cover all of the following.

### A. Async vLLM exact-token instrumentation

Using a synthetic/fake `AsyncVLLMInferenceEngine` output compatible with the
pinned interface, verify that the Stage 0A instrumentation exports:

- `generated_token_counts`
- count derived from exact `CompletionOutput.token_ids`
- `finish_reason`
- `stop_reason`

Verify the same contract for both:
- synchronous `VLLMInferenceEngine`;
- asynchronous `AsyncVLLMInferenceEngine`.

The regression test must FAIL against the pre-fix runner semantics and PASS
against the repaired runner.

### B. Missing exact token count fails closed

Synthetic output with missing/unavailable `token_ids` MUST raise/stop before:

- raw outcome acceptance;
- parser-result ledger acceptance;
- `env.step()`.

No reconstructed tokenizer length may silently replace the exact engine count
for the Stage 0A primary near-cap gate.

### C. fsync-before-env-step ordering

Create a synthetic/fake env and journal writer.

Assert call ordering is strictly:

1. receive raw assistant output + exact engine token metadata;
2. append journal record;
3. flush;
4. `os.fsync()`;
5. only then call `env.step(parsed_command)`.

For parser-invalid output, raw output/metadata must still be fsynced before the
turn is recorded/continued.

A test must fail if `env.step` can happen before fsync.

### D. dual-stop retention contract at runner boundary

Without Qwen inference, verify the runner preserves complete raw strings for:

- `<command>echo ok</command>`
- `<action>done</action>`

and canonical parsing sees valid closing tags.

### E. replay guard

Add a persistent replay marker/event check so that:

- affected key G256/dev0/slot1 may start exactly one approved replay;
- if that approved replay is started and fails before producing a canonical
  valid row, the runner MUST STOP for Supervisor review;
- it must NOT automatically start a second model replay for this key.

---

## 3. Commit the regression gate BEFORE replay

Before any new Qwen request:

1. run targeted Stage 0A tests;
2. run existing adapter/project tests relevant to TermiGen;
3. update:
   `docs/evidence/formal_v22/formal_v22_stage0a_engineering_amendment_001.json`
4. set its status to:
   `SUPERVISOR_APPROVED_PENDING_REPLAY`
5. record:
   - incident commit;
   - repaired runner SHA;
   - regression test SHA;
   - test results;
   - this Supervisor-authorization commit;
   - replay_count_allowed = 1;
   - same_slot = true;
   - same_seed = 42;
   - scientific_outcome_replaced = false;
   - prior_valid_outcome_exists = false.

Commit/push this pre-resume gate.

NO Qwen request before that commit.

---

## 4. Approved replay

After the regression-gate commit is pushed:

Replay exactly:

- generation budget: 256
- DEV index: 0
- task: `R_package_dependency_missing_medium`
- rollout slot: 1
- effective seed: 42

Required event metadata:

- `same_slot_same_seed_infra_replay = true`
- `replay_ordinal = 1`
- `original_request_aborted_before_evidence_boundary = true`
- parent incident commit
- repaired runner SHA

This replay is the canonical Stage 0A slot1 outcome if and only if:

- exact engine token count is present;
- raw output is fsynced;
- canonical parser classification is recorded;
- environment processing follows the frozen protocol;
- final rollout row is valid.

Do NOT compare reward to the lost first request; it is unavailable.

---

## 5. Replay failure rule

If this one approved replay fails BEFORE a valid canonical rollout row:

- do not make another model call for G256/dev0/slot1;
- preserve all evidence;
- stop:
  `BLOCKED_STAGE0A_INTEGRITY_REPLAY_FAILED`.

If raw assistant output and exact token metadata HAVE already been fsynced,
but a later environment/verifier/lifecycle issue occurs:

- do not resample the model;
- recover/continue from the sealed raw trajectory if the frozen recovery
  mechanism permits exact continuation;
- otherwise stop for Supervisor review.

---

## 6. If replay succeeds, resume Stage 0A normally

After the one replay produces a valid canonical slot1 row:

Continue the frozen Stage 0A G=256 cell in exact canonical order through the
remaining 47 slots.

Rules from the parent task remain unchanged:

- all 48 canonical outcomes required before gate calculation;
- no reward-based stopping;
- parser-invalid is data, not retry;
- no replacement rollouts;
- dual stops unchanged;
- max turns = 4;
- G=256 and max_input_length=40448;
- exact engine-token count is the primary cap metric;
- raw-output fsync before every env action;
- training / RLSD teacher / critic / guideline / blind eval remain zero.

After all 48 G=256 canonical rollouts:

- compute the frozen engineering gate;
- PASS → select G=256 and STOP Stage 0A;
- FAIL → seal G=256 and then proceed to G=512 under the already-frozen ladder.

Do not change this based on observed rewards.

---

## 7. Required accounting

From now on keep separate counters:

### Model request counters
- total Qwen requests started;
- aborted infrastructure requests;
- approved same-slot recovery requests.

### Scientific/engineering outcome counters
- canonical Stage 0A rollout rows;
- unique canonical keys;
- valid completed outcomes.

The aborted first request MUST NOT be counted as:
- a completed rollout;
- a failure reward;
- a parser-invalid turn;
- a near-cap turn.

It MUST remain in the engineering incident accounting.

---

## 8. Evidence updates

Update/create as execution proceeds:

- `docs/76_FORMAL_V22_STAGE0A_ACTION_FORMAT_RESULTS.md`
- `docs/evidence/formal_v22/formal_v22_stage0a_engineering_amendment_001.json`
- `docs/evidence/formal_v22/formal_v22_stage0a_rollouts.jsonl`
- `docs/evidence/formal_v22/formal_v22_stage0a_budget_summary.json`
- selected scaffold only if a complete budget passes.

Do not rewrite the incident file to hide the original failure.

---

## 9. Final statuses

Allowed:

- `STAGE0A_SCAFFOLD_SELECTED`
- `BLOCKED_ACTION_FORMAT_GATE`
- `BLOCKED_STAGE0A_INTEGRITY_REPLAY_FAILED`
- `BLOCKED_STAGE0A_STOP_CONTRACT`
- `BLOCKED_STAGE0A_CONTEXT_BUDGET`
- `BLOCKED_STAGE0A_INFRA`
- `BLOCKED_STAGE0A_INTEGRITY`

STOP after Stage 0A.

No Stage 0B is authorized.
