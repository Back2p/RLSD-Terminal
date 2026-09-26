# Deadline Autonomous Execution — Monday N36 Controlled Pilot

Date: 2026-09-27
Working report deadline: 2026-09-28 08:00 UTC+8

Status: EXECUTION PRIORITY OVERRIDE FOR ENGINEERING/RUNTIME HANDLING

This protocol does NOT replace the scientific definitions of Protocols 123,
133, 140, 142, 144, or 146. It replaces the overly conservative
stop-and-request-supervisor behavior for runtime/evidence engineering.

## 0. Objective for the remaining deadline window

Primary deliverable before the report deadline:

1. certify HINDSIGHT mechanism gate;
2. certify HINDSIGHT_RLSD mechanism gate;
3. complete the full seed17 N=36 quartet:
   - GRPO
   - PURE_RLSD
   - HINDSIGHT
   - HINDSIGHT_RLSD
4. preserve/export each final checkpoint and compact metrics;
5. produce the controlled-comparison result table/plots.

DEV6 evaluation is next priority after the complete quartet.

Batch-3, blind evaluation, additional seeds, and Terminal-Bench are deferred
until after the Monday result pack.

A complete four-arm seed17 training comparison is higher priority than DEV6.

## 1. Critic context/output policy: headroom first

The previous HINDSIGHT critic runtime was too conservatively capped:

- output request <=128 tokens;
- 15/16 5-8-turn outputs failed JSON parsing;
- the only valid trajectory had 3 turns.

The exact historical failure cannot be proven as truncation because raw output,
generated-token count, and finish reason were not persisted. This uncertainty
does NOT require preserving the inadequate 128-token cap.

For all new HINDSIGHT and HINDSIGHT_RLSD critic calls, freeze:

- critic max input length = 8192 tokens;
- critic max generated length = 1024 tokens;
- per-request max_tokens = 1024 for every 1-8-turn critic request;
- temperature = 0;
- top_p = 1.0;
- top_k = -1;
- min_p = 0.0;
- strict JSON guided decoding unchanged;
- critic prompt unchanged;
- parser unchanged;
- turn-credit transform unchanged.

Before creating the critic engine, read the exact local Qwen3-8B model config
and verify the supported context is >= 9216 tokens.

If the model supports more context but vLLM requires a different explicit
max-model-len, use a value >=9216 with reasonable runtime headroom.

If an actual frozen critic prompt exceeds 8192 input tokens, the executor is
AUTHORIZED to raise critic max input length further, up to the exact supported
model context minus 1024 output tokens. This is an engineering capacity change
and does NOT require Supervisor approval.

Never truncate the critic prompt or critic JSON output silently.

The purpose of these limits is capacity, not regularization. Do not optimize
them downward for speed.

## 2. Student-policy token settings remain scientific

Do not casually change student rollout semantics.

Keep the frozen student:

- exact Qwen3-8B;
- H8;
- existing student generation max token budget;
- sampling settings;
- prompt/chat template;
- task pool;
- reward/parser/verifier.

If the student path hits a context-window ENGINEERING error, the executor may
increase only the student max-input/context capacity up to the supported model
context, without changing generated-token budget, H8, prompt content, or
sampling semantics.

No Supervisor round-trip is needed for pure context-capacity increases.

## 3. Required critic evidence

For every critic trajectory persist BEFORE parse:

- task_id / rollout_id;
- turn_count;
- raw critic response;
- raw_response_sha256;
- raw byte length;
- actual generated token count;
- request max_tokens;
- finish/stop reason;
- guided-decoding/schema identity.

After parse persist:

- parse_valid;
- parse_error if any;
- number of parsed records;
- expected turn count.

Aggregate by run:

- attempted trajectories;
- valid trajectories;
- fallback trajectories;
- finish-reason counts;
- generated-token min/mean/max;
- validity by turn_count.

## 4. Mechanism gate remains strict

The engineering policy is relaxed; the scientific gate is not.

For DEV4 method certification:

### HINDSIGHT

Require:

- 16/16 fresh rollouts;
- 16/16 critic trajectories parse valid;
- fallback = 0;
- one valid record per environment turn;
- nontrivial turn variation = true;
- finite policy loss;
- exactly one optimizer update;
- teacher forwards = 0.

### HINDSIGHT_RLSD

Require the same 16/16 critic validity plus:

- RLSD teacher/student token identity;
- actor-loss-mask proof;
- teacher forward;
- nontrivial token reweighting;
- A_turn sign source;
- finite policy loss;
- exactly one optimizer update.

Do not lower these mechanism gates after observing the run.

## 5. Autonomous engineering-repair authority

From this point until the Monday report pack is produced, Codex is authorized
to diagnose, implement, test, and retry ENGINEERING-ONLY failures without
waiting for Supervisor approval, provided all scientific invariants remain
unchanged.

Authorized examples:

- increase critic input/context/output capacity;
- Ray temporary-path fixes;
- vLLM teardown/recreate fixes;
- evidence/status plumbing;
- tokenizer serialization fixes;
- row-aligned metadata transport;
- FSDP CPU offload / gradient checkpointing already established;
- PYTORCH_CUDA_ALLOC_CONF;
- clean stale Ray/vLLM processes;
- port/socket/temp-dir changes;
- checkpoint/export/loadability plumbing;
- logging/accounting fixes;
- retry after pre-model infrastructure failure;
- retry after a clearly diagnosed engineering failure.

For each engineering repair:

1. preserve old attempt evidence;
2. make the minimal repair;
3. model-free/prelaunch test when possible;
4. use a new attempt directory;
5. record diff/config/hash;
6. continue.

Do NOT stop merely because an engineering metric was missing if the metric can
be instrumented without changing the method.

## 6. What still requires a hard STOP

Stop and require human review only if one of these occurs:

- exact Qwen3-8B identity cannot be used;
- frozen train36 / DEV split identity changes;
- reward/verifier semantics change;
- method formula/coefficient would need to change;
- teacher guideline/source changes;
- RLSD identity actually fails with row-aligned data;
- observation/non-action actor-loss mask is actually nonzero;
- HINDSIGHT critic remains semantically invalid after adequate context/output
  capacity and a verified guided-decoding path;
- HINDSIGHT_RLSD cannot produce both valid turn credit and RLSD token credit;
- unrecoverable model/checkpoint corruption;
- storage falls below the 1.1 TB guard and cannot be restored safely;
- a proposed repair would use blind/Terminal-Bench feedback.

Warnings, teardown exceptions after successful completion, large-looking KL,
or missing optional diagnostics are not automatic hard stops unless they
invalidate one of the scientific invariants above.

## 7. Retry policy under the deadline

Pre-model infrastructure failures do not consume a scientific attempt.

For post-rollout engineering failures:

- preserve the attempt;
- fix the identified engineering cause;
- run a fresh gate;
- up to TWO additional engineering recovery attempts per remaining method are
  authorized without Supervisor approval.

If both additional attempts fail for different engineering causes but none
show a scientific-invariant violation, Codex may perform one final
runtime-only repair/retry if it can reasonably finish before the deadline.

Do not repeatedly retry an unchanged failure.

## 8. After all method gates PASS

Do not wait for Supervisor.

Immediately start seed17 N=36 controlled training.

Frozen training design:

- same 36 tasks;
- same seed17;
- same base Qwen3-8B initialization per arm;
- 4 tasks/update;
- 4 rollouts/task;
- 9 updates/method;
- 144 trajectories/method;
- fixed arm order:
  GRPO -> PURE_RLSD -> HINDSIGHT -> HINDSIGHT_RLSD.

No method may receive a smaller/larger scientific training budget.

## 9. Training failure recovery

During seed17 training, if an infrastructure/runtime failure occurs after a
validated checkpoint:

- preserve logs;
- verify checkpoint/config/task/schedule identity;
- verify optimizer/scheduler/loadability;
- resume from the latest validated checkpoint rather than restarting the whole
  arm.

This is preferred under the deadline.

Do NOT resume from a checkpoint if the failure implies corrupted weights,
incorrect data order, wrong method, or a scientific-invariant violation.

No outcome-based early stopping.

## 10. Deadline priority order

From highest to lowest:

1. all four method gates scientifically valid;
2. complete four-arm seed17 N36 training;
3. validate four final exports + compact metrics;
4. controlled training comparison plots/table;
5. DEV6 evaluation;
6. extra diagnostics/polish;
7. any extra seed;
8. Batch3 / blind / Terminal-Bench after Monday.

If time becomes tight, skip lower-priority items rather than interrupting a
complete four-arm controlled training comparison.

## 11. Monday claims

The Monday result remains:

`PRELIMINARY SINGLE-SEED DEADLINE PILOT`

Report explicitly:

- same N36 pool;
- same exact base model/init family;
- same rollout/training budget;
- seed17 only;
- exposed DEV method gates;
- pool diversity gate still 4/6 native families;
- no blind evidence yet;
- no significance claim.

The purpose is to show controlled mechanism behavior and a first training
signal, not a final paper-level conclusion.
