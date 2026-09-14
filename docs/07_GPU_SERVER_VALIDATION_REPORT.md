# GPU Server Validation Report

Date: 2026-09-14

Overall status: **BLOCKED**.

The real tokenizer and same-model teacher/student forward gates passed on the
server. The full Endless/SkyRL runtime gate did not pass: the pinned Endless
runtime requires Apptainer/Singularity, neither is installed, and the supplied
Python environment has Ray 2.58.0 while the pinned SkyRL candidate declares
Ray 2.44.0 and fails its placement-group import under 2.58.0. No formal or
long-running training was started.

Status labels follow `codex/EXECUTION_ENVIRONMENT_POLICY.md`:
`LOCAL_VERIFIED`, `SERVER_VERIFIED`, and `NOT_YET_VERIFIED`.

## 1. Safety boundary and server inventory

**SERVER_VERIFIED: inventory PASS.**

- Host: `lh4090-node031`.
- Resolved `YWJ_ROOT`: `/mnt/data/ywj`.
- Project validation root: `/mnt/data/ywj/rlsd_reproduction_20260907/server_validation`.
- Isolated project source: `/mnt/data/ywj/rlsd_reproduction_20260907/server_validation/RLSD-Terminal`.
- Isolated pinned Endless source: `/mnt/data/ywj/rlsd_reproduction_20260907/server_validation/endless-terminals-upstream`.
- Isolated pinned SkyRL source: `/mnt/data/ywj/rlsd_reproduction_20260907/server_validation/skyrl-upstream`.
- Server Python used: `/mnt/data/ywj/rlsd_reproduction_20260907/venv/bin/python` (Python 3.10.12; the user-provided `venv/bin/activate` file is absent).
- GPU inventory: 8 × NVIDIA GeForce RTX 4090; all GPUs were idle before and after the GPU checks.
- Driver: `580.65.06`; reported CUDA compatibility: `13.0`.
- Installed package observations: PyTorch `2.8.0+cu128`, Ray `2.58.0`, vLLM `0.11.0`, Transformers `4.57.3`, datasets `4.4.2`, flash-attn `2.8.3`, deepspeed `0.18.2`.
- Apptainer: not found. Singularity: not found. Docker binary: `/usr/bin/docker`; the pinned Endless runtime does not use Docker for agent execution.
- Storage: `/mnt/data` has approximately 1.2 TiB available; RAM is approximately 503 GiB with no swap.

Mutable validation paths were kept under `YWJ_ROOT`: model path, cache, temp,
logs, and validation sources. The model used was the user-provided
`/mnt/data/ywj/world_model_phase2_pilot_20260827/models/Qwen3-1.7B`; cache and
temp were under
`/mnt/data/ywj/rlsd_reproduction_20260907/server_validation/{cache,tmp}`.
No system-wide configuration was changed, no sudo command was used, and no
non-project process was killed or modified. The existing dirty checkout at
`/mnt/data/ywj/rlsd_reproduction_20260907/sources/RLSD` was inspected read-only
and left untouched. The only terminated processes were three duplicate Ray
wheel downloads started by this validation, all positively identified as
project-owned and all writing only under `server_validation/runtime-site`.

## 2. Exact pinned stack and patch

| Component | Revision / result |
| --- | --- |
| Endless Terminals | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| SkyRL | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| RLSD reference | `aca313b978de4fb3a509ddf1831bf61fe597a2eb` |
| Project implementation base | `d994cdcb5ea428094a307973946f29c81cc8183b` |
| Latest project source synchronized locally | `92c1225` |

**SERVER_VERIFIED:** the SkyRL patch
`patches/skyrl_fc591709_terminal_rlsd.patch` applied cleanly to the exact
SkyRL checkout and passed the reverse-apply check after application.

**SERVER_VERIFIED:** the project-owned config overlay parses with
`trainer.algorithm.advantage_estimator=grpo` and
`trainer.terminal_rlsd.enabled=false` by default. The pinned Endless base
config defaults to `gae`, so a runtime launch must keep the explicit GRPO
override.

**SERVER_VERIFIED: partial import gate only.** `import skyrl_train` succeeds,
but the actual worker stack fails before runtime construction:

```text
ImportError: cannot import name 'PlacementGroupSchedulingStrategy'
from ray.util.placement_group
```

The independent `skyrl_gym` import also fails because `func_timeout` is absent.
An attempted user-space Ray 2.44 wheel overlay did not complete; no global or
provided-vEnv package was changed.

## 3. Real Endless tasks and artifacts

**NOT_YET_VERIFIED.** The pinned checkout contains a 24,703-byte `tasks.json`
with task instructions, but bounded inspection under `YWJ_ROOT` found no
packaged Endless task directories containing the required combinations of
`task.json`, container definition, verifier/tests, reference solution, or
solution summary. No public artifact download completed. Therefore zero tasks
were independently verifier-confirmed and no oracle sidecar was authored.

## 4. Container and verifier

**BLOCKED / NOT_YET_VERIFIED.** The pinned `generator/env.py` invokes
`apptainer shell`, `apptainer instance start/stop`, and `apptainer build`; the
server has neither Apptainer nor Singularity. Docker is not an equivalent
runtime for this pinned path, and installing a system runtime would require
forbidden privileged/global changes. No container image was built, no initial
or final verifier was run, and no real Endless reset/failure control was
attempted.

## 5. Real tokenizer alignment

**SERVER_VERIFIED: PASS.** Using the local Qwen3-1.7B tokenizer
(`Qwen2TokenizerFast`, vocabulary size 151,643) and the pinned Qwen3 custom
chat-template logic:

- student prompt length was 35 without the generation prompt and 38 with it;
  the generation-prompt increment was 3 tokens;
- a real multi-turn assistant/observation trajectory produced 57 response
  tokens, including 27 assistant action tokens and 30 non-action
  template/observation tokens;
- a variable-length second response of 53 tokens was right-padded in the
  same layout;
- `build_teacher_batch` returned shape `[2, 118]`, with target slices
  `[61, 118]` and `[61, 114]`;
- every teacher target slice was bitwise identical to the corresponding
  student `response_ids`, including the variable-length case;
- the privileged guideline appeared only in the teacher prefix and was absent
  from the student prompt;
- `loss_mask` was 1 only for assistant action content and 0 for generation
  prompt/template/observation positions.

## 6. Real same-module teacher forward

**SERVER_VERIFIED: PASS for the real HF model module; SkyRL worker runtime
not verified.** With `CUDA_VISIBLE_DEVICES=0`, fp16, eager attention, and the
user-provided Qwen3-1.7B weights, the same `AutoModelForCausalLM` instance ran
student and privileged teacher forwards:

- student batch shape: `[2, 92]`;
- teacher batch shape: `[2, 118]`;
- student/teacher log-probability shape: `[2, 57]`;
- effective loss-mask shape: `[2, 57]`;
- action log-probabilities were finite;
- teacher output had `requires_grad=false`;
- model load: 16.599 s; student forward: 0.255 s; teacher forward: 0.042 s;
- peak allocated memory after teacher forward: 3.409 GiB.

This is a real-model shape/finite/no-grad check using the exact alignment
helper, but it does not claim that the patched Ray/FSDP SkyRL worker can run.

## 7. Same-batch baseline vs Terminal-RLSD

**SERVER_VERIFIED: computation PASS; runtime rollout reward not verified.** A
real model batch reused the same student/teacher log-probabilities and the same
example binary reward vector for baseline and treatment calculations:

- both log-probability tensors were `[2, 57]`;
- baseline and treatment used identical sampled-token inputs and reward values;
- observation positions were unchanged by the transformation;
- action positions changed under `lambda=0.5`, `clip_range=0.2`;
- treatment action advantages were finite;
- observed RLSD diagnostics included `delta_abs_mean=0.283557` and
  `action_token_ratio=0.473684`.

This validates the real tensor transformation, not a real Endless verifier
reward or a full SkyRL trainer step.

## 8. Real multi-turn rollout, runtime GRPO, and one-step smoke

- **Real Endless rollout: FAIL / NOT_YET_VERIFIED.** Blocked by the missing
  pinned Apptainer runtime and missing packaged verifier artifacts.
- **GRPO runtime branch: FAIL / NOT_YET_VERIFIED.** The config overlay is
  GRPO, but the patched SkyRL worker cannot import with server Ray 2.58.0
  against the Ray 2.44.0 API expected by the pin. No runtime group
  normalization was executed.
- **One optimizer-step smoke: FAIL / NOT_YET_VERIFIED.** Not started because
  the preceding container, rollout, and SkyRL runtime gates did not pass. No
  long training or formal 8-GPU experiment was started.

## 9. Verification summary

| Check | Status |
| --- | --- |
| Local synthetic/unit tests | **LOCAL_VERIFIED: 6 passed in 0.83 s** |
| Pinned source revisions | **SERVER_VERIFIED** |
| Patch apply/reverse check | **SERVER_VERIFIED** |
| Real Qwen tokenizer alignment | **SERVER_VERIFIED: PASS** |
| Real same-model teacher forward | **SERVER_VERIFIED: PASS** |
| Same-batch real tensor baseline/RLSD computation | **SERVER_VERIFIED: PASS** |
| Three real Endless task artifacts | **NOT_YET_VERIFIED** |
| Apptainer/Singularity container/verifier | **BLOCKED** |
| Real Endless multi-turn rollout | **NOT_YET_VERIFIED** |
| Runtime GRPO | **NOT_YET_VERIFIED** |
| One optimizer step | **NOT_YET_VERIFIED** |

## 10. Main remaining risks

1. The server needs a user-space or administrator-provided Apptainer/Singularity
   runtime that can execute the pinned Endless path without violating the
   shared-lab policy.
2. The server needs a compatible Python/Ray stack, preferably the pinned
   Python 3.12 and Ray 2.44.0 environment, plus the declared SkyRL/Endless
   dependencies such as `func_timeout`.
3. At least three real Endless task directories with independently verified
   containers, tests, and successful reference artifacts are still required.
4. Because the SkyRL worker runtime was not executable, vLLM rollout behavior,
   runtime GRPO normalization, patched worker teacher-forward integration, and
   one optimizer step remain unverified.

Formal 8-GPU baseline-vs-Terminal-RLSD training remains forbidden until these
blockers are resolved.
