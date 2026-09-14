# Codex Task 03 — 8×4090 Server Validation for Terminal-RLSD

## 0. Role and scope

You are validating the already-implemented **Terminal-RLSD v0** on the real GPU server.

Read first:

1. `README.md`
2. `docs/03_ENDLESS_SKYRL_CODE_AUDIT.md`
3. `docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md`
4. `docs/06_SUPERVISOR_IMPLEMENTATION_REVIEW.md`
5. `codex/EXECUTION_ENVIRONMENT_POLICY.md`

Start from repository commit:

`d994cdcb5ea428094a307973946f29c81cc8183b`

The research server currently has **8× RTX 4090 fully available**.

This task is still a **correctness / integration validation**, not the formal baseline-vs-RLSD training experiment.

Do not start a long RL run.

---

# 1. Success criteria

This task passes only if all of the following are demonstrated on real server components:

1. pinned Endless + SkyRL + project patch install successfully;
2. real Endless task/container can execute;
3. real model/tokenizer loads;
4. real multi-turn rollout works;
5. teacher target token IDs exactly equal the student sampled response target IDs;
6. teacher and student logprob tensors align as `[B, L]`;
7. environment/observation positions remain excluded by `loss_mask`;
8. explicit GRPO is active, not GAE;
9. binary verifier reward is unchanged;
10. one real minibatch / one optimizer-step-equivalent completes without NaN/Inf/OOM;
11. Terminal-RLSD disabled path still behaves as baseline;
12. GPU memory and teacher-forward overhead are recorded.

Formal comparative training remains forbidden until this gate passes.

---

# 2. Resource policy

Although 8 GPUs are available, do not occupy all 8 for basic correctness checks.

Preferred progression:

- environment / tokenizer checks: CPU or 1 GPU;
- real model teacher/student forward: 1–2 GPUs if possible;
- one-step SkyRL integration: smallest topology supported by the pinned stack, usually 2–4 GPUs if needed;
- use all 8 GPUs only after correctness is established and only if necessary for a final integration smoke.

Record `CUDA_VISIBLE_DEVICES` and actual allocation for every GPU step.

Do not expose credentials, Hugging Face tokens, SSH information, or private filesystem secrets in git.

---

# 3. Stage A — server inventory

Before installing anything, record:

```bash
nvidia-smi
python --version
uv --version || true
which apptainer || which singularity || true
which docker || true
df -h
free -h
```

Also record:

- NVIDIA driver version;
- reported CUDA compatibility;
- each GPU model / VRAM;
- OS version;
- available disk space;
- whether root/sudo is available (do not store passwords);
- whether Apptainer/Singularity can run rootless;
- current Ray/vLLM/PyTorch packages if any.

If Apptainer/Singularity cannot be installed or run without unsafe system changes, stop the environment portion and document the blocker. Do not replace the Endless execution model silently.

---

# 4. Stage B — reproduce pinned stack

Use project-owned bootstrap/lock files from commit `d994cd...`.

Required upstream pins:

- Endless Terminals: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b`
- RLSD reference: `aca313b978de4fb3a509ddf1831bf61fe597a2eb`

Apply:

`patches/skyrl_fc591709_terminal_rlsd.patch`

Verify:

- patch applies cleanly;
- pinned commits are exact;
- project source is importable;
- resolved config explicitly reports `advantage_estimator=grpo`;
- `terminal_rlsd.enabled` can be toggled independently;
- existing local unit tests still pass on the server.

Do not substitute current SkyRL main.

---

# 5. Stage C — obtain real Endless artifacts

The local implementation phase did not have real `tasks/` or `solutions/` artifacts.

Obtain at least **3 real Endless tasks**.

Preferred source: the public Endless dataset on Hugging Face (`obiwan96/endless-terminals`) or another official/reproducible Endless release.

Important: do not assume the currently published dataset directory layout exactly matches the pinned repository's historical training layout.

For each selected task, inspect and record whether the release contains equivalents of:

- instruction/task description;
- `task.json` / task metadata;
- `container.def` or Dockerfile;
- initial/final tests;
- reference `solve.sh` if present;
- `o3_summary.json` or other solution summary;
- assistant actions;
- environment observations;
- success flag;
- reward.

If the released layout differs from the pinned Endless layout, do **not** patch upstream code ad hoc.

Instead create a project-owned staging/conversion script only if necessary, e.g.:

`tools/server/prepare_endless_smoke_tasks.py`

The script may rearrange/copy public task artifacts into the historical layout expected by pinned `prepare_endless.py`, but it must not change task semantics, verifier tests, or solution content.

Document every mapping.

---

# 6. Stage D — validate three real tasks / oracle sources

For at least 3 real tasks:

1. reconstruct or inspect a verified successful reference solution;
2. confirm final verifier/tests can identify success;
3. inspect any existing successful trajectory/solution summary;
4. create a concise **abstract oracle guideline** for smoke use.

Do not paste raw future command sequences into `oracle_guideline` unless unavoidable.

Prefer semantic guidelines such as:

```text
Inspect the service configuration, identify the incorrect port, update it,
validate the config, restart the service, and verify the endpoint.
```

Store smoke-only guidelines in a project-owned sidecar, e.g.:

`data/oracle_guidelines.server_smoke.jsonl`

For each guideline record:

- `task_id`;
- source artifact;
- source result index / `solve.sh` reference;
- whether success was independently verifier-confirmed;
- guideline text.

Do not claim the oracle pipeline is validated until at least 3 real tasks are inspected.

---

# 7. Stage E — real container execution

Use the actual Endless runtime expected by the pinned stack (Apptainer/Singularity unless the pinned code explicitly supports another path).

For at least one selected task:

1. construct/build the required container image;
2. verify initial state if supported;
3. execute the known reference solution or equivalent verified actions;
4. run final tests;
5. confirm the verifier produces success;
6. reset/recreate environment and confirm an unmodified/incorrect state fails when appropriate.

Record commands and outputs in the report, but do not commit large `.sif` files or generated container layers.

---

# 8. Stage F — real model / tokenizer choice

For the first real smoke, prefer a model already supported by the pinned Endless/SkyRL stack.

Default recommendation:

`Qwen/Qwen2.5-7B-Instruct`

If the pinned Endless Qwen config specifies a slightly different exact identifier, use the pinned compatible identifier and document it.

Do not move to a larger model merely because 8 GPUs are available.

Record:

- exact model id/revision if available;
- tokenizer revision;
- dtype;
- tensor/FSDP/vLLM layout;
- max sequence length;
- sampling temperature used in smoke.

---

# 9. Stage G — real tokenizer teacher/student alignment gate

This is a hard correctness gate.

Use the actual tokenizer/chat template from the smoke model and a real or faithfully reconstructed multi-turn trajectory.

Explicitly verify:

1. student `response_ids` from SkyRL include the expected multi-turn chat-template/generation-prompt tokens;
2. `loss_mask=1` only on actual model action tokens;
3. observation/template positions have `loss_mask=0`;
4. `build_teacher_batch(...)` adds `oracle_guideline` only to the teacher prefix;
5. teacher target response IDs are **bitwise identical** to student response IDs for each sample;
6. teacher target suffix begins at the correct causal boundary after the privileged prefix;
7. variable-length responses/padding align exactly with SkyRL's real batch layout;
8. no raw future observation or future action is moved into the teacher prefix.

Add a server-side real-tokenizer test if needed, but keep it lightweight and project-owned.

If any target-id mismatch appears, stop before model training and fix/alignment-review first.

---

# 10. Stage H — real same-module teacher forward

Using the real model:

1. build one small student/teacher batch;
2. run normal student action-logprob forward;
3. run teacher forward under `torch.no_grad()` with privileged context;
4. confirm both return response-aligned tensors of the same `[B, L]` shape;
5. confirm values are finite on action tokens;
6. confirm padding and observation positions are masked out of effective credit/loss;
7. compute Terminal-RLSD transformed advantages once;
8. log RLSD diagnostics.

Hard invariants:

```text
teacher_target_ids == student_response_ids
teacher_log_probs.shape == student_log_probs.shape == advantages.shape == loss_mask.shape
```

Record:

- teacher forward wall time;
- peak GPU memory before/after teacher forward if feasible;
- sequence lengths;
- action-token ratio.

Do not perform environment interaction from the teacher path.

---

# 11. Stage I — real multi-turn Endless rollout

Run the smallest real rollout that exercises:

```text
Task
→ Agent action
→ terminal command execution
→ environment observation
→ second Agent action
→ ...
→ verifier
→ binary reward
```

Requirements:

- use actual pinned `SkyRLContainerEnv` path;
- keep `use_conversation_multi_turn=true`;
- confirm observations appear in causal context;
- confirm observations remain `loss_mask=0`;
- confirm final reward stays binary and unchanged by Terminal-RLSD;
- save enough structured logs to reconstruct action/observation turns without committing huge traces.

Run on 1–3 tasks first.

---

# 12. Stage J — GRPO signal check

The PoC requires GRPO, not GAE.

On a tiny set, verify at runtime:

- resolved `advantage_estimator == grpo`;
- repeated rollouts of the same task share the correct group id;
- group reward normalization executes the GRPO branch;
- resulting advantage tensor has expected shape;
- homogeneous all-0/all-1 groups do not create NaN/Inf.

For a meaningful RLSD transformation demonstration, try to find at least one mixed-outcome group (success + failure) using a small group size such as 4 where feasible.

Do not spend hours searching for a mixed group. If none appears in a bounded smoke sweep, report it and continue correctness validation with the available group while marking the credit-signal demonstration incomplete.

---

# 13. Stage K — same-batch baseline-vs-RLSD computation

Before any optimizer step, take the same real training batch and compare:

### Baseline

`terminal_rlsd.enabled=false`

### Treatment computation

`terminal_rlsd.enabled=true`

Confirm that:

- rollout tokens are identical;
- verifier reward is identical;
- standard GRPO advantage is identical before RLSD transform;
- policy ratio/clipping code is unchanged;
- only `advantages_for_pg` changes on `loss_mask=1` positions;
- observation positions produce zero effective actor-gradient contribution.

Record a compact action-token sample of:

```text
A
student_logp
teacher_logp
delta
weight
A_hat
loss_mask
```

Do not include sensitive data or massive tensors in git.

---

# 14. Stage L — one optimizer-step smoke

Only after all previous gates pass, run the smallest feasible real training step.

Preferred target:

- one tiny batch;
- one update step;
- explicit GRPO;
- real Terminal-RLSD enabled;
- real teacher forward;
- real `loss_mask`;
- real model.

Run baseline-off and treatment-on variants if feasible, preferably from the same initial checkpoint and controlled seed.

Success means:

- forward/backward completes;
- optimizer step completes;
- no OOM;
- no NaN/Inf;
- reward path unchanged;
- RLSD diagnostics emitted;
- teacher has no gradients;
- observation positions remain gradient-masked.

Do not continue into multi-step training after this smoke.

---

# 15. Resource profiling

Record for each meaningful GPU stage:

- GPU count;
- per-GPU peak memory;
- wall time;
- rollout time if measured;
- teacher forward time;
- one-step time;
- whether any CPU/RAM/disk/container bottleneck appeared.

The goal is to determine a sensible 8×4090 layout for the later formal PoC, not to maximize utilization in this task.

---

# 16. Stop conditions

Stop before formal training if any of these occur:

- real teacher/student token mismatch;
- teacher logprob shape mismatch;
- observation token enters effective actor loss;
- GRPO config silently resolves to GAE;
- verifier reward changes between baseline/RLSD modes;
- teacher acquires gradients;
- NaN/Inf in action-token logprobs, weights, advantages, or loss;
- unrecoverable Apptainer/container incompatibility;
- unresolved SkyRL/CUDA/vLLM dependency conflict;
- one-step OOM even after reasonable smoke-scale reduction.

Do not mask such failures with ad hoc algorithm changes.

---

# 17. Deliverables

Create:

`docs/07_GPU_SERVER_VALIDATION_REPORT.md`

The report must include:

1. Server inventory
2. Exact pinned versions
3. Real task/artifact source and layout
4. Three real artifact inspections
5. Container/verifier validation
6. Real model/tokenizer configuration
7. Teacher/student real-token alignment evidence
8. Real teacher-forward evidence
9. Multi-turn rollout evidence
10. Runtime GRPO evidence
11. Same-batch baseline-vs-RLSD comparison
12. One-step smoke result
13. GPU memory/time profile
14. Remaining blockers
15. Recommendation for formal 8-GPU PoC

Also commit only small reproducibility artifacts if useful, such as:

- server setup script(s);
- staging adapter script if dataset layout conversion was necessary;
- real-tokenizer alignment test;
- smoke config;
- oracle guideline sidecar for the 3 validated tasks.

Do not commit:

- model weights;
- `.sif` images;
- Hugging Face caches;
- Ray temp dirs;
- raw large trajectories;
- credentials/tokens.

Suggested commit message:

`test: validate Terminal-RLSD on 8x4090 server`

---

# 18. Completion reply

When complete, reply only with:

```text
8×4090 server validation complete.

Commit: <sha>
Overall gate: PASS / BLOCKED
GPU allocation actually used: ...
Real tasks validated: ...
Real tokenizer alignment: PASS / FAIL
Real teacher forward: PASS / FAIL
Real Endless rollout: PASS / FAIL
GRPO runtime branch: PASS / FAIL
One optimizer-step smoke: PASS / FAIL
Peak GPU memory: ...
Main remaining risk: ...
Report: docs/07_GPU_SERVER_VALIDATION_REPORT.md
```

Do not paste the full report into chat.
