# Terminal-RLSD Minimal Implementation Report

Date: 2026-09-14

This is a lightweight implementation and correctness-validation report. No
long or formal GPU RL training was started.

## 1. Pinned upstream versions

| Component | Repository | Commit |
| --- | --- | --- |
| Endless Terminals | https://github.com/kanishkg/endless-terminals.git | 99f4c74b75faacf21e53d3dc01df170902e924cb |
| SkyRL | https://github.com/NovaSky-AI/SkyRL.git | fc591709e31e215c0147db748cb03208bb1c9e8b |
| RLSD reference | https://github.com/iie-ycx/RLSD.git | aca313b978de4fb3a509ddf1831bf61fe597a2eb |

The SkyRL candidate passed the Stage 0 gate: its train/gym/main/generator
imports worked in an isolated CPU environment; the Endless launcher composed
and validated its Hydra config; Endless environment registration, multi-turn
mask behavior, and GRPO/policy-mask semantics were checked without CUDA.

## 2. Compatibility smoke results

- The exact Endless and SkyRL commits were fetched and checked out before
  implementation.
- train/main_endless.py --cfg job --resolve succeeded on the candidate path.
- Candidate validate_cfg succeeded on the resolved Endless config.
- The original Endless config resolves to GAE. The implementation overlay and
  server command explicitly set trainer.algorithm.advantage_estimator=grpo.
- On the actual pinned generator path, a synthetic multi-turn turn produced
  action tokens with loss_mask=1 and appended observation/template tokens with
  loss_mask=0. A policy-loss effect check confirmed that changing observation
  positions cannot change the effective masked actor loss.

## 3. Files changed

Project-owned additions:

- upstreams.lock
- scripts/bootstrap_upstreams.sh
- scripts/attach_oracle_guidelines.py
- scripts/smoke_terminal_rlsd.py
- src/terminal_rlsd/advantages.py
- src/terminal_rlsd/alignment.py
- data/oracle_guidelines.example.jsonl
- configs/endless_terminal_rlsd.yaml
- tests/conftest.py
- tests/test_terminal_rlsd.py
- .gitignore
- this report

The small patch is stored as
patches/skyrl_fc591709_terminal_rlsd.patch. It targets only the pinned
SkyRL checkout files: ppo_base_config.yaml, training_batch.py,
dataset/replay_buffer.py, trainer.py, workers/worker_utils.py, and
workers/worker.py. The patch applies cleanly with git apply --unidiff-zero.

## 4. Teacher-context data path

data/oracle_guidelines.example.jsonl is a manually authored, verified-solution
sidecar. scripts/attach_oracle_guidelines.py joins it to an Endless row by
task_id or task_dir and stores it under extra_info.oracle_guideline.
The student prompt is not edited. The patched trainer reads the sidecar only
when trainer.terminal_rlsd.enabled=true; missing text then fails explicitly.
No automatic trajectory summarizer is included.

## 5. Teacher/student target alignment

build_teacher_sequence copies the student response token ids verbatim and
adds privileged context only to a copied chat-message prefix. build_teacher_batch
right-aligns the response area like SkyRL, pads shorter responses, and returns
absolute target slices. Unit tests assert that every target slice contains the
exact original multi-turn response ids, including variable-length padding.

The actual model-side forward uses the same scalar SkyRL num_actions layout
for student and teacher tensors. Therefore the teacher forward scores the
right-aligned response suffix, while loss_mask selects only action tokens.
Validation with the real model/tokenizer/template remains server work.

## 6. RLSD transformation

build_terminal_rlsd_advantages accepts four [B,L] tensors and implements:

~~~text
delta = stop_grad(teacher_log_probs - student_log_probs)
w = exp(sign(advantage) * delta)
w_clip = clamp(w, 1 - clip_range, 1 + clip_range)
reweight = (1 - lambda) + lambda * w_clip
~~~

Only loss_mask==1 positions receive the transformed advantage. Masked
positions preserve the baseline tensor value but remain excluded by SkyRL's
existing actor reduction. The config exposes lambda=0.5 and
reweight_clip_range=0.2; lambda=0.5 follows the official RLSD simple-path
default, while 0.2 is an explicit SkyRL experiment value consistent with the
official fallback to the PPO low clip range.

## 7. Integration point

The patched call chain is:

~~~text
Endless rollout + binary verifier reward
  -> SkyRL GRPO outcome advantage
  -> current student action log-probability
  -> same-module no-grad privileged teacher forward
  -> Terminal-RLSD advantage transform
  -> unchanged SkyRL PolicyLoss ratio/clipping/reduction
~~~

The feature is default-off. With the flag off, no teacher tensors are built,
no teacher forward is run, and the original advantages object is passed to
the existing policy loss.

## 8. Unit tests

Command:

~~~text
/.../.stage0-venv/bin/python -m pytest -q
~~~

Result: 6 passed.

Covered assertions include lambda 0/1/interpolation, positive and negative
advantage direction, zero advantage, multi-turn action/observation masking,
variable-length padding and exact suffix alignment, homogeneous GRPO groups,
feature-off baseline equivalence, and oracle sidecar isolation from the
student prompt.

Additional CPU checks passed:

- teacher tensors survive TrainingInputBatch -> BatchIterator -> Experience;
- candidate SkyRL source compiles after the patch;
- active resolved config reports GRPO and Terminal-RLSD enabled when overridden;
- the project CPU smoke script reports alignment and observation-credit checks
  as true.

## 9. Real artifact inspection

Blocked in this checkout. The pinned Endless source is present, but there is no
tasks/ directory and no real solutions/ artifacts to inspect. Only source
schema inspection and synthetic oracle metadata were possible. Consequently,
success, messages, environment observations, reward, and successful
trajectory reconstruction have not been empirically checked for three real
tasks. The server run must obtain three artifacts and manually author at least
one guideline before comparative training.

## 10. Smoke run

Completed locally:

- exact Stage 0 compatibility smoke;
- CPU formula/mask/alignment smoke;
- patched batch transport smoke;
- Hydra active-config resolve with explicit GRPO and enabled Terminal-RLSD.

Not run locally by policy:

- CUDA, vLLM, Ray training stack;
- real tokenizer/model forward;
- Endless rollout;
- privileged teacher forward;
- one optimizer step.

Those checks belong on the 8xRTX 4090 server. The first server correctness
attempt should use the smallest feasible GPU allocation (1–2 GPUs); a formal
PoC can then use the planned 8-GPU layout.

## 11. Baseline regression

terminal_rlsd.enabled=false is the default in the patched SkyRL config and
project overlay. The CPU tests verify that the disabled path and
lambda=0 return the baseline advantages exactly. The patch leaves SkyRL's
rollout, verifier, GRPO computation, policy ratio, clipping, and reduction
implementations in place.

## 12. Resource observations

No GPU latency or peak-memory number was collected. The server implementation
uses one additional same-module teacher forward under torch.no_grad() and
records terminal_rlsd/teacher_forward_time. The worker exposes all required
delta, weight, clipping, reweighted-advantage, action-token, missing-oracle,
and teacher-time diagnostics; token-credit statistics use loss_mask.

## 13. Remaining blockers before comparative RL training

1. Run the patched stack with the real server model/tokenizer and confirm the
   chat-template boundary and teacher log-probability suffix on actual
   multi-turn trajectories.
2. Prepare and inspect at least three real Endless solution artifacts; attach
   manually verified oracle guidelines.
3. Run a server one-rollout/one-step off-vs-on smoke, confirm unchanged binary
   verifier reward and active GRPO, and check GPU memory/time.
4. Confirm the exact server CUDA/vLLM/Ray dependency set against the pinned
   SkyRL commit before using the 8-GPU PoC configuration.

## 14. Recommended first experiment config

After the blockers above are closed, use the same Endless data/reward path for
baseline and treatment, with these explicit overrides:

~~~yaml
trainer:
  algorithm:
    advantage_estimator: grpo
  terminal_rlsd:
    enabled: true
    lambda: 0.5
    reweight_clip_range: 0.2
    oracle_required: true
generator:
  n_samples_per_prompt: 2  # first smoke; increase only for the PoC
~~~

Keep the same seed, task split, model, verifier, rollout limits, and reward
definition between GRPO baseline and Terminal-RLSD treatment. Do not start the
formal comparative run from this lightweight validation commit alone.
