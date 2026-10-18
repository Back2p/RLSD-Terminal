# Task86 GRPO Ray-child TemplateFix handoff

This directory contains the narrow Task86-only fix for the Qwen3 template selection in the real SkyRL Ray child, the CPU evidence and read-only M2 regression analysis. It does not modify Task83 source, M0/M2 model files, training data or shared Python/SkyRL installations.

## State at handoff

- Git base: `aa8c0e06ed00d225ea7511b5fb98bbcc4d5190c3`.
- Real Ray CPU child: PASS, 3 targeted tests; evidence is `TASK86_RAY_CHILD_CPU_GATE_20261018.json`.
- Full Task86 frozen-input/model/SIF/config/source/resource preflight: PASS at `2026-10-18T02:18:15Z`; no claim, run root, `RUN_STARTED`, Ray initialization, CUDA initialization, vLLM import, model call, rollout, optimizer update or evaluation.
- The first preflight invocation stopped before resource/model checks because the isolated candidate lacked the frozen schedule-builder source. The exact source was located in the existing Task86 Recovery-03 source, matched the manifest-pinned SHA256 `14fb4d64891e47e5978d443ecb133e5747e14988185da5c955e3538320be9c84`, and was copied byte-for-byte into this package; the full preflight then passed. No scientific input was changed.
- Current remote snapshot recorded by the passing preflight: all eight expected GPU UUIDs at `0 MiB`, no compute PID, no Task83/Task86 runner process; available RAM `528,079,462,400` bytes; free disk `912,741,187,584` bytes. Task86 reservation is `151,457,325,056` bytes (two measured HF-export sizes plus 80 GiB runtime/cache/log allowance), leaving projected free `761,283,862,528` bytes. The retired historical 1 TB floor was not applied. This is a snapshot, not a future resource guarantee.
- Supervisor authorization source: GitHub Issue #1 comment `6244357193`. The authorization is conditional on the fresh prepared-bundle preflight and the launcher's immediate pre-claim live preflight. No local authorization file, production bundle, run root, or one-shot claim has been created at this point.

## Contents

- `TASK86_M2_NEGATIVE_RESULT_RCA.md` — the 10-task/40-slot M0/M2 pairing, slot action-hash prefixes, observed failure categories and explicit unknowns.
- `TASK86_RAY_CHILD_CPU_TEST_RESULTS.md` — CPU gate details and interpretation boundary.
- `TASK86_RAY_CHILD_CPU_GATE_20261018.json` — copied server attestation, SHA256 verified against the original.
- `task86_grpo_runner.py`, `task86_grpo_preflight.py`, `task86_m2_qwen3_template_override.py`, `task86_ray_child_template_hook.py` — isolated Task86 candidate runtime and narrow process-scoped template fix.
- `build_task86_grpo_schedule.py` — unchanged byte-identical dependency required by the frozen schedule manifest.
- `test_*.py` — three targeted CPU regression tests.
- `SHA256SUMS.txt` — integrity manifest for the handoff files (excluding itself).

The passing model-free preflight is not a GRPO result. The real run, if launched, remains limited to one fresh one-shot: M2 initialization, seed 17, five applied updates, at most 80 rollouts, no critic/teacher/evaluation during training, no retry/resume. Any post-claim failure must be preserved and stopped. M3 evaluation is only allowed after a valid 5/5-update export and loadability receipt, using the frozen 40-slot manifest exactly once.
