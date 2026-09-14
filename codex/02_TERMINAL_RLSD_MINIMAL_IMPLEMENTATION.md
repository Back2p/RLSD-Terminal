# Codex Task 02 — Terminal-RLSD Minimal Implementation + Smoke Validation

## 0. Role and scope

You are implementing the **minimum faithful Terminal-RLSD v0** after the first code audit.

Read first:

1. `README.md`
2. `docs/01_RLSD_TERMINAL_MIGRATION_V0.md`
3. `docs/03_ENDLESS_SKYRL_CODE_AUDIT.md`
4. `docs/04_SUPERVISOR_REVIEW_AND_POC_DECISIONS.md`

This task is not a full training experiment. The goal is:

> Pin a working Endless × SkyRL path, implement action-only RLSD advantage reweighting behind a feature flag, prove teacher/student target alignment, and complete unit/smoke validation without running a long GPU RL job.

Do not redesign the algorithm.

---

# 1. Locked research decisions

These are not open design questions in this task.

## 1.1 Estimator

Use **GRPO** for the PoC, not Endless's default GAE configuration.

The baseline and treatment must use the same:

- task subset;
- group size;
- rollout code;
- environment;
- verifier;
- binary reward;
- GRPO estimator;
- actor objective.

Only the treatment adds RLSD advantage transformation.

## 1.2 RLSD formula

For action tokens only:

\[
\Delta = \operatorname{sg}(\log P_T-\log P_S)
\]

\[
w=\exp(\operatorname{sign}(A)\Delta)
\]

\[
r=(1-\lambda)+\lambda\operatorname{clip}(w,1-\epsilon_w,1+\epsilon_w)
\]

\[
\hat A=A\cdot r
\]

Follow the audited official RLSD implementation semantics.

## 1.3 Mask

Use SkyRL **`loss_mask`** as the RLSD action/credit mask.

Do not use `response_mask` as the RLSD credit mask, because multi-turn response positions include environment observations.

Invariant:

```text
Agent action token      loss_mask = 1
Environment observation loss_mask = 0
```

## 1.4 Teacher

v0 uses the **same policy module** for a second `torch.no_grad()` privileged-context forward pass.

Do not allocate a separate frozen teacher model in this task.

Teacher does not:

- re-sample a trajectory;
- call the environment;
- change reward;
- change verifier state.

It only re-scores the same student action targets with privileged context.

## 1.5 Privileged information

Use `oracle_guideline` as teacher-only metadata.

The student prompt must never contain it.

For unit tests, synthetic guidelines are allowed.

For real Endless artifacts, do not automatically summarize trajectories in this task. Inspect and prepare the interface only.

---

# 2. Stage 0 — compatibility gate (must run first)

The first audit identified SkyRL historical commit:

```text
fc591709e31e215c0147db748cb03208bb1c9e8b
```

as a compatibility **candidate**, not a verified pin.

Before implementing RLSD, test this commit against Endless commit:

```text
99f4c74b75faacf21e53d3dc01df170902e924cb
```

## 2.1 Verify imports / launcher

Confirm the candidate supports the actual Endless imports such as the historical `skyrl_train` / `skyrl_gym` interfaces used by Endless.

At minimum verify:

- import succeeds;
- Endless config loads;
- environment registration succeeds;
- dataset preparation/import path is usable;
- a mock or tiny multi-turn generator path can be instantiated without a full RL job.

## 2.2 Re-audit critical semantics on the pinned candidate

Do not assume the current SkyRL-main audit automatically applies to the historical commit.

Explicitly verify on `fc591709...`:

1. how multi-turn actions and observations are represented;
2. whether an action-only loss mask exists;
3. whether environment observations are excluded from effective policy loss;
4. where GRPO advantages are computed;
5. where actor policy loss consumes advantages and mask.

## 2.3 Compatibility stop condition

If the candidate does not satisfy the needed interface or semantics:

**STOP implementation.**

Do not invent compatibility patches.

Write:

```text
docs/05_SKYRL_COMPATIBILITY_BLOCKER.md
```

with:

- exact failing checks;
- commands / tracebacks;
- missing semantics;
- whether adapting Endless to current SkyRL main is likely easier;
- recommended next route.

Commit and stop.

If it passes, create a reproducible pin/setup path and continue.

---

# 3. Reproducible upstream setup

Do not vendor full upstream repositories into `RLSD-Terminal`.

Prefer a structure such as:

```text
scripts/bootstrap_upstreams.sh
third_party/                 # gitignored local clones
patches/
tools/
tests/
```

The bootstrap script should clone/fetch exact approved commits for:

- Endless Terminals;
- SkyRL;
- RLSD only if source comparison/tests need it.

Record exact commits in a lock-style text file, for example:

```text
upstreams.lock
```

Do not silently track moving `main`.

---

# 4. Make GRPO explicit

Endless's audited default config used GAE.

For this PoC, add the smallest explicit configuration override that selects GRPO on the pinned SkyRL version.

Requirements:

- do not modify reward semantics;
- do not add dense reward;
- do not keep a critic merely because the old default used GAE if GRPO path does not require it;
- record exact active config after overrides;
- verify group identity corresponds to repeated rollouts of the same task/prompt;
- expose or record group size.

Add a smoke assertion or logged config check so an experiment cannot accidentally be named GRPO while running GAE.

---

# 5. Oracle-guideline metadata path

Implement a minimal teacher-only metadata path.

Preferred external format in this repository:

```text
data/oracle_guidelines.example.jsonl
```

Example schema:

```json
{"task_id":"task_0001","oracle_guideline":"Inspect the service config, fix the listening port, validate the config, restart the service, then verify the endpoint.","source":"verified_solution","source_result_index":3}
```

The production format may use task directory/id as key if that is more reliable.

Requirements:

1. `oracle_guideline` is attached to the sample/metadata path needed by the trainer;
2. it is **not** concatenated into the student rollout prompt;
3. with Terminal-RLSD disabled, absence of guidelines must not affect baseline;
4. with Terminal-RLSD enabled, missing guideline should be explicit (prefer fail-fast or counted/skipped according to a clear config; do not silently treat missing oracle as valid teacher input).

Do not build an automatic trajectory summarizer in this task.

---

# 6. Teacher target-alignment design

This is the most important correctness requirement.

For each sampled multi-turn student trajectory, teacher and student must score the same student response/action targets.

Hard invariant:

```text
teacher_target_response_ids == student_response_ids
```

The privileged context changes only the prefix/context.

A preferred implementation pattern is conceptually:

```text
student_full = student_prompt_prefix + student_response_ids
teacher_full = teacher_privileged_prefix + student_response_ids
```

where the response suffix is exactly reused.

However, do not blindly concatenate malformed chat-template fragments. Validate the actual tokenizer/template boundary used by the pinned stack.

Add a helper that returns teacher input + exact response target positions/length and unit-test that the teacher scoring slice targets exactly the same token ids as the student response.

The teacher sequence may be longer than the student sequence because of `oracle_guideline`; alignment must be by response target, not by absolute full-sequence index.

---

# 7. Teacher forward

Implement the minimal same-module teacher scoring path.

Requirements:

- use current policy module weights;
- teacher forward is under `torch.no_grad()`;
- no optimizer gradients through teacher context;
- extract only per-target-token log probabilities aligned to student response targets;
- do not materialize full-vocabulary logits longer than necessary if existing helpers can produce token logprobs;
- return a `[B,L]` response-aligned teacher-logprob tensor compatible with current student logprob / advantage layout;
- padded/invalid positions must be masked correctly.

If the pinned SkyRL version has a reusable model-wrapper helper for arbitrary full sequences + target suffix, reuse it rather than duplicating logprob math.

---

# 8. Implement RLSD advantage transformation as an isolated helper

Create a small, directly testable helper rather than embedding all logic into policy loss.

Suggested semantics:

```python
build_terminal_rlsd_advantages(
    teacher_log_probs,
    student_log_probs,
    advantages,
    loss_mask,
    lam,
    clip_range,
) -> (advantages_for_pg, metrics)
```

All tensors are response-aligned `[B,L]`.

Core behavior:

```python
sign_adv = torch.sign(advantages)
delta = (teacher_log_probs.detach() - student_log_probs.detach())
weights = torch.exp(sign_adv * delta)
clipped = torch.clamp(weights, 1 - clip_range, 1 + clip_range)
reweight = (1 - lam) + lam * clipped
advantages_for_pg = advantages * reweight
```

But RLSD statistics / transformation must only be meaningful on `loss_mask==1` positions.

Observation positions must not gain RLSD credit.

Choose a numerically clean convention for masked positions (for example preserve baseline advantage but rely on `loss_mask=0`, or zero transformed advantage there), document it, and prove through tests that effective actor gradients are unchanged at observation positions.

Do not change existing PPO/GRPO ratio/clipping/reduction code.

---

# 9. Feature flags / config

Add a default-off config block using names consistent with the pinned codebase. Conceptually it should contain:

```yaml
terminal_rlsd:
  enabled: false
  lambda: <value>
  reweight_clip_range: <value>
  oracle_required: true
```

Do not hard-code production hyperparameters into Python.

If official RLSD defaults are reused, cite where they came from in comments/docs; otherwise expose them as experimental config values.

With `enabled: false`, the path must be baseline-equivalent.

---

# 10. Where to insert the transformation

The audited design requires:

```text
standard GRPO advantage
        ↓
student current-policy logprob
teacher privileged logprob
        ↓
Terminal-RLSD advantage transform
        ↓
existing actor PPO/GRPO loss
```

Prefer implementation in/near the actor worker immediately before existing policy-loss consumption, analogous to the official RLSD simple path.

Do not:

- replace SkyRL's rollout loop;
- replace its verifier;
- replace its actor loss;
- import the entire RLSD `verl` trainer.

Port only the minimum RLSD credit transformation + privileged scoring logic.

---

# 11. Required unit tests

Add tests that run without a full RL job.

## 11.1 Formula / lambda

- `lambda=0` gives baseline advantage on action positions;
- `lambda=1` gives fully clipped RLSD reweighting;
- intermediate lambda interpolates correctly.

## 11.2 Positive advantage

For `A>0`:

- `teacher_logprob > student_logprob` should increase weight before clipping;
- inverse relation should decrease it.

## 11.3 Negative advantage

For `A<0`:

- sign reverses the evidence weighting as in RLSD;
- a teacher-disfavored token receives stronger negative magnitude before clipping.

## 11.4 Zero advantage

`A=0` must remain zero regardless of teacher/student delta.

## 11.5 Multi-turn action/observation mask

Use a synthetic layout like:

```text
[A1 A1][O1 O1 O1][A2 A2][O2][A3]
loss_mask = 1 1 0 0 0 1 1 0 1
```

Prove that only A positions can affect effective policy loss.

## 11.6 Padding / variable length

Test two trajectories of different response lengths with right/left padding as appropriate for the pinned stack.

## 11.7 Teacher target alignment

Assert exact equality between:

```text
teacher target response token ids
student response token ids
```

for a multi-turn synthetic trajectory.

## 11.8 Feature flag off

RLSD disabled must reproduce baseline advantage/loss inputs exactly (within deterministic floating tolerance).

## 11.9 Homogeneous GRPO groups

All-success and all-failure binary-reward groups should produce the expected zero/no-useful centered GRPO signal; verify no NaN/Inf enters RLSD.

---

# 12. Required diagnostics

Expose/log at least:

```text
terminal_rlsd/delta_mean
terminal_rlsd/delta_abs_mean
terminal_rlsd/weight_mean
terminal_rlsd/clip_low_ratio
terminal_rlsd/clip_high_ratio
terminal_rlsd/reweighted_adv_mean
terminal_rlsd/reweighted_adv_abs_mean
terminal_rlsd/action_token_ratio
terminal_rlsd/missing_oracle_ratio
terminal_rlsd/teacher_forward_time
```

If easily available in the smoke run, also record peak GPU memory.

All metrics based on token credit should be computed over action tokens (`loss_mask`) rather than observation positions.

---

# 13. Real Endless solution-artifact check

The prior audit inferred solution schema from source but did not inspect real artifacts.

Before declaring implementation ready for experiment:

- obtain/generate at least 3 real Endless solution artifacts;
- verify `success`, `messages`, environment observations, `reward`, and reconstruction of the successful trajectory;
- document exact file names/schema;
- select at least one successful trajectory per checked task;
- manually write a short oracle guideline for smoke testing.

Do not automate guideline summarization yet.

If obtaining actual tasks/solutions is blocked by gated data or unavailable artifacts, document the blocker and use synthetic oracle metadata only for unit tests; do not claim the oracle pipeline is empirically validated.

---

# 14. Smoke test — no long training

After unit tests pass, perform the smallest realistic end-to-end test allowed by available local resources.

Preferred order:

1. dataset preparation for a tiny task set;
2. one or very few multi-turn rollouts;
3. confirm binary verifier reward unchanged;
4. confirm GRPO is active;
5. run one training minibatch / one optimizer-step-equivalent if feasible;
6. compare RLSD disabled vs enabled logs;
7. verify no observation token receives effective policy loss;
8. verify teacher forward consumes oracle context and exact same response targets.

Do not start multi-hour or multi-GPU training in this task.

If a GPU/model download would be large, stop at CPU/mock/inference-light validation and clearly report what remains unverified.

---

# 15. Expected repository outputs

Commit only project-owned artifacts, not full third-party repositories.

Expected additions may include:

```text
upstreams.lock
scripts/bootstrap_upstreams.sh
patches/...                         # if upstream patch workflow is used
src/terminal_rlsd/...               # reusable project-owned helper if appropriate
tests/...
data/oracle_guidelines.example.jsonl
docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md
```

Exact layout may differ if a cleaner structure is justified.

If Stage 0 fails, output the compatibility-blocker report instead of implementation artifacts.

---

# 16. Implementation report

Create:

```text
docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md
```

Include:

## 1. Pinned upstream versions

Exact commits and why the SkyRL pin was accepted.

## 2. Compatibility smoke results

Commands, imports, multi-turn mask evidence, active GRPO config.

## 3. Files changed

Project-owned files and upstream patch targets.

## 4. Teacher-context data path

Where `oracle_guideline` enters and proof that student prompt does not contain it.

## 5. Teacher/student target alignment

Exact mechanism and test evidence.

## 6. RLSD transformation

Function, tensor shapes, mask, lambda/clip config.

## 7. Integration point

Call chain from GRPO advantage to existing actor loss.

## 8. Unit tests

List each test and result.

## 9. Real artifact inspection

Three real solution artifacts if available; otherwise explicit blocker.

## 10. Smoke run

What was actually executed and what was not.

## 11. Baseline regression

Evidence that `terminal_rlsd.enabled=false` preserves baseline path.

## 12. Resource observations

Teacher-forward latency / memory if measured.

## 13. Remaining blockers before comparative RL training

Concrete list only.

## 14. Recommended first experiment config

Do not execute the full experiment; provide the proposed config only after all smoke evidence.

---

# 17. Acceptance criteria

The task passes only if all applicable items are satisfied:

- [ ] SkyRL version is explicitly pinned and compatibility-smoke-tested.
- [ ] Active estimator is verified as GRPO, not GAE.
- [ ] Multi-turn observation tokens are proven action-mask zero on the actual pinned path.
- [ ] `oracle_guideline` never enters student prompt.
- [ ] teacher/student score exactly the same response target ids.
- [ ] teacher uses no-grad same-module privileged forward.
- [ ] RLSD helper is action-mask aware.
- [ ] lambda=0 baseline equivalence test passes.
- [ ] feature flag off preserves baseline.
- [ ] existing PPO/GRPO policy-loss math is not replaced.
- [ ] unit tests pass.
- [ ] at least a minimal end-to-end smoke path is attempted and honestly reported.
- [ ] no long/full RL training is started.

---

# 18. Commit / final response

Suggested commit message:

```text
feat: add minimal Terminal-RLSD credit reweighting path
```

After pushing, reply only with a concise summary:

```text
已完成 Terminal-RLSD 最小实现与 smoke validation。

报告：docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md
Commit: <hash>

关键结果：
1. SkyRL pin / compatibility: ...
2. GRPO active: ...
3. teacher/student target alignment: ...
4. action-only loss mask: ...
5. feature-flag baseline regression: ...
6. unit/smoke tests: ...
7. real Endless oracle artifacts: ...
8. remaining blocker before comparative training: ...
```

Do not paste the full report into chat.