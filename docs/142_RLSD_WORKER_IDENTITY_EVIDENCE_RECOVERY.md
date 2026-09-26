# Monday N=36 — Worker-Side RLSD Identity Evidence Recovery

Date: 2026-09-26

Status: AUTHORIZED ENGINEERING REPAIR BEFORE ACCEPTING PURE_RLSD METHOD GATE

## 0. New evidence

A fresh PURE_RLSD SP2 DEV4 gate attempt completed:

- 16 / 16 rollouts;
- 106 target generation requests;
- reward1 / reward0 = 8 / 8;
- critic calls = 0;
- teacher forward reached;
- 32 teacher-logp evidence shards were written;
- 392 / 2048 token positions showed nontrivial finite reweighting;
- exactly one optimizer update completed.

The gate then failed because the trainer could not find the required returned
worker metric:

`terminal_rlsd/teacher_target_ids_equal_student`

This failure occurred AFTER the optimizer update.

The attempt therefore cannot be retroactively certified as PASS.

However, the evidence does NOT show a real token mismatch:

- the pre-worker metadata identity check passed;
- teacher batch construction used the original sampled response IDs;
- teacher forward and nontrivial RLSD reweighting completed;
- no token diff was persisted proving a mismatch.

Classification:

`METHOD_GATE_EVIDENCE_CONTRACT_INCOMPLETE`

not:

`TRUE_TOKEN_IDENTITY_MISMATCH`.

---

## 1. Root cause

The project patch contains worker-side identity checking/metrics, but the active
runtime path used by PURE_RLSD did not return the required identity metric.

The Monday experiment previously used the project custom policy worker only for
HINDSIGHT / HINDSIGHT_RLSD lifecycle handling. GRPO / PURE_RLSD could use the
default SkyRL policy-worker setup.

That creates both:

1. an evidence-transport gap;
2. an avoidable runtime-path difference between methods.

The repair therefore makes the project custom policy-worker path common to ALL
four trainable methods.

---

## 2. Authoritative repair

Code commit:

`74c5b8efc7eeeece122fd2c18af1e890f4907112`

Test commit:

`af69be5c3a8be6892baf26cfafc5e1e7a07e437e`

The common project policy worker now verifies, BEFORE calling the parent
training step:

1. metadata target IDs exactly equal sampled rollout `response_ids`;
2. the actual teacher tensor target suffix exactly equals sampled
   `response_ids`;
3. the actual student tensor response region exactly equals sampled
   `response_ids`.

On success it fsyncs an append-only event:

`teacher_student_identity_verified_pre_optimizer`

including per-row actual token IDs and rank/microbatch identity.

Only after that evidence is persisted does the worker call the parent
teacher/PPO path.

After the parent training step returns, the common worker returns explicit
status attestations:

- `terminal_rlsd/teacher_target_ids_equal_student = 1`
- `terminal_rlsd/teacher_tensor_target_ids_equal_student = 1`
- `terminal_rlsd/student_tensor_response_ids_equal_sampled = 1`
- `terminal_rlsd/identity_verified_pre_optimizer = 1`

The trainer gate now requires all four.

A real mismatch still fails before teacher/PPO/optimizer execution.

---

## 3. Scientific invariants

This repair must not change:

- Qwen3-8B identity;
- train36 / DEV4 / DEV6 identity;
- H8;
- sampling;
- rollout seeds;
- teacher guidelines;
- teacher target source;
- RLSD lambda/token clip;
- Hindsight transform;
- reward/parser/verifier;
- optimizer algorithm/LR;
- SP2/TP4 runtime profile;
- rollout or update budget.

It changes only:

- worker-path uniformity;
- pre-optimizer identity verification;
- evidence persistence / returned diagnostics.

---

## 4. Required model-free preflight

Before the next GPU gate:

1. use authoritative latest-main runtime files;
2. run:
   - `tests/test_monday_teacher_identity_metadata.py`
   - `tests/test_monday_worker_identity.py`
   - existing terminal-RLSD alignment/credit tests;
3. py_compile the Monday adapter;
4. verify the common `_setup_trainer` no longer falls back to the default
   worker for GRPO/PURE_RLSD;
5. verify worker evidence is written before the call to
   `super().training_step(...)`;
6. verify mismatch tests fail closed;
7. verify prompt isolation remains PASS.

If any fail:

`MONDAY_COMMON_WORKER_IDENTITY_PREFLIGHT_BLOCKED`

STOP.

---

## 5. Revalidate GRPO on the common worker path

Because the worker path is now common across all methods, the prior GRPO gate
PASS was obtained on the old default-worker setup.

Authorize exactly ONE fresh GRPO DEV4 one-update gate under:

- same DEV4;
- same exact Qwen3-8B;
- same SP2 / TP4 runtime profile;
- same H8;
- same rollout budget;
- same optimizer budget.

For GRPO:

- terminal RLSD remains disabled;
- no teacher forward;
- no critic call;
- exactly one optimizer update must complete.

This rerun validates that the new common worker path itself does not change the
GRPO scientific computation.

Do not merge with previous GRPO gate outcomes.

---

## 6. Fresh PURE_RLSD certification attempt

After common-worker GRPO PASS, authorize ONE fresh PURE_RLSD gate attempt.

The previous two failed PURE_RLSD attempts remain engineering evidence only:

- attempt 1: metadata handoff failed before teacher/optimizer;
- attempt 2: teacher + reweight + optimizer worked, but post-update worker
  identity evidence contract was incomplete.

The new certification attempt must use fresh rollouts and reinitialize from
exact Qwen3-8B.

PASS requires:

- 16 / 16 fresh rollouts;
- pre-optimizer worker identity evidence written for all dispatched
  microbatches/ranks;
- actual teacher tensor target IDs == sampled response IDs;
- actual student tensor response IDs == sampled response IDs;
- teacher forward reached;
- missing-oracle ratio = 0;
- critic calls = 0;
- nontrivial finite RLSD token reweighting;
- observation/non-action actor-credit mask zero;
- finite loss;
- exactly one optimizer update;
- all four returned identity attestations == 1.

If a real token/tensor mismatch occurs:

`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

STOP and preserve the exact differing token rows.

---

## 7. Finish remaining method gate

After PURE_RLSD PASS:

1. run HINDSIGHT on the same common-worker SP2 profile;
2. run HINDSIGHT_RLSD on the same profile;
3. hierarchical RLSD must satisfy the same pre-optimizer identity proof;
4. require one valid optimizer update per method.

Then record:

`MONDAY_PILOT_METHOD_GATE_PASS`

and immediately proceed to controlled train36 seed17 under Protocol 140.

---

## 8. Failed-attempt accounting

All failed attempts remain append-only engineering evidence.

Never:

- merge rollout objects across attempts;
- count a failed attempt as a successful gate;
- use failed-attempt rewards for method comparison;
- continue from weights updated by a failed gate attempt.

Every certification retry reinitializes from the exact base Qwen3-8B.
