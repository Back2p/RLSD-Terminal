# Codex Task 08 — Real Rollout → Runtime GRPO → One Optimizer Step

## 0. Scope

You are executing the final runtime-validation gate before formal Terminal-RLSD experiments.

Read first:

1. `docs/15_FINAL_USERSPACE_FAKEROOT_RETRY_REPORT.md`
2. `docs/16_SUPERVISOR_USERSPACE_UNBLOCK_REVIEW.md`
3. `docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md`
4. `docs/06_SUPERVISOR_IMPLEMENTATION_REVIEW.md`
5. `codex/EXECUTION_ENVIRONMENT_POLICY.md`
6. `codex/SHARED_LAB_SERVER_SAFETY.md`

Start from current `main` after syncing.

This task is **not formal training**. Stop after one real optimizer step per required smoke variant.

---

# 1. Hard safety boundary

All writes, environments, caches, Ray temp files, vLLM files, model links, task staging, logs, checkpoints, Apptainer files, and experiment artifacts must stay under the user's existing `YWJ_ROOT` (`/mnt/data/ywj` on the validated host).

Forbidden:

- `sudo`;
- system package installs;
- edits under `/etc`, `/usr`, `/opt`;
- global Ray/Docker/Apptainer/CUDA changes;
- killing or restarting unrelated processes;
- `pkill`/`killall`/global `ray stop --force` without proving ownership;
- shared/global temp cleanup;
- changing other users' files or jobs.

If a required step cannot be completed without violating this boundary, stop and report the blocker.

---

# 2. Locked versions / mechanism

Use the audited pins:

- Endless: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b`
- RLSD reference: `aca313b978de4fb3a509ddf1831bf61fe597a2eb`

Apply the existing project patch:

`patches/skyrl_fc591709_terminal_rlsd.patch`

Do not silently switch to SkyRL main.

Runtime algorithm must be:

- explicit GRPO, not GAE;
- unchanged Endless binary verifier reward;
- unchanged PPO/GRPO policy loss;
- `loss_mask` is the only Terminal-RLSD action credit mask;
- same-module, no-grad teacher forward;
- same sampled student response targets;
- teacher-only `oracle_guideline`;
- feature flag default-off.

---

# 3. Stage A — isolated GPU runtime environment

Create or reuse a project-local Python 3.12 environment under `YWJ_ROOT` suitable for the **pinned SkyRL GPU stack**.

Do not reuse a global environment merely because it contains newer packages.

Target the pinned SkyRL requirements, including at minimum:

- Python 3.12.x;
- Ray 2.44.0 exactly;
- torch 2.7.0 CUDA build used by the pinned SkyRL vLLM extra;
- vLLM 0.9.2;
- compatible flash-attn / flashinfer dependencies;
- pinned SkyRL / skyrl-gym source;
- Endless dependencies.

If direct server download of an exact wheel/artifact is blocked, it is allowed to stage the exact official artifact externally and copy it into `YWJ_ROOT`, recording source URL/version and SHA256. Do not replace a pinned dependency with an arbitrary newer version.

Verify and record:

```text
python version
ray version
torch version / CUDA availability
vllm version
skyrl_train import
skyrl_gym import
train.main_endless import
nvidia-smi
```

Use the smallest GPU allocation needed. Start with GPU 0 only; scale to 2–4 GPUs only if the pinned runtime architecture requires it.

Do not use all 8 GPUs for this smoke unless absolutely required by the framework topology.

---

# 4. Stage B — select and stage one real Endless task

Use the already obtained real Endless artifacts under the user's project directories.

Select one task that best matches the historical pinned runtime contract.

The pinned `SkyRLContainerEnv` expects task artifacts equivalent to:

- task instruction/data row;
- `container.sif`;
- `container.def`;
- initial-state test;
- final-state verifier/test path expected by the pinned environment;
- a task directory usable as `reward_spec.ground_truth` / `extra_info.task_dir`.

If the public dataset layout differs only in path/file naming, create a project-owned staging adapter under e.g.:

`tools/server/stage_endless_for_pinned_runtime.py`

The adapter may **copy or rename** official artifacts into the historical layout.

It must NOT:

- alter test contents to make them easier;
- alter the task objective;
- replace the verifier with a hand-authored success shortcut;
- change binary reward semantics.

If none of the three existing tasks can faithfully map to the pinned final-verifier contract, fetch one additional official Endless task that can, with fixed revision/provenance.

Reuse the validated user-space Apptainer + fakeroot toolchain. Do not rebuild infrastructure from scratch unless needed.

---

# 5. Stage C — oracle guideline for the selected task

Create one concise teacher-only `oracle_guideline` from a verified solution/reference artifact for the selected task.

Prefer an abstract execution guideline rather than verbatim future command sequence.

Example style:

```text
Inspect the relevant configuration/state, identify the incorrect setting,
apply the required correction, validate the result, and verify the target artifact/service.
```

Store it in a project-owned smoke sidecar. Record source/provenance.

Confirm the student prompt does not contain the guideline.

---

# 6. Stage D — real SkyRL multi-turn rollout gate

Run a real rollout through the pinned stack:

```text
prompt
→ model generation
→ Endless env.step
→ real Apptainer command execution
→ environment observation
→ next model turn
→ ...
→ real verifier
→ binary reward
```

Use `use_conversation_multi_turn=true`.

For correctness smoke, prefer the already validated local model:

`/mnt/data/ywj/world_model_phase2_pilot_20260827/models/Qwen3-1.7B`

if it is supported by the pinned SkyRL/vLLM stack. If it is not supported, use the smallest pinned-compatible Qwen model and document why.

Verify with real runtime evidence:

- at least 2 agent turns if the task/model permits;
- observation text is appended to causal context;
- observation/template positions have `loss_mask=0`;
- assistant action positions have `loss_mask=1`;
- environment actually executes the command in the real task container;
- final reward comes from the real verifier and remains binary;
- no teacher path is involved when Terminal-RLSD is disabled.

If the model terminates in one turn, choose another task or bounded sampling setting that exercises at least one action→observation→next-action cycle. Do not alter verifier semantics.

Gate D is PASS only with a genuine multi-turn environment interaction.

---

# 7. Stage E — runtime GRPO gate

Now prove that the **runtime**, not merely the config, executes GRPO.

Use repeated rollouts of the same prompt/task with a small group size. Prefer `n_samples_per_prompt=4` for the gate if affordable; 2 is acceptable if runtime constraints require it.

Required evidence:

- resolved runtime config shows `advantage_estimator=grpo`;
- same-task samples carry the same grouping identity expected by the implementation;
- `compute_grpo_outcome_advantage` (or exact pinned equivalent) is actually called;
- group rewards and normalized advantages are logged;
- resulting advantage tensor shape matches response/action layout;
- no NaN/Inf for homogeneous reward groups;
- `loss_mask` shape matches advantages used by actor loss.

Try a bounded search for one mixed-outcome group (both 0 and 1) because it gives a meaningful nonzero GRPO signal. Suggested bound: at most 3 selected tasks × 4 rollouts each or an equivalent small budget.

If no mixed group appears within the bound, do **not** keep burning compute. A homogeneous group may still PASS the runtime-GRPO plumbing gate if the GRPO branch is indisputably executed; mark `MIXED_SIGNAL_NOT_OBSERVED` separately.

---

# 8. Stage F — real Terminal-RLSD runtime gate on the same batch

Before any optimizer step, reuse one real runtime training batch and compare:

### Baseline path

`terminal_rlsd.enabled=false`

### RLSD computation path

`terminal_rlsd.enabled=true`

Hard checks:

```text
same rollout response ids
same verifier rewards
same pre-RLSD GRPO advantages
same loss_mask
teacher target ids == student response ids
teacher_log_probs.shape == student_log_probs.shape == advantages.shape == loss_mask.shape
```

Confirm:

- teacher forward uses current policy module under `torch.no_grad()`;
- teacher adds only `oracle_guideline` to context;
- teacher never calls environment;
- action-token logprobs/weights/advantages are finite;
- observation/template positions have zero effective actor-loss contribution;
- RLSD diagnostics are emitted.

Record a compact sample of action-token values:

```text
A
student_logp
teacher_logp
delta
weight
A_hat
loss_mask
```

If the real GRPO group has zero advantage everywhere, still verify the full teacher/runtime path, but explicitly mark that no nonzero RLSD credit effect was observable in that group.

---

# 9. Stage G — one optimizer-step smoke

Only after Stages D–F pass.

Run **exactly one optimizer step** for each of these two controlled variants, preferably from the same initial checkpoint/config/seed and a comparable tiny batch:

1. baseline GRPO: `terminal_rlsd.enabled=false`;
2. Terminal-RLSD GRPO: `terminal_rlsd.enabled=true`.

Do not continue to a second training step.

Required success evidence:

- forward completes;
- backward completes;
- optimizer step completes;
- no OOM;
- no NaN/Inf;
- teacher has no gradients;
- verifier/reward path is unchanged;
- observation positions remain masked from actor loss;
- RLSD metrics appear only in enabled run;
- disabled run does not construct/run teacher tensors/forward;
- checkpoint/model parameters change only through the normal actor optimizer path.

If the homogeneous GRPO group yields zero update, optimizer plumbing can still pass, but record parameter-delta / gradient-norm evidence and mark `ZERO_SIGNAL_STEP` rather than claiming a meaningful learning update.

---

# 10. Resource profile

For rollout, runtime GRPO, teacher forward, and one-step smoke, record:

- `CUDA_VISIBLE_DEVICES`;
- GPU count;
- model id/path;
- dtype;
- vLLM/tensor-parallel/FSDP topology;
- max sequence length;
- batch/group size;
- peak allocated/reserved GPU memory when available;
- rollout wall time;
- teacher forward wall time;
- baseline one-step wall time;
- RLSD one-step wall time.

The purpose is correctness + feasibility, not throughput optimization.

---

# 11. Stop conditions

Stop immediately and report if any of these occur:

- task staging would require changing verifier semantics;
- real observation token enters effective actor loss;
- runtime resolves to GAE instead of GRPO;
- teacher target ids differ from sampled student response ids;
- teacher/student logprob shape mismatch;
- teacher receives gradients;
- reward differs between baseline and RLSD for identical rollout;
- NaN/Inf in action logprobs, weights, advantages, or policy loss;
- persistent GPU OOM after one reasonable smoke-scale reduction;
- resolving a dependency would require global/system modification or affect other users.

Do not hide a failure with ad hoc algorithm changes.

---

# 12. Deliverables

Create:

`docs/17_RUNTIME_ROLLOUT_GRPO_ONE_STEP_REPORT.md`

Required sections:

1. Safety / paths / GPU allocation
2. Exact runtime environment versions
3. Selected real task and staging mapping
4. Oracle guideline provenance
5. Real multi-turn rollout evidence
6. Runtime `loss_mask` evidence
7. Runtime verifier / binary reward evidence
8. Runtime GRPO branch evidence
9. Mixed-outcome group status
10. Real teacher-forward / alignment evidence inside SkyRL
11. Same-batch baseline vs RLSD comparison
12. Baseline one-step result
13. Terminal-RLSD one-step result
14. GPU memory/time profile
15. Remaining blockers
16. Go / no-go recommendation for formal 8-GPU PoC

Commit only small project-owned reproducibility artifacts/config/scripts. Do not commit model weights, SIFs, caches, Ray temp trees, or huge traces.

Suggested commit message:

`test: complete real rollout GRPO and one-step RLSD smoke`

---

# 13. Overall acceptance

The overall gate is `PASS` only if all three are true:

```text
Real Endless multi-turn rollout: PASS
Runtime GRPO branch: PASS
One optimizer-step smoke: PASS
```

For optimizer smoke, both baseline and Terminal-RLSD paths must complete one step (even if a homogeneous real group gives zero learning signal).

A PASS authorizes the Supervisor to design the formal 8×4090 baseline-vs-Terminal-RLSD PoC.

---

# 14. Completion reply

When complete, reply only with:

```text
Runtime Terminal-RLSD validation complete.

Commit: <sha>
Overall gate: PASS / BLOCKED
Real Endless multi-turn rollout: PASS / FAIL
Runtime GRPO: PASS / FAIL
Mixed-outcome GRPO group: PASS / NOT_OBSERVED / NOT_RUN
Real SkyRL teacher forward: PASS / FAIL
Baseline one optimizer step: PASS / FAIL
RLSD one optimizer step: PASS / FAIL
GPU allocation actually used: ...
Peak GPU memory: ...
Main remaining risk: ...
Report: docs/17_RUNTIME_ROLLOUT_GRPO_ONE_STEP_REPORT.md
```

Do not paste the full report into chat.