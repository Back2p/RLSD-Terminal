# TASK04 — budget-bounded GRPO learning-rate sensitivity

**Status:** preregistered design; no TASK04 model call is authorized until the model-free preparation, exact-hash reverse verification, resource gate, and a separate `TASK04_MODEL_CALL_AUTHORIZED` status record on GitHub main pass.  
**Parent plan:** `2026-09-28_Terminal_RLSD_会后实验总规划.md`, GRPO tuning §5.2.  
**Length anchor:** Protocol 159/162 selects `U*=10` by the frozen prospective rule.

## Question and claim boundary

At the already selected 10-update budget, does a modest decrease or increase from the N20 GRPO baseline learning rate change the same-pool endpoint? This is a small, single-seed sensitivity contrast, not a hyperparameter sweep, statistical comparison, or generalization test.

The weekly plan listed `5e-7, 1e-6, 2e-6, 5e-6` as possible candidates. The current storage/time guard supports two new full-FT runs, not three retained new checkpoint/export pairs. Therefore this protocol freezes the **three-point bracket** `5e-7 / 1e-6 / 2e-6`: the already sealed TASK03 U10 artifact is the `1e-6` reference; exactly two fresh runs test `5e-7` and `2e-6`. The `5e-6` arm is deferred before outcomes are observed. No later substitution is allowed under this protocol.

## Conditions

| Arm | LR | Source | Training/evaluation |
|---|---:|---|---|
| LR-LOW | `5e-7` | one fresh run from the pristine frozen Qwen3-8B | 10 updates / 160 fresh training rollouts; one frozen 40-key endpoint |
| LR-BASE | `1e-6` | the already sealed TASK03 GRPO U10 checkpoint/export | reuse its existing 40-key endpoint; do not rerun |
| LR-HIGH | `2e-6` | one fresh run from the same pristine frozen Qwen3-8B | 10 updates / 160 fresh training rollouts; one frozen 40-key endpoint |

LR-LOW is executed first, then LR-HIGH. A hard stop or incomplete LR-LOW run prevents starting LR-HIGH; no retry is allowed. Neither candidate may initialize from LR-BASE/U10 or from the other candidate.

## Fixed inputs and one-variable contrast

- Task pool: the exact N20 common-survivor identities and frozen family labels in the Task03 source manifest, SHA256 `6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea`.
- Training schedule: exact first 10 updates of Task03's frozen schedule, 4 tasks/update × 4 fresh rollouts/task = 16 rollouts/update, 160 canonical training rollouts/arm. Reuse the same task order and rollout seed-map entries for paired randomness, but generate all new candidate-arm trajectories afresh from that arm's evolving policy; never reuse Task03 generated rollouts.
- Eval: exact Task03 40-key manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`; keep the existing per-key eval seeds, source/SIF/student-prompt identities, evaluator, verifier, sampling, stop conditions, output caps, and runtime. Candidate eval is one-shot, 40/40 target rows, optimizer=critic=teacher=0.
- Model: exact Qwen3-8B path and source identity already pinned in Task03. No model, tokenizer, chat-template, prompt, task/SIF, or verifier substitution.
- Training: trainer seed 17, GRPO, H8, full-parameter training, 10 successful optimizer updates, one update epoch, 4 tasks/update, 4 rollouts/task, and all Task03 resolved settings. Policy LR is the **only** changed resolved field. In particular, retain FSDP2, policy SP2, vLLM TP4, BF16, CPU offload, gradient checkpointing, max-grad-norm, Adam betas/weight decay, KL settings, loss reduction, decoding, and the Task03 runtime/source overlay.
- Outputs: unique, initially absent run roots under `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/`; retain the final U10 checkpoint/export, ledgers, raw outputs, per-update metrics, telemetry, and hashes. No retention cleanup or overwrite.

## Prospective analysis and selection rule

1. An arm is evaluable only if its 10 optimizer-step events are independently recorded and finite, 160/160 fresh training rollouts are accounted for, and its endpoint is 40/40 canonical with matching frozen identities and no infrastructure failure. Otherwise the affected run is incomplete; preserve it and stop the remaining arm(s).
2. Primary descriptive comparison is endpoint success count on the shared 40 keys, plus paired task/slot wins, losses, and ties. Report parser failures, runtime failures, timeouts, turns, and generation-request counts separately. Do not claim significance or generalization.
3. Report all three LR points; do not select a checkpoint by training reward. If a candidate has strictly more endpoint successes than the baseline and passes eligibility, it is a promising LR direction only. If the highest eligible success count is tied, retain `1e-6` as the operating default; do not use post-hoc KL/gradient impressions to break the tie. Finite but large KL/gradient diagnostics alone do not constitute failure. No automatic follow-on LR run is authorized.

## Budget and hard gates

- Last fresh read-only snapshot: `/mnt/data` free `1,544,205,721,600` bytes; eight RTX 4090s at 0 MiB. Recheck immediately before each new run and endpoint.
- Measured TASK02 artifact sizes: approximately 98.292 GB full checkpoint + 32.779 GB HF export per retained arm. Two new pairs are approximately 262.142 GB; reserve an additional 25% (approximately 65.536 GB) for temporary writes and endpoint artifacts. Projected free space must remain at least `1,100,000,000,000` bytes after the whole TASK04 reservation. From the last live free-space snapshot, the arithmetic projection is approximately `1,216,528,221,600` bytes, only about `116.5 GB` above the guard; live measurements override this estimate. Do not delete or clean anything to pass the gate.
- Recompute a conservative wall-time forecast from the actual TASK03 20-update runtime and two separate startup/export overheads. If the prelaunch forecast exceeds the current weekly mainline budget or resources cannot be isolated from active work, stop before model instantiation.
- Verify Task03 source/runtime/evaluator/manifests by exact hashes, all eight GPUs idle, no output-root collision, model path availability, and every configured field except LR unchanged. Preserve unrelated long-lived processes; do not kill them to manufacture an idle/resource gate.
- If GitHub/runtime bytes, model identity, task/SIF/prompt identity, seed schedule, or config diff disagree, STOP before any candidate model call. No silent repair, retries, resume, endpoint rerun, or cleanup.

## Explicitly deferred

No `5e-6` arm, update-epoch sweep, LoRA training smoke, second-framework run, additional seed, Hindsight/RLSD run, SFT, flagship model, blind, Terminal-Bench, Batch3, or task-pool change is included. Revisit only after sealing these three-point results and a new budget/authorization gate.

## Required seal

Commit immutable configs/manifests/seed map/preflight/auth, both new run bundles, the reused LR-BASE U10 references, endpoint ledgers, exact checksums, budget/process snapshots, paired analysis, and a concise report. Reverse-fetch every changed GitHub blob and compare exact hashes. Finish with a single next-step handoff and stop; do not start optional work automatically.
