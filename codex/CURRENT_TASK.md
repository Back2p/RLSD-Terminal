# CURRENT TASK — Deadline Autonomous Mode: Finish Remaining Gates and Seed17 N36

> Deadline execution policy:
> `docs/147_DEADLINE_AUTONOMOUS_EXECUTION_AND_CONTEXT_HEADROOM.md`
>
> Deadline policy commit:
> `4cc1b8e8b1655212f8576f2699406be75885be35`
>
> HINDSIGHT critic recovery:
> `docs/146_HINDSIGHT_CRITIC_VALIDITY_AND_BUDGET_RECOVERY.md`

## Priority override

There is no need to request Supervisor approval for ordinary engineering/runtime
repairs that stay inside Protocol 147.

Scientific invariants remain frozen.

Execution priority is:

1. HINDSIGHT gate
2. HINDSIGHT_RLSD gate
3. complete seed17 N36 four-arm training
4. final exports + compact comparison
5. DEV6 if time remains

Do not spend the remaining deadline window on Batch3, blind, extra seeds,
Terminal-Bench, or cosmetic evidence work before the complete seed17 quartet.

## Current state

PASS:

- GRPO method gate
- PURE_RLSD method gate

NOT CERTIFIED:

- HINDSIGHT
- HINDSIGHT_RLSD

Latest HINDSIGHT attempt had:

- 16/16 fresh rollouts
- 16 critic trajectory calls
- only 1/16 critic outputs parse-valid
- 15/16 fallback after JSON parse failures
- one finite optimizer update

Do not accept that attempt as HINDSIGHT PASS.

Read-only attribution commit:

`bbfdcc36d69db2cb951af4a9e8843221c1fb7a7a`

shows:

- only valid critic trajectory had 3 turns
- all 15 invalid trajectories had 5-8 turns
- historical request budget was <=128 output tokens
- raw critic response/generated-token-count/finish-reason were not persisted
- truncation is a strong engineering hypothesis but not historically proven

This uncertainty does not require retaining the inadequate 128-token cap.

## A. Apply generous critic capacity now

For BOTH HINDSIGHT and HINDSIGHT_RLSD critic paths, use:

- critic max input length = 8192
- critic max generated length = 1024
- per-request max_tokens = 1024 for all 1-8 turn trajectories
- temperature = 0
- top_p = 1.0
- top_k = -1
- min_p = 0.0
- strict guided JSON schema unchanged
- prompt/parser/credit transform unchanged

Before launch:

1. read exact local Qwen3-8B model config;
2. verify supported context >=9216;
3. if an actual critic prompt exceeds 8192 input tokens, increase input
   capacity further up to supported_context - 1024;
4. never truncate critic prompt or JSON output silently.

Do not optimize token capacity downward for speed.

## B. Persist critic evidence

For every critic trajectory persist before parse:

- task_id / rollout_id
- turn_count
- raw response
- raw response SHA256 and byte length
- generated token count
- request max_tokens
- finish/stop reason
- schema identity

Then persist parse validity/error and expected/actual record counts.

## C. Preflight and fresh HINDSIGHT gate

Run model-free parser/budget/context preflight.

Require marker:

`HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS`

Then run a fresh HINDSIGHT DEV4 gate.

PASS requires:

- 16/16 fresh rollouts
- 16/16 critic parse-valid
- zero fallback
- valid one-record-per-turn coverage
- nontrivial turn variation
- finite policy loss
- exactly one optimizer update
- teacher forwards = 0

If an ENGINEERING failure occurs, repair autonomously under Protocol 147 and
retry with a fresh attempt directory.

Only hard-stop on a true scientific invariant failure.

## D. HINDSIGHT_RLSD immediately after HINDSIGHT PASS

Use the same critic headroom and runtime.

Require:

- 16/16 critic parse-valid
- zero fallback
- RLSD token identity
- actor-loss-mask proof
- teacher forward
- nontrivial token reweighting
- A_turn sign source
- finite policy loss
- exactly one optimizer update

Repair runtime/evidence engineering autonomously if needed.

## E. Immediately run seed17 N36 quartet

Once all four gates PASS:

Do not wait for Supervisor.

Run:

1. GRPO
2. PURE_RLSD
3. HINDSIGHT
4. HINDSIGHT_RLSD

Each arm:

- exact Qwen3-8B fresh initialization
- same train36
- seed17
- H8
- 4 tasks/update
- 4 rollouts/task
- 9 updates
- 144 trajectories

No outcome-based stopping/reordering.

If a training run has an infrastructure failure after a validated checkpoint,
resume from the latest validated checkpoint after verifying exact config,
optimizer/scheduler, data schedule, and method identity.

Do not restart a valid multi-hour run unnecessarily.

## F. Monday result package

After the four-arm quartet:

- validate final exports
- seal compact metrics
- produce per-method training curves
- produce one controlled comparison table
- report mechanism diagnostics
- report wall time / peak GPU / disk

Then, if time remains, run frozen DEV6 evaluation.

Label:

`PRELIMINARY SINGLE-SEED DEADLINE PILOT`

Explicit limitations:

- seed17 only
- diversity gate 4/6 native families
- no blind yet
- no significance claim

## Hard STOP only for scientific blockers

Stop for:

- wrong/unavailable Qwen3-8B
- changed train36/DEV identity
- reward/verifier change
- method formula/coefficient change
- teacher source change
- true RLSD token identity failure
- true actor-mask leakage
- critic still semantically invalid with generous context/output headroom
- HINDSIGHT_RLSD mechanism cannot jointly validate turn + token credit
- corrupted checkpoint/data order
- storage <1.1TB and cannot be safely restored

Do NOT stop merely for:

- temporary Ray/vLLM teardown issues
- temp path/port/socket problems
- missing evidence fields that can be instrumented
- recoverable FSDP/runtime memory issues
- context capacity that can be safely increased
- pre-model infrastructure failures
- warnings with otherwise valid scientific state
