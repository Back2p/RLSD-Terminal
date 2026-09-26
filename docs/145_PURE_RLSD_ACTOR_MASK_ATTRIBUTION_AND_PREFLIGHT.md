# PURE_RLSD Actor-Mask Attribution and Model-Free Preflight

Date: 2026-09-26

Status: `PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS`; one conditional fresh
DEV4 certification remains authorized by Protocol 144 after this evidence is
committed and reverse-verified.

## Scope and classification

This record closes the read-only attribution and CPU-only evidence-preflight
steps required by
[`docs/144_PURE_RLSD_ACTOR_MASK_EVIDENCE_RECOVERY.md`](144_PURE_RLSD_ACTOR_MASK_EVIDENCE_RECOVERY.md).
It does not claim that the earlier failed run's actor mask was true or false,
and it does not retroactively classify that run as a method-gate pass.

The observed failure was a missing status field reported by the trainer gate:

`RLSD observation/non-action positions did not remain zero-credit`

The active pinned SkyRL worker path did not produce
`terminal_rlsd/observation_actor_loss_mask_zero`; the Monday adapter attempted
to read it from the returned status. The field was therefore absent at the
source, not evidence of a measured false value. No durable metric value or
actual per-position mask snapshot from that failed attempt is available to
distinguish its numerical mask state. The appropriate attribution is
**metric not produced in the active parent worker path (Protocol 144 branch A); prior-run mask value remains unknown**.

This is an evidence/status-plumbing failure, not proof of algorithm failure,
mask leakage, or successful exclusion.

## Read-only source evidence

The exact SkyRL tree used by the failed certification runtime was inspected at:

`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train`

SHA256 values:

| Runtime source | SHA256 |
| --- | --- |
| `skyrl_train/workers/worker.py` | `5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477` |
| `skyrl_train/workers/worker_utils.py` | `d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce` |
| `skyrl_train/training_batch.py` | `c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53` |
| `skyrl_train/dataset/replay_buffer.py` | `1439f92c0f9a72dc5c134f54d47f705f674cc4d4a085525823398d2226e9a178` |
| `PolicyLoss.forward` extracted source | `57a6da4bd3f704e7714be621c24450a14b28bcc5bfe561b4fb5fec10ef2b7281` |
| pre-repair runtime-overlay adapter | `423d871c3c49ed17b288073595c6811d3e1b7beca5bd6d234c5cff45a4f645c6` |

Read-only path inspection established:

- `PolicyWorkerBase.training_step` assigns `loss_mask = experience.loss_mask`
  (source line 772) and passes that same variable to the actor loss call
  (source line 848).
- `PolicyLoss.forward` uses the supplied loss mask in its final masked
  reduction (source lines 396 and 399).
- `BatchIterator.batch_to_experience` maps batch `loss_mask` to
  `Experience.loss_mask`, maps `response_mask` to `Experience.action_mask`,
  and retains metadata. The training-batch path row-slices `turn_metadata`.
- The active parent worker does not set
  `terminal_rlsd/observation_actor_loss_mask_zero`. The adapter's
  `result.get(...)` is a consumer, not a producer. No actual false metric was
  found in the failed run's durable evidence.

The preceding PURE_RLSD attempt remains an engineering failure: 16/16
rollouts, 98 generation requests, reward 8/16, teacher forward and one policy
optimizer update occurred, with zero critic calls; the missing actor-mask
evidence gate failed. Its rollouts and weights are not reused.

## Evidence-only repair

The common project worker now checks each RLSD `Experience` before calling the
parent training step. It verifies shape, finite/binary masks, row identities,
response-mask alignment to the same rollout's response IDs, and exact match
between the worker's loss mask and row-aligned rollout-provenance loss mask.
Observation/non-action positions are defined from response positions excluded
by that independent rollout-provenance mask. The worker records response,
action-loss, observation/non-action, non-response-nonzero, and
observation-nonzero counts, max absolute loss-mask value on observations,
per-row mask hashes, and offending indices. It fsyncs
`actor_loss_mask_verified_pre_optimizer` before parent policy training; a
failed check fsyncs a failure event and raises before parent training. The
helper does not mutate either mask. Status fields are returned only after the
attestation succeeds.

This changes evidence production and propagation only. It does not change the
model, prompt, responses, guidelines, loss masks, advantages, credit formula,
SP2/TP4/H8 profile, optimizer, or rollout budget.

## CPU-only preflight result

The preflight ran on `lh4090-node031` against the exact failed-attempt SkyRL
tree and temporary project staging; it did not import Ray, call a model, or
use a GPU. Result:

`PURE_RLSD_ACTOR_MASK_EVIDENCE_PREFLIGHT_PASS`

- `cpu_only=true`, `ray_imported=false`, `model_calls=0`,
  `optimizer_updates=0`.
- All eight source-path assertions passed: Experience fields; batch-to-
  Experience mask/metadata mappings; row slicing of `turn_metadata`;
  `PolicyWorkerBase` reads and passes the same `loss_mask`; and final
  `PolicyLoss` reduction uses it.
- Positive synthetic multi-turn fixture passed without mask mutation:
  response tokens 7, action-loss tokens 3, observation/non-action tokens 4,
  observation/non-response enabled-mask counts 0, max absolute observation
  loss-mask value 0.0.
- Negative injected observation and non-response entries both failed closed:
  each offending count 1 and max absolute observation value 1.0.
- Non-binary rollout-provenance mask failed closed.
- The pre-optimizer event ordering, fsync path, status-after-attestation
  ordering, required trainer gate fields, and
  `outside_action_advantages_unchanged == True` checks passed.

Exact project files tested:

| File | SHA256 |
| --- | --- |
| `scripts/turn_credit_pilot_train.py` | `4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855` |
| `scripts/preflight_monday_actor_mask_evidence.py` | `d550709fe141a8fd7d2b8e8c383d1ce1fb95e7a793bda3444b48845efa53b4d7` |
| `tests/test_monday_actor_mask_evidence.py` | `834b62c7a77737bd80148a38059280e48670f35e42ba304dc2c389a0a8f53b51` |

The captured one-line remote JSON result is retained in the CPU preflight
staging directory at
`/tmp/formal-v23-actor-mask-preflight.c3Fw2c/preflight.out`; its SHA256 is
`d210dec4baf2cf1f75d0830e238fda3e476b89da4ceece24e9e56cd77b9561cd`.

The standalone remote preflight completed with exit code 0. A local
`pytest` invocation was unavailable because the local interpreter did not
have pytest installed; the standalone CPU preflight includes and passed the
synthetic positive/negative checks. This limitation does not substitute for
the future fresh runtime certification.

## Next authorized action and hard boundary

Protocol 144 authorizes exactly one fresh PURE_RLSD DEV4 certification because
the prior failure was missing evidence (not a measured false mask) and this
preflight passed. Before it starts, this report and its implementation/tests
must be committed, pushed, and reverse-verified from GitHub main with matching
hashes.

That one run must reinitialize exact Qwen3-8B, use the frozen DEV4/guidelines
and same SP2/TP4/H8 runtime, generate 16 entirely fresh rollouts, and target
exactly one optimizer update. No old rollout or checkpoint may be reused. If
the fresh run shows a real nonzero observation/non-response actor-loss mask,
stop as `PURE_RLSD_TRUE_ACTOR_MASK_BLOCKED`; if the evidence is still absent,
stop as `PURE_RLSD_ACTOR_MASK_EVIDENCE_RETRY_EXHAUSTED`. Do not retry PURE_RLSD
again. Only a complete gate PASS allows continuation to HINDSIGHT,
HINDSIGHT_RLSD, the four-arm gate, and the previously authorized seed17
train36 quartet.

At preflight completion, available disk was 1.4 TB, above the 1.1 TB guard;
all eight GPUs reported 0 MiB allocated. The unrelated legacy AgentWorld
tmux process was observed and left untouched. No Monday model, training, or
evaluation process was active during this snapshot.
