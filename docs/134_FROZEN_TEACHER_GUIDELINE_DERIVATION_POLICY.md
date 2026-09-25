# Formal v2.3 — Frozen Teacher-Only Guideline Derivation Policy

Date: 2026-09-26

Status: FROZEN BEFORE ANY MONDAY-PILOT MODEL CALL / TEACHER FORWARD / OPTIMIZER UPDATE

## 0. Decision

Use each task's already-frozen and model-free-validated:

`solution/solve.sh`

as the sole privileged teacher-guideline source.

This rule applies immediately to:

- all 36 frozen Monday pilot training tasks;
- all 4 frozen DEV method-gate tasks.

The same generic derivation rule is intended to remain the default for later
formal train tasks as well, so pilot outcomes cannot motivate a different
teacher-guideline construction.

Do NOT create human-authored task-specific guidelines.

Do NOT use an LLM to summarize or rewrite reference solutions.

Do NOT reuse the six legacy unrelated oracle guidelines.

---

## 1. Scientific rationale

Protocol 123 already requires PURE_RLSD and HINDSIGHT_RLSD to score the exact
sampled student response token IDs under privileged solution guidance.

The missing detail was how privileged solution guidance is constructed for new
tasks.

The chosen rule is deliberately mechanical and outcome-independent:

`frozen verified solution/solve.sh bytes -> UTF-8 text -> teacher-only guideline`

It introduces no task-by-task human judgment and is frozen while:

- target-model calls = 0;
- teacher forwards = 0;
- optimizer updates = 0;
- DEV evaluation trajectories = 0.

Therefore this is a pre-training protocol completion, not an outcome-driven
method change.

---

## 2. Exact deterministic derivation

For every frozen task:

1. Resolve exactly:
   `<frozen_source_path>/solution/solve.sh`
2. Require the file to exist inside the already-frozen source tree.
3. Read raw bytes.
4. Compute:
   `solution_raw_sha256 = SHA256(raw_bytes)`
5. Decode with:
   `raw_bytes.decode("utf-8", errors="strict")`
6. Define:
   `oracle_guideline = decoded_text.strip()`
7. No other transformation is permitted:
   - no summarization;
   - no comment insertion;
   - no shell parsing;
   - no command extraction;
   - no newline rewriting beyond the existing Python `.strip()` behavior;
   - no variable interpolation;
   - no normalization by an LLM or human.
8. Compute:
   `oracle_guideline_sha256 = SHA256(oracle_guideline.encode("utf-8"))`

The manifest field `oracle_guideline` contains this exact effective string.

If decode fails, file is empty after strip, or source identity is ambiguous:

`TEACHER_GUIDELINE_DERIVATION_BLOCKED`

STOP. No fallback.

---

## 3. Runtime teacher prefix

Do NOT duplicate a natural-language prefix in the manifest.

The project implementation already freezes:

`ORACLE_GUIDELINE_PREFIX = "Privileged terminal solution guideline:\n"`

in:

`src/terminal_rlsd/alignment.py`

At manifest-freeze time:

- record the Git commit;
- record raw SHA256 of `alignment.py`;
- record the literal prefix;
- record SHA256 of the prefix bytes.

For each task also compute:

`teacher_message_sha256 = SHA256((ORACLE_GUIDELINE_PREFIX + oracle_guideline).encode("utf-8"))`

This binds both the source solution and the exact privileged teacher message.

---

## 4. Required guideline manifest

Create one immutable JSON/JSONL manifest covering exactly 40 unique tasks:

- train36 = 36;
- DEV4 = 4.

Each record must contain at minimum:

- task_id;
- role: `TRAIN36` or `DEV4_METHOD_GATE`;
- frozen source path / source-relative identity;
- frozen source-tree SHA256;
- solution relative path = `solution/solve.sh`;
- solution byte count;
- solution_raw_sha256;
- derivation policy version;
- oracle_guideline;
- oracle_guideline_sha256;
- teacher_message_sha256;
- teacher_only = true;
- student_prompt_inclusion = false;
- reference_solution_validation provenance/hash;
- no_student_rollout_used = true;
- no_reward_used = true.

Top-level manifest records:

- schema/status;
- derivation-policy document/commit;
- alignment.py SHA256;
- ORACLE_GUIDELINE_PREFIX + SHA256;
- coverage train = 36/36;
- coverage DEV4 = 4/4;
- duplicate task count = 0;
- model_calls_before_freeze = 0;
- teacher_forwards_before_freeze = 0;
- optimizer_updates_before_freeze = 0;
- canonical manifest SHA256.

Status after verification:

`MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL`

---

## 5. Reference-solution validity binding

A task may enter the guideline manifest only if its exact frozen
`solution/solve.sh` identity is linked to existing model-free positive-control
/reference-solution validation evidence.

For every task, record that evidence identity.

If existing evidence is unavailable or does not bind the exact source-tree /
solution identity, it is permitted to rerun ONLY the model-free reference
solution + verifier validation before any model call.

That validation must:

- use the frozen task/source/SIF;
- make zero Qwen calls;
- make zero teacher forwards;
- make zero optimizer updates;
- not alter the solution.

Do not infer validity merely because a file is named `solve.sh`.

---

## 6. Strict teacher-only isolation

Guidelines are privileged input for the RLSD teacher path only.

Use the existing sidecar/metadata mechanism:

`extra_info["oracle_guideline"]`

The guideline MUST NOT be concatenated into or otherwise exposed through:

- student system prompt;
- student user prompt;
- environment observation;
- tool output;
- verifier output supplied to the student.

Require a deterministic leakage test before the method gate:

For an identical task/seed/sample setup, the serialized student generator
prompt/token IDs must be identical with the teacher sidecar attached versus
with it absent.

Only teacher construction may differ.

---

## 7. Arm-specific use

### BASE
- no teacher;
- no guideline consumption.

### GRPO
- no teacher forward;
- guideline may exist in metadata but must be ignored by the student/trainer
  path.

### PURE_RLSD
- consume this frozen guideline;
- exact sampled student response token IDs remain the teacher scoring targets.

### HINDSIGHT
- no RLSD teacher;
- no guideline consumption in student policy loss.

### HINDSIGHT_RLSD
- consume the exact same frozen guideline as PURE_RLSD;
- exact sampled student response token IDs remain the teacher scoring targets.

No arm receives task-specific manual guidance.

---

## 8. Context / token-length preflight

Before the one-update method gate:

- tokenize every frozen DEV4 teacher prefix/guideline combination;
- record lengths;
- verify the active teacher sequence construction can stay within the frozen
  Qwen context contract for the actual method-gate samples.

For train36, record static guideline token lengths before training and enforce
the normal runtime sequence-length gate on sampled responses.

Do not truncate a solution/guideline silently.

If the exact frozen guideline causes an unavoidable context overflow:

`TEACHER_GUIDELINE_CONTEXT_BLOCKED`

STOP and report. Do not summarize or shorten ad hoc.

---

## 9. Adapter gate after guideline freeze

After the 40/40 guideline manifest is committed and reverse-verified:

1. implement/apply the SkyRL adapter against the pinned active checkout
   `fc591709e31e215c0147db748cb03208bb1c9e8b`;
2. preserve exact base SkyRL identity plus project patch identity;
3. support all four trainable arms;
4. run the already-required one-update DEV4 method gate;
5. prove:
   - GRPO: trajectory credit only;
   - PURE_RLSD: no Hindsight, nontrivial teacher token reweighting;
   - HINDSIGHT: turn redistribution, no teacher token refinement;
   - HINDSIGHT_RLSD: turn redistribution + token refinement;
   - observations/non-action positions remain zero actor credit;
   - student prompts contain no oracle material.

Only after this passes may seed17 N=36 pilot training start.

---

## 10. Evidence / reporting

The Monday report must describe the teacher source as:

"Privileged teacher context was deterministically derived from each task's
frozen, model-free-validated reference solution script; the raw script was
teacher-only and never exposed to the student policy prompt."

Because this teacher has access to a reference solution, pilot results are
privileged-teacher distillation results and should be interpreted accordingly.
