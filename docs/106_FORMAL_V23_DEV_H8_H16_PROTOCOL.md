# Formal v2.3 — DEV-Only Qwen3-8B H8 vs H16 Calibration

Date: 2026-09-22

## Supervisor decision

Phase A is accepted as:

`PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY`

Accepted seal commit:

`4d5d4720573160751cb14a664badfdeec5b81a4e`

Frozen formal pools are now immutable for this task:

- blind primary: 16
- blind alternate: 8
- training-screen candidates: 96
- total unique formal identities: 120

No task in those 120 identities may receive a Qwen/model call in this task.

This protocol authorizes only a DEV-only H8-vs-H16 calibration using the
previously exposed DEV identities.

It does NOT authorize:

- formal training-screen difficulty screening;
- blind evaluation;
- GRPO/Hindsight/Hierarchical training;
- critic or teacher execution.

---

## 1. DEV task identities

Use exactly the 10 already-exposed, runtime-qualified DEV tasks in:

`docs/evidence/formal_v22/meeting_108_109_clean_pool/formal_v22_dev_manifest_proposal.json`

In manifest order:

1. `task_000000_015c9641`
2. `task_000000_01ee6df4`
3. `task_000000_0228cd64`
4. `task_000000_02943f57`
5. `task_000000_0319faa5`
6. `task_000000_0326fa70`
7. `task_000000_03444611`
8. `task_000000_034899ca`
9. `task_000000_036e5aea`
10. `task_000000_03886675`

Do not use excluded DEV failure:

`task_000000_0363c096`

These DEV identities remain permanently excluded from formal clean
training/evaluation.

---

## 2. Pre-model identity gate

Before any target-model inference:

### 2.1 Model identity

Locate the exact Qwen3-8B model artifact used by the repaired Formal-v2.2
difficulty-screening scaffold.

Record:

- absolute server path;
- model family/name;
- parameter scale;
- config SHA256;
- tokenizer SHA256 or deterministic tokenizer identity;
- model directory/tree identity or weight-file hashes;
- revision/source provenance where available.

Hard requirement:

- model must be Qwen3-8B;
- do NOT use any Qwen3-1.7B artifact;
- do NOT silently substitute another 8B checkpoint.

If the exact prior Qwen3-8B artifact cannot be unambiguously identified, STOP:

`DEV_H8_H16_MODEL_IDENTITY_UNRESOLVED`

with zero Qwen calls.

### 2.2 Runtime identity

Use the r2 fully-offline verifier/dependency runtime frozen in Phase A for all
DEV verifier interactions:

- runtime:
  `formal-v23-forward-only-offline-runtime-20260922-r2`
- runtime manifest SHA256:
  `59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032`
- relay:
  `formal-v23-forward-only-offline-relay-20260922-r2`
- relay manifest SHA256:
  `b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1`
- offline bundle manifest SHA256:
  `d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08`

No verifier-time downloading or public dependency fetch.

### 2.3 Process collision check

Perform a read-only pre-model snapshot of existing Apptainer/Ray/vLLM/model
processes.

Do not kill anything.

Use fresh unique process/runtime/instance namespaces where possible.

If collision cannot be avoided without mutating another process, STOP:

`DEV_H8_H16_INFRA_COLLISION_BLOCKED`

---

## 3. DEV positive-control gate

Before any Qwen call, run one fresh model-free positive control on all 10 DEV
tasks under the r2 verifier runtime.

Require for each:

- pristine verifier reward = 0;
- official reference solution succeeds;
- final verifier reward = 1;
- reset/teardown PASS;
- no verifier-time downloading;
- no public dependency fetch;
- task/SIF identity matches the committed DEV evidence.

Required: 10/10.

If <10/10, STOP:

`DEV_H8_H16_POSITIVE_CONTROL_FAILED`

and make zero target-model calls.

Do not replace a failed DEV identity in this protocol.

---

## 4. Frozen paired H8/H16 design

If the 10/10 positive-control gate passes:

- tasks: 10
- rollout slots per task per horizon: 8
- H8: `max_turns=8`
- H16: `max_turns=16`
- trajectories per horizon: 80
- total target-model trajectories: exactly 160

Paired seed formula:

`62000 + task_index * 8 + slot`

where:

- task_index = 0..9 in the DEV manifest order above;
- slot = 0..7.

Thus effective seeds are exactly 62000..62079.

Each seed appears exactly twice:

- once for H8;
- once for H16;

on the same task and slot.

No adaptive resampling.

No retry because of reward.

If a sealed trajectory ends in a valid model/runtime outcome, preserve it even
if reward = 0.

---

## 5. Frozen model/generation contract

Hold all settings fixed across H8/H16 except `max_turns`.

Use the repaired Formal-v2.2 target-model generation contract:

- model: exact historical Qwen3-8B artifact;
- thinking: ON;
- per-turn max generation: 4096;
- max input length: 36608;
- model context length: 40960;
- temperature: 0.7;
- top_p: 0.95;
- min_p: 0;
- top_k: -1;
- stop strings:
  - `</command>`
  - `</action>`
- same system/user prompt contract;
- same action parser;
- same tool/command execution semantics;
- same task instruction text;
- same verifier/reward semantics;
- same model-serving precision/config across both horizons.

The only scientific treatment variable is:

`max_turns ∈ {8,16}`

If any other effective generation/model/runtime setting differs between H8 and
H16, STOP and classify the comparison invalid.

---

## 6. Runtime failure policy

Do not conflate reward failure with infrastructure failure.

For target-model trajectories:

### Valid trajectory

Preserve without retry when:

- model output is produced;
- parser/runtime completes according to contract;
- verifier result is available or normal horizon termination occurs.

Reward 0 is valid data.

### Infrastructure-only retry

One fresh retry is allowed only for a clearly external infrastructure failure
that occurs before a usable target-model trajectory is sealed, such as:

- model server unavailable before generation;
- task instance cannot start for an infrastructure reason;
- transient process collision unrelated to model output.

The retry must use the same task/horizon/slot/seed.

Record both attempts.

If the retry also fails, STOP the experiment with:

`DEV_H8_H16_INFRA_BLOCKED`

Do not retry parser-invalid/model-generated bad actions merely to improve
reward.

---

## 7. Required trajectory evidence

For every sealed trajectory record:

- task_id;
- task_index;
- horizon;
- slot;
- effective_seed;
- exact model identity/hash;
- generation config hash;
- runtime/relay/bundle hashes;
- SIF/task/verifier hashes;
- raw assistant-output journal path/hash;
- turn count;
- final reward;
- termination reason;
- horizon_hit;
- done_before_horizon;
- unfinished_at_limit;
- final action type;
- success turn index when applicable;
- parser class/result per turn;
- parser-invalid turn count;
- command timeout count;
- lifecycle/runtime failure flags;
- generated tokens per turn and total;
- input/context token lengths where measurable;
- truncation indicators where measurable;
- wall-clock duration;
- GPU/model-server summary.

---

## 8. Predeclared analysis

Report per task and aggregate:

1. H8 successes /8;
2. H16 successes /8;
3. H8 total successes /80;
4. H16 total successes /80;
5. task bands:
   - floor = 0/8
   - mixed = 1..6/8
   - near-ceiling = 7..8/8
6. paired slot transitions:
   - 0→1
   - 1→0
   - both 0
   - both 1
7. horizon-hit fraction;
8. done-before-horizon fraction;
9. unfinished-at-limit fraction;
10. final-action distribution;
11. success-turn distribution;
12. fully parser-valid rollout fraction;
13. parser-invalid turn fraction;
14. command-timeout fraction;
15. lifecycle failures;
16. generated-token distribution;
17. context/input truncation fraction when measurable;
18. wall-clock/GPU cost.

### H16 mechanical health gates

- fully parser-valid rollout fraction >= 80%;
- parser-invalid turn fraction <= 20%;
- command-timeout turn fraction <= 5%;
- unexplained lifecycle failures = 0;
- if truncation is measurable, <=20% of H16 trajectories may show truncation
  for CLEAR-support status.

---

## 9. Diagnostic status

Emit exactly one:

### `DEV_H16_CLEAR_SUPPORT`

Require:

1. positive control 10/10;
2. H16 passes health gates;
3. at least one:
   - H16 total success improves by >=8/80 over H8; OR
   - H16 horizon-hit fraction decreases by >=15 percentage points and H16
     success is not worse than H8 by more than 2/80; OR
   - at least two H8 floor tasks (0/8) become non-floor at H16.

### `DEV_H16_DIRECTIONAL_SUPPORT`

Positive control and health pass, H16 meaningfully reduces horizon/completion
pressure, but CLEAR threshold is not met.

### `DEV_H8_SUFFICIENT`

Both horizons are healthy, and:

- H8 horizon-hit fraction <=10%;
- H16 total success gain <=3/80;
- fewer than two H8 floor tasks become non-floor at H16.

### `DEV_HORIZON_INCONCLUSIVE`

The paired experiment runs successfully, but none of the above interpretations
is justified.

### `DEV_H8_H16_INFRA_BLOCKED`

Infrastructure prevents a valid paired comparison.

---

## 10. Formal-pool isolation

During this entire task:

- blind primary Qwen trajectories = 0;
- blind alternate Qwen trajectories = 0;
- training-screen Qwen trajectories = 0.

Do not inspect Qwen difficulty on the 96 training-screen tasks.

Do not change any final Phase-A manifest.

---

## 11. Scientific counters

If positive control passes and Phase B executes fully:

- DEV target-model trajectories = 160;
- formal training-screen target-model trajectories = 0;
- blind target-model trajectories = 0;
- optimizer updates = 0;
- critic calls = 0;
- teacher forwards = 0;
- privileged guideline uses = 0;
- formal evaluation trajectories = 0.

---

## 12. Deliverables

Create/commit/push:

1. `docs/106_FORMAL_V23_DEV_H8_H16_RESULT.md`
2. `docs/evidence/formal_v23/dev_h8_h16/positive_control.json`
3. `docs/evidence/formal_v23/dev_h8_h16/rollouts.jsonl`
4. `docs/evidence/formal_v23/dev_h8_h16/summary.json`
5. model identity evidence;
6. frozen resolved generation config;
7. process/runtime preflight evidence;
8. deterministic analysis script/config if needed.

The result report must state:

- model identity gate status;
- positive-control status;
- exact trajectory count;
- H8/H16 metrics;
- diagnostic status;
- all counters;
- any remaining Supervisor decision.

Then STOP.

Do NOT begin formal training-screen difficulty screening.
