# Codex Task — Endless Terminals × SkyRL × RLSD Code Audit

## Objective

Do **not** implement RLSD yet.

Audit the full training call chain from an Endless Terminals task to SkyRL actor loss, then identify the smallest safe insertion point for RLSD token-level credit reweighting.

Target chain:

```text
Endless task
→ dataset row
→ environment construction
→ multi-turn rollout
→ agent action
→ environment observation
→ trajectory/batch
→ action/loss mask
→ verifier reward
→ GRPO/PPO advantage
→ candidate RLSD insertion point
→ actor policy loss
```

The audit must be file-level, function-level, and tensor/data-field-level.

---

## Repositories

Clone and record exact versions for:

- https://github.com/kanishkg/endless-terminals
- https://github.com/NovaSky-AI/SkyRL
- https://github.com/iie-ycx/RLSD

Record for each:

```bash
git rev-parse HEAD
git log -1 --date=iso
```

Do not modify upstream checkouts during this task.

---

## Background design

Terminal-RLSD v0 assumes:

\[
\tau=(x,a_1,o_1,\ldots,a_K,o_K)
\]

For rollout `i`, turn `k`, action token `j`:

\[
\Delta_{i,k,j}=\operatorname{sg}[\log P_T(y_{i,k,j})-\log P_S(y_{i,k,j})]
\]

\[
w_{i,k,j}=\exp(\operatorname{sign}(A_i)\Delta_{i,k,j})
\]

\[
\hat A_{i,k,j}=A_i\cdot\operatorname{clip}(w_{i,k,j},1-\epsilon_w,1+\epsilon_w)
\]

Requirements:

- observations enter context but not actor loss;
- only agent-generated tokens receive RLSD reweighting;
- teacher scores the student's on-policy trajectory rather than generating a replacement trajectory;
- privileged context v0 is an oracle/reference-solution guideline.

---

## A. Check repository compatibility

Inspect Endless' SkyRL installation path, especially any script such as `scripts/install_sky.sh`.

Determine whether Endless pins a SkyRL commit.

If not, verify whether current SkyRL `main` is compatible with the Endless imports/API it expects, including relevant objects such as:

- `skyrl_train`
- `BasePPOExp`
- `skyrl_gym.envs`
- `BaseTextEnv`

If incompatible, locate a compatible SkyRL commit via git history and document the evidence. Do not silently patch around incompatibilities.

---

## B. Trace one training sample end to end

Start from a single prepared dataset row (e.g. `train.parquet`) and trace it to actor loss.

For each step record:

- repository;
- file path;
- class/function;
- input;
- output;
- important fields/tensors;
- shape where meaningful.

Expected conceptual path:

```text
dataset row
↓
prompt
↓
environment construction
↓
rollout / generation
↓
Agent action
↓
env.step()
↓
observation
↓
next Agent turn
↓
...
↓
episode done
↓
reward
↓
trajectory/batch construction
↓
tokenization
↓
response/action mask
↓
reward processing
↓
advantage
↓
actor loss
↓
optimizer step
```

Do not infer the path only from filenames. Verify calls in code.

---

## C. Multi-turn trajectory representation

Determine the actual representation used by SkyRL.

Questions to answer:

1. Is history represented as chat `messages`, token IDs, prompt/response IDs, or another structure?
2. How are assistant actions and environment observations appended between turns?
3. Is the final PPO batch flattened into a single token sequence?
4. How are token types distinguished after tokenization?

If flattened, show an actual structural example such as:

```text
[SYSTEM]
[USER TASK]
[ASSISTANT ACTION 1]
[ENV OBS 1]
[ASSISTANT ACTION 2]
[ENV OBS 2]
...
```

---

## D. Find the real actor-loss mask

This is a highest-priority audit item.

Search for actual fields/functions involved in masking, e.g.:

- `response_mask`
- `loss_mask`
- `action_mask`
- `assistant_mask`
- other equivalent fields

Do not guess from names. Trace how each mask is constructed and consumed.

Explicitly answer whether environment-observation tokens contribute to actor policy-gradient loss.

Provide this table with code evidence:

| Token type | Used as context? | Actor loss? |
|---|---:|---:|
| System | ? | ? |
| User task | ? | ? |
| Agent action | ? | ? |
| Environment observation | ? | ? |

---

## E. Trace reward to advantage

From the reward returned by the terminal environment, identify:

1. who collects it;
2. which field/tensor stores final reward;
3. how multiple rollouts for the same prompt are grouped;
4. where normalization / GRPO-style advantage is computed;
5. advantage tensor shape before and after token expansion/broadcast;
6. how the advantage is aligned with valid action tokens.

Determine whether the current implementation is conceptually equivalent to broadcasting one trajectory-level advantage across all valid response/action tokens.

Record exact file/function and before/after shapes.

---

## F. Locate actor policy loss

Find the code that computes the policy ratio / PPO or GRPO objective.

Record:

- file;
- function/class;
- new log-prob tensor;
- old log-prob tensor;
- ratio tensor;
- advantage tensor;
- loss mask;
- reduction method.

Most important question:

> Where is the clean boundary after ordinary advantage computation but before actor loss consumes it?

That is the preferred candidate RLSD insertion point.

---

## G. Audit RLSD official implementation

Do not broadly summarize the RLSD repository.

Trace only:

```text
sequence/group advantage
→ teacher/student log probabilities
→ Δ
→ evidence weight w
→ clipping
→ token-level reweighted advantage
→ actor loss
```

Identify exact:

- files;
- functions;
- tensor fields;
- tensor shapes.

Answer:

1. Does RLSD reweight at advantage-computation time, actor-loss time, or another stage?
2. Is it cleaner to port only the RLSD advantage transformation into SkyRL rather than replacing SkyRL with the RLSD trainer?

Our default preference is to preserve Endless + SkyRL rollout and only port the minimum RLSD credit-reweight module. Verify whether code structure supports this.

---

## H. Recommend the Terminal-RLSD insertion architecture

Compare at least:

### Option A — Advantage post-processing

```text
SkyRL episode/group advantage A
        ↓
RLSD teacher/student token scoring
        ↓
A_hat token-wise
        ↓
existing SkyRL actor loss
```

### Option B — Dynamic weighting inside actor loss

Compute RLSD weights while policy loss is evaluated.

Compare:

- code invasiveness;
- teacher-forward placement;
- ease of keeping a plain GRPO/PPO baseline;
- support for multi-turn action masks;
- compute/memory overhead;
- debugging complexity.

Recommend one option.

---

## I. Teacher-logprob engineering design

Do not implement it in this task.

Determine where future `teacher_log_probs` should be produced for the same student action tokens.

Student context:

\[
h_{k,j}
\]

Teacher context:

\[
(h_{k,j},c_{oracle})
\]

Analyze two possible engineering implementations:

1. same policy model, second forward pass with privileged context;
2. separate/frozen teacher worker.

For a small PoC on 4×4090 or 8×4090 hardware, recommend the more realistic first implementation.

---

## J. Audit Endless solution/oracle interface

Inspect solution-generation code and at least three real solution artifacts if available.

Determine whether artifacts contain:

- full assistant actions;
- environment observations;
- final reward;
- explicit success/failure;
- enough information to reconstruct a successful trajectory.

Identify the clean data path for:

```text
verified successful trajectory
→ oracle guideline
→ c_oracle
```

Do not implement automatic summarization yet.

---

## Allowed lightweight validation

Allowed:

- imports;
- dataset preparation;
- print one dataset row;
- environment schema inspection;
- mocked/fake rollout;
- CPU-only unit tests;
- tensor shape tracing;
- minimal instrumentation;
- very small inference only if already practical locally.

Do not:

- run full GPU RL training;
- redesign reward;
- introduce dense reward;
- implement future-aware teacher;
- refactor SkyRL;
- port the whole RLSD trainer;
- silently patch upstream APIs.

---

## Deliverable

Write the report to this project repository as:

`docs/03_ENDLESS_SKYRL_CODE_AUDIT.md`

The report must include:

1. Repository Versions
2. End-to-End Call Chain
3. One Sample Walkthrough
4. Multi-Turn Trajectory Representation
5. Token / Loss Mask
6. Reward and Advantage Pipeline
7. Actor Loss Location
8. RLSD Official Implementation
9. Recommended Terminal-RLSD Insertion Point
10. Teacher Forward Design
11. Oracle Solution Interface
12. Risks / Compatibility Problems
13. Minimal Implementation Plan

The final section must list only the next implementation-stage files/functions/fields to modify; do not perform those modifications in this task.

---

## Acceptance criteria

The audit passes only if it can answer with code evidence:

**Q1.** Do environment-observation tokens currently enter actor policy loss?

**Q2.** Where and in what tensor shape does the episode/group advantage become aligned with token-level policy loss?

**Q3.** What are the minimum functions/files that must change to implement Terminal-RLSD v0?

If any of these are answered by guesswork rather than traced code, the audit is incomplete.