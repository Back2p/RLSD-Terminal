# Task 13 — Turn-Credit Instrumentation and Estimator Design Report

Date: 2026-09-16  
Scope: provenance instrumentation, estimator mechanics, and one bounded real
Endless rollout smoke.  No new training was performed.

## Verdict

Overall: **PASS** for the Task 13 engineering/mechanism gate.

Decision: **`READY_FOR_TURN_CREDIT_PILOT`**.

This decision means that the mapping and estimator mechanics are auditable and
bounded enough to design a separately preregistered v2 pilot. It is not a
claim that turn credit improves success.

## What was added

- `src/terminal_rlsd/provenance.py` — dependency-free schema, constructor,
  serialization, teacher-target check, and invariant validator.
- `src/terminal_rlsd/turn_credit.py` — feature-flagged critic-free estimator
  with explicit baseline fallback and fail-closed missing-NLL behavior.
- `scripts/turn_credit_rollout_smoke.py` — project-side subclass of the pinned
  SkyRL generator that records per-step chat history/action/observation data,
  then performs one read-only Transformers forward for student action NLL.
- `docs/evidence/turn_credit/provenance_schema.json` and
  `provenance_example.json` — committed schema and example.
- `docs/evidence/turn_credit/real_smoke_summary.json` — compact committed
  summary; the bounded raw output remains only under the YWJ server tree.

The rollout adapter does not patch the SkyRL checkout and does not import the
trainer, teacher, or optimizer. The normal baseline path remains unchanged and
the estimator is disabled by default.

## Provenance contract

Each `TrajectoryProvenance` record carries:

`task_id`, `rollout_id`, `group_id`, seed, condition, terminal reward, raw
trajectory advantage, termination reason, flattened response IDs, `loss_mask`,
and ordered `TurnProvenance` records.

Each turn stores action and observation/template offsets, token IDs, action and
environment-action text where available, observation text, optional student /
teacher token log-probs, mean action NLL, and teacher-student delta summary.

The representation makes the following reconstruction explicit:

```text
flattened response = prefix/template span +
                     (action_turn_0 + observation/template_gap_0) +
                     ... +
                     (action_turn_K + observation/template_gap_K)
```

The gaps are retained for ordering but are non-credit-bearing. In other words,
the action spans are exactly the contiguous `loss_mask=1` runs; all observation
and template spans are `loss_mask=0`.

## Invariant and unit-test result

The server venv ran:

```text
13 passed in 12.12s
```

The tests cover action-mask ownership, non-action observation/template spans,
ordered non-overlap, flattened response round-trip, reward/advantage identity,
teacher/student target-ID equality, variable-length turns, exact JSON
serialization round-trip, one-turn behavior, homogeneous groups, explicit
baseline fallback, and fail-closed missing student NLL.

## Candidate A — hindsight/post-hoc critic design

This task does not train a critic. The proposed minimum interface is:

```text
estimate_hindsight_turn_credit(trajectory_provenance, outcome, critic_config)
    -> per-turn {q_hat, uncertainty, turn_advantage, valid, reason}
```

The critic input is the ordered task prompt, each environment observation,
student action text/tokens, subsequent observation, and final verifier outcome.
Hindsight information may be used after the trajectory is complete for credit
training, but must not be supplied to the student at rollout time. A first
implementation should use a frozen/small post-hoc critic or a separately
trained critic checkpoint, not a joint end-to-end formal run.

The critic should return one record per turn, including a calibrated or
normalized contribution estimate, uncertainty, and a deterministic validity
flag. A strict parser must reject missing turn indices, non-finite scores,
duplicate turns, and scores outside the configured range. On rejection, the
method falls back to the original trajectory advantage and emits an explicit
`critic_invalid_trajectory_advantage_fallback` diagnostic; it must never
silently fabricate token credit.

Expected cost is one extra post-hoc critic forward/generation pass per sampled
trajectory, with token cost proportional to the serialized trajectory context
and output of `K` turn records. A critic-generated explanation is optional and
should be disabled by default. If a trainable critic is used, its optimizer
updates and checkpoint are a separate engineering/evaluation budget from the
policy pilot.

## Candidate B — critic-free prototype

The implemented proxy uses per-turn action uncertainty only; it is not treated
as causal importance:

```text
u_t       = mean negative student log-probability over action tokens in turn t
z_t       = clip((u_t - mean_group(u)) / (std_group(u) + eps), -c, c)
A_turn_t  = A_episode * (1 + mix * z_t)
```

Configuration is `enabled=False` by default, with `mix=0.5` and
`criticality_clip=1.0` for the bounded prototype. Disabled mode explicitly
reports `feature_disabled_episode_advantage_broadcast`. Enabled mode fails
closed if any turn lacks finite student NLL. One-turn or homogeneous-uncertainty
groups receive zero residual. Homogeneous reward groups with raw GRPO
advantage zero therefore receive zero turn advantage, as required; NLL does
not invent an outcome signal.

The estimator returns a dictionary keyed by `(rollout_id, turn_index)` and a
diagnostic payload containing group normalization, clipping, finite-value, and
variation status. No observation token can receive a turn advantage through the
provenance API.

## Bounded real Endless smoke

The smoke used:

- pinned SkyRL/vLLM runtime already present under YWJ;
- Qwen3-8B tokenizer and model;
- two rollouts of newly designated non-formal task
  `task_000000_02c76919`;
- 2 GPUs (`CUDA_VISIBLE_DEVICES=0,1`);
- user-space Apptainer/fakeroot helper;
- no teacher forward and no optimizer update;
- no formal-v1 held-out task and no v2 held-out selection.

The real rollout produced 2 trajectories and 8 action turns, with 4 turns per
trajectory. Every provenance invariant passed. The final output IDs were
attached as the teacher-target field and matched exactly (the teacher itself
was not run). A read-only Transformers forward produced finite student action
log-probs. Mean turn NLL ranged from `0.2997` to `0.6410`, with within-group
criticality standard deviation `0.1302`.

Both rollouts succeeded, so the group-relative raw advantages were both zero.
The enabled estimator consequently returned zero turn advantages while still
showing nontrivial NLL criticality variation. This is the expected
homogeneous-group safety behavior, not a success claim or an estimator crash.

The raw server output is retained at:

`/mnt/data/ywj/rlsd_terminal_runtime08/logs/task13/turn_credit_smoke.json`

SHA256:

`5ad2cb56c2ace8c38cb3c2c4f9c4788d6433019acbe4c95fae48d3c69298c18b`

## Fresh v2 task-pool plan

The formal-v1 six training tasks and eight inspected held-out tasks are
historical and excluded from v2 model selection and primary evaluation. A
future v2 preregistration should:

1. sample a new official Endless candidate pool with a new recorded selection
   salt and source revision;
2. exclude every formal-v1 training and held-out task by exact task ID;
3. reserve fresh mixed-signal training candidates and a separate fresh held-out
   set before any v2 outcome is inspected;
4. use bounded repeated screening only on the training-candidate subset, with
   a predeclared success-rate interval and rollout count;
5. freeze task membership, schedule, seeds, estimator configuration, endpoint,
   and analysis before the first outcome-producing v2 run.

No new screening or v2 task selection was run in Task 13.

## Environment and safety record

- `YWJ_ROOT`: `/mnt/data/ywj`
- project code/runtime: `/mnt/data/ywj/rlsd_terminal_runtime08/project`
- Python: `/mnt/data/ywj/rlsd_terminal_runtime08/venv`
- model: `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B` (read-only)
- task: `/mnt/data/ywj/rlsd_terminal_runtime08/tasks/task_000000_02c76919`
- caches: `/mnt/data/ywj/rlsd_terminal_runtime08/cache/*`
- Ray/TMP: `/mnt/data/ywj/t13ray`, `/mnt/data/ywj/t13tmp`, and the runtime
  Apptainer temp/cache directories under YWJ
- GPUs: 0 and 1 for the bounded smoke; all were idle after cleanup
- project-started processes: bounded Ray/vLLM/Apptainer children only; all were
  cleaned up by the script or exact-PID recovery after failed startup
- no non-project process was killed, paused, or modified
- no system-wide configuration, package, daemon, shared cache, or other
  user's file was changed
- the only pre-existing unrelated process observed was preserved:
  `tmux aw_tb_20260901` (PID 1297595)
- the first smoke retry exposed two runtime-only issues (long Ray socket path,
  then missing user-space Apptainer library path); both were corrected through
  per-process YWJ environment variables. A later vLLM memory gate was handled
  by terminating only the exact Task 13 child processes and lowering the smoke
  runtime memory budget; no scientific protocol or training setting changed.

## Limitations

- The real smoke had homogeneous positive reward, so it cannot demonstrate
  nonzero outcome-conditioned turn advantages.
- No teacher forward or teacher delta was run in Task 13.
- Candidate A remains a design and validation contract, not an implemented
  critic checkpoint.
- The NLL proxy is uncertainty/criticality evidence, not causal contribution.
- No efficacy, learning-curve, or success improvement conclusion is made.
