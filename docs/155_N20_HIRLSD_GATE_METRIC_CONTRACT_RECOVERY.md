# N20 HINDSIGHT_RLSD Gate Metric-Contract Recovery

Date: 2026-09-28 (Asia/Shanghai)

Status: confirmed instrumentation/gate key mismatch; narrowly repaired and
covered by model-free regression tests. This does not retroactively pass any
failed run.

## Frozen protocol and current N20 status

The N20 task/seed manifest and report-evaluation manifest remain unchanged.
The latter is frozen at SHA256
"c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864"
before N20 model calls. The current report-eval is explicitly preliminary and
in-pool.

Completed canonical N20 report conditions:

| Condition | Training | Endpoint evaluation | Result |
|---|---:|---:|---:|
| BASE Qwen3-8B | 0 updates | 40/40 | 22/40 success (0.55) |
| GRPO seed17 | 5 updates, 80/80 rollouts | 40/40 | 25/40 success (0.625) |

BASE recorded 270 generation-request attempts; its evaluation had zero
optimizer updates, critic calls, and teacher forwards. GRPO training recorded
528 target-model generation-request attempts. Its endpoint evaluation recorded
243 requests and zero optimizer updates, critic calls, or teacher forwards.
These are preliminary same-pool endpoint results, not held-out or blind
generalization.

## Attempt04 failure and retained evidence

Attempt04 was a fresh 16-rollout HINDSIGHT_RLSD engineering gate attempt. It
recorded 119 target-model generation-request attempts, 16/16 reward rollouts
(5 successes), three batched critic requests with 16/16 parse-valid outputs,
32/32 teacher/student identity attestations, and 32/32 actor-loss-mask
attestations. All 8/8 policy microbatches completed and the returned policy
update count was exactly one. The run then raised the post-update gate error:

    HINDSIGHT_RLSD gate has no nontrivial A_turn-signed token advantage variation

No checkpoint/export from this failed attempt is eligible for continuation or
evaluation. Preserve the attempt and its runner log at:

    /mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runs/seed17/hindsight_rlsd_n20_report_first_attempt04_20260928

The frozen prelaunch record SHA256 is
"abbdddc6eb9248112a8ac4609202035768e6abc59e5ad8c5dbb18449e9d56121".

## Root cause: confirmed result-key mismatch

The pinned worker calls build_terminal_rlsd_advantages(), whose returned
metric is named nontrivial_token_advantage_variation. The worker prefixes
each returned metric with terminal_rlsd/, so the actual key is:

    terminal_rlsd/nontrivial_token_advantage_variation

The trainer gate instead queried the nonexistent
terminal_rlsd/nontrivial_token_variation. The worker does not emit
terminal_rlsd/sign_source_A_turn; the same training batch records the source
as turn_credit_diagnostics["token_sign_source"] == "A_turn".

Attempt04's persisted token-level evidence independently supports that the
transform itself occurred: 444/2048 recorded token positions had clipped
weights different from 1; all 444 had nonzero turn advantage; the recorded
transformed advantages match
A_turn * (0.5 + 0.5 * clipped_weight) at 2048/2048 positions, with maximum
absolute error approximately 1.8e-7. This is run-level mechanism evidence,
not a method-gate pass or capability result.

## Narrow repair and regression contract

The gate now reads only the worker's actual metric key and the batch's actual
driver diagnostic. It remains fail-closed:

- metric must exist, be numeric, finite, and strictly greater than zero;
- token_sign_source must equal A_turn;
- a missing metric, zero/non-finite metric, stale alias, or missing/wrong
  sign-source diagnostic is rejected.

No formula, reward, threshold, model, task, seed, SP/TP, rollout budget, or
optimizer semantics changed. Model-free regression tests cover the positive
worker/driver contract and the missing, stale, zero, non-finite, and wrong
provenance cases.

A full HINDSIGHT_RLSD training run may proceed only after the exact repaired
script and regression test hashes are recorded in the immutable runtime
overlay. It must start from pristine Qwen3-8B with the frozen N20 task/seed
schedule; do not load attempt03/attempt04 weights or merge their rollouts.
Use the prescribed 5 updates / 80 rollouts. The existing in-training gate
runs on the actual batch result. On successful completion, preserve the
canonical final checkpoint/export and evaluate it on the same frozen 40
trajectories. Then continue the prescribed HINDSIGHT and PURE_RLSD ablations.

Batch3 remains deferred. DEV6, blind evaluation, and Terminal-Bench remain
unrun until the current report-first N20 requirements say otherwise. Every
N20 comparison must be labeled preliminary and in-pool.


## Verified runtime overlay (2026-09-28)

The repaired script and stdlib-only regression test were copied from the verified
GitHub main contents into the new isolated server overlay:

    /mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/n20_gatefix_820fc71

SHA256 on both local staging and server:

- scripts/turn_credit_pilot_train.py: b795c2187cc48958e2838466a1b2db48f8a0d98e76569c1d2a5cbf3d6c6578ea
- tests/test_monday_hirl_sld_gate_metric_contract.py: 94b9d28789c3f70283beb50f7a35e90bbaae0cae29eb9fb8fcefcb2a6a553736

The four standard-library unittest cases ran directly under the server's frozen
Python 3.10.12 environment and passed. Pytest is not installed in that host
venv, so the regression is intentionally runnable without adding dependencies.
This preflight made no model call and no optimizer update. It verifies the
metric contract only; HINDSIGHT_RLSD remains un-certified until a fresh complete
N20 training run and same-manifest endpoint evaluation complete.
