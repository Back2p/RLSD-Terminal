# Formal v2.2 Credit Protocol — Semantic Freeze Draft

Status: `DRAFT_FOR_SUPERVISOR_FREEZE`

This document freezes the credit-assignment semantics and readiness
invariants for a future Formal v2.2 experiment. It does **not** authorize
model inference, task screening, optimizer updates, critic/teacher calls, or
evaluation. Exact data, seed, budget, and endpoint values remain explicitly
`TO_BE_FROZEN` until the Supervisor supplies and commits them.

## 1. Research question

The confirmatory question is:

> After outcome-aware turn credit is available, does privileged-teacher token
> refinement provide an incremental benefit?

The primary comparison is:

```text
Hierarchical − Hindsight
```

The intended hierarchy is:

```text
A_episode -> A_turn -> A_token
```

This protocol is a fresh experiment. It must not silently reuse the blocked
Formal v2.1 training pool or treat Task 14/Task 16 outcomes as new
confirmatory evidence.

## 2. Arms

Only two outcome-producing arms are in scope:

1. `hindsight`: GRPO episode advantage transformed into outcome-aware
   turn-level advantage.
2. `hierarchical`: the identical hindsight turn credit followed by the
   frozen RLSD token refinement using `sign(A_turn)`.

There is no fresh GRPO arm in this protocol unless a later append-only
Supervisor amendment explicitly adds one. GRPO remains the underlying source
of the episode advantage and may be used in non-outcome preflight checks.

## 3. Frozen credit semantics

### 3.1 Episode-to-turn credit

For each completed rollout, let `A_episode` be the group-normalized GRPO
advantage. The post-hoc critic receives only the completed trajectory and
terminal outcome after student rollout has ended. It returns exactly one
bounded score per ordered environment turn.

For valid critic records:

```text
z_t = clip((score_t - mean(score)) / (std(score) + eps),
           -turn_clip, +turn_clip)
A_turn,t = A_episode * (1 + beta * z_t)
```

The transform is applied per trajectory. Invalid, missing, malformed,
non-finite, out-of-range, or wrong-cardinality critic output must fail closed
to the original `A_episode` for every turn in that trajectory and increment an
explicit fallback counter. A homogeneous score sequence produces no artificial
turn variation. Zero episode advantage remains zero at every turn.

### 3.2 Hindsight arm actor credit

The `hindsight` arm broadcasts each validated `A_turn,t` only across the
action-token span belonging to turn `t`. Observation, template, and other
non-action tokens receive zero actor credit. Turn boundaries and action-token
ownership come from recorded provenance, not string heuristics at loss time.

### 3.3 Turn-to-token refinement

For the `hierarchical` arm, on each action-token span `(t, j)`:

```text
Delta_t,j = sg[log P_T(token_t,j) - log P_S(token_t,j)]
r_t,j = (1 - lambda) + lambda * clip(
          exp(sign(A_turn,t) * Delta_t,j),
          1 - epsilon_w, 1 + epsilon_w)
A_token,t,j = A_turn,t * r_t,j
```

Required invariants:

- `sign(A_turn)` is the only token-direction source; `sign(A_episode)` is
  forbidden at this stage.
- Teacher log probabilities are detached before the transform.
- Teacher target response IDs equal the sampled student response IDs exactly.
- Teacher guideline/reference information is available only to the frozen
  teacher path; it is never placed in the student prompt or rollout
  observation.
- `A_token` is zero outside action-token spans.
- All output tensors and diagnostics are finite.
- Zero-credit turns remain zero after token refinement.
- The refinement must record nontriviality diagnostics rather than assuming
  that the multiplier changed.

The initial v2.2 parameter values are not yet protocol-frozen here:

| Parameter | Value |
|---|---|
| `beta` | `TO_BE_FROZEN` |
| `turn_clip` | `TO_BE_FROZEN` |
| `eps` | `TO_BE_FROZEN` |
| `lambda` | `TO_BE_FROZEN` |
| `epsilon_w` / token clip | `TO_BE_FROZEN` |

The Supervisor must either explicitly carry forward the already reviewed
values or issue a new amendment. No tuning sweep is authorized by this draft.

## 4. Data and blinding contract

Before any target-model reward is observed for the confirmatory pool:

1. Freeze a deterministic source snapshot and exclusion manifest.
2. Exclude all tasks used by Formal v1, Task 14, Task 15/16, and all prior
   TermiGen DEV/runtime/calibration work.
3. Build and structurally qualify a fresh pool using model-free checks only.
4. Reserve the blind evaluation identities first, by deterministic identity
   order.
5. Never reward-screen, prompt-tune, debug, train, or generate teacher
   guidance from the blind identities before final evaluation.
6. Use only the remaining identities for training-pool qualification.
7. Freeze task IDs, tree/SIF/verifier hashes, split roles, and schedule before
   the first outcome-producing training rollout.

The following quantities are intentionally unresolved:

| Item | Status |
|---|---|
| Source snapshot and revision | `TO_BE_FROZEN` |
| Exclusion manifest hash | `TO_BE_FROZEN` |
| Fresh training-task count | `TO_BE_FROZEN` |
| Blind evaluation-task count | `TO_BE_FROZEN` |
| Candidate qualification recipe | `TO_BE_FROZEN` |
| Training task schedule | `TO_BE_FROZEN` |
| Teacher guideline manifest | `TO_BE_FROZEN` |

No existing `data/formal_train_tasks.jsonl` row is accepted as v2.2 evidence
by identity alone; that file belongs to the earlier Task-10/Endless line and
must be explicitly superseded or excluded by the new manifest.

## 5. Common runtime and optimization contract

The two arms must use the same values for every non-credit variable:

- original Qwen3-8B initialization and model/tokenizer hashes;
- TermiGen source, task SIF, verifier, and adapter hashes;
- SkyRL/Ray/vLLM/Python runtime versions;
- native chat-template and thinking-mode configuration;
- generation budget and context-budget formula;
- sampling parameters, stop strings, horizon, and rollout topology;
- optimizer, learning rate, batch/minibatch/microbatch, update count, and
  gradient/checkpoint settings;
- seed set, task order, execution order, and restart policy.

The current Stage 0A.1 result proves that `G=4096` action-format gates pass in
both native thinking modes. It does not choose the v2.2 training scaffold;
that choice must be written into the next amendment before model calls.

Values still requiring explicit freeze:

| Item | Status |
|---|---|
| Training seeds | `TO_BE_FROZEN` |
| Updates per run | `TO_BE_FROZEN` |
| Rollouts per task/update | `TO_BE_FROZEN` |
| Interaction horizon | `TO_BE_FROZEN` |
| Thinking mode for training | `TO_BE_FROZEN` |
| `G` and derived max input length | `TO_BE_FROZEN` |
| Optimizer and LR schedule | `TO_BE_FROZEN` |
| Paired run order | `TO_BE_FROZEN` |
| Final checkpoint semantic name | `update_N_final`, with `N` frozen later |

## 6. TermiGen-specific runner requirements

The legacy Endless launcher is not a v2.2 runner. A new runner must make the
following boundaries explicit and testable:

```text
frozen task row
  -> isolated TermiGen reset
  -> multi-turn Qwen rollout
  -> action/observation provenance
  -> terminal verifier reward
  -> episode advantage group
  -> hindsight turn credit
  -> optional teacher token refinement
  -> masked actor loss
  -> backward and optimizer.step()
```

The runner must use the TermiGen adapter's command timeout, pre-step journal,
verifier isolation, reset isolation, teardown, and action-token provenance.
Student interaction must not expose `/tests`, reward files, reference
solutions, or privileged guidelines. The verifier may access its material only
at the terminal verification boundary.

The old Endless-specific settings (`max_input_length=2048`,
`max_generate_length=256`, and a command-only stop list) must not be silently
carried into v2.2.

## 7. Required preflight gates before any formal update

All gates below must be recorded in append-only evidence:

1. Fresh task/source/role manifests are frozen and hash-verified.
2. Analysis script is committed before the first evaluation trajectory.
3. TermiGen student verifier isolation passes.
4. One real Qwen multi-turn rollout has complete provenance and valid
   `response_ids`/`loss_mask` ownership.
5. Hindsight critic strict JSON and fail-closed fallback tests pass.
6. Hierarchical teacher target IDs equal student response IDs on a real batch.
7. `A_turn` and `A_token` tensors are finite; observation credit is zero; the
   `sign(A_turn)` invariant is machine-checked.
8. Each arm completes a bounded real one-optimizer-step smoke from the same
   frozen initialization, with no hidden task/guideline leakage.
9. `update_N_final` export metadata and independent loader/loadability checks
   are implemented before formal runs.
10. Disk-capacity and shared-server safety gates pass with the complete
    retention policy, not only the current run's scratch estimate.

Any failure before the first formal optimizer update is an engineering or data
gate. It must be recorded append-only and cannot trigger task replacement,
reward-conditioned resampling, or credit-parameter tuning.

## 8. Analysis contract to freeze next

The next Supervisor amendment must specify, before evaluation:

- primary endpoint and exact aggregation;
- primary contrast `Hierarchical - Hindsight`;
- per-seed paired reporting;
- task-level reporting and handling of zero/floor tasks;
- confidence interval or descriptive-only rule;
- secondary mechanism metrics, including changed action-token fraction,
  teacher/student ID agreement, critic fallback, and runtime overhead;
- allowed decision labels and stopping rules;
- analyzer commit/hash and its pre-evaluation empty-input test.

Until this amendment exists, the project is `PROTOCOL_DESIGN_INCOMPLETE` and
must not start v2.2 training or blind evaluation.

## 9. Current evidence anchors

- Stage 0A.1 result: `docs/78_FORMAL_V22_STAGE0A1_THINKING_ABLATION_RESULT.md`
- Stage 0A.1 manifest:
  `docs/evidence/formal_v22/formal_v22_stage0a1_thinking_ablation_manifest.json`
- TermiGen DEV runtime manifest:
  `docs/evidence/formal_v22/formal_v22_stage0a_dev_12task_runtime_manifest.json`
- Hindsight implementation: `src/terminal_rlsd/hindsight_credit.py`
- Hierarchical implementation: `src/terminal_rlsd/hierarchical_credit.py`
- TermiGen SkyRL adapter: `src/terminal_rlsd/termigen_skyrl_env.py`
- Formal v2.1 train-pool gate: `docs/evidence/formal_v21/formal_v21_train_pool_gate.json`

This draft records the semantic boundary for Supervisor review. It does not
replace the next append-only amendment that will freeze exact data and
execution values.
