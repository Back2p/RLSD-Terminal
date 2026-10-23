# Task158 — SFT + Hindsight + RLSD train gate

**Decision: `TRAIN_GO_NO_GO = NO_GO` for GPU training and model evaluation.**

Task157-E1 remains paused. No Docker/container was started; no model was loaded; no CUDA context, optimizer, generation, training, or evaluation was run. The only server execution was a CPU-only model-free Actor-Loss positive control.

## What was checked

| Gate | Result | Evidence / boundary |
|---|---|---|
| Production credit path | PASS, statically traced | Task16 `TurnCreditTrainerMixin` applies Hindsight turn advantages after SkyRL GRPO; the patched SkyRL worker applies token RLSD and passes `advantages_for_pg` to the pinned `PolicyLoss`. |
| Model-free Actor-Loss positive control | PASS | See `TASK158_ACTOR_LOSS_POSITIVE_CONTROL_RESULT.json`; actual production mixin, GRPO helper, RLSD bridge and pinned SkyRL `PolicyLoss`, with tiny synthetic CPU tensors. |
| M2 post-hoc candidate identity | PASS for file-tree identity | Current server tree rehashed to 14 files / 16,397,433,728 bytes; canonical tree SHA256 matches Task117 receipt `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`. This is not a fresh model-load test. |
| Task97 SFT dataset identity | PASS for recorded bytes and manifest | Dataset SHA `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`; manifest SHA `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`; 265 examples, 26,654 action tokens, 10 task IDs. The recorded 10 held-out evaluation IDs have empty intersection with those 10 dataset task IDs. |
| Live online training pool | BLOCKED | The previously frozen Task16 root/config/data paths are absent on the server. Task97 is an SFT JSONL dataset, not the missing online GRPO task/environment bundle. The checked canonical source/task86 locations did not yield a verified runnable replacement. No Docker inventory/build was done under the pause instruction. |
| Runnable A/B/C launch identity | BLOCKED | `run_task16_one.sh` points at the absent Task16 root and frozen configs; its old resolved configs were for Qwen3-8B, not this M2 candidate. The config materializer accepts a model path, but there is no currently verified train-data/environment input to freeze against it. |
| Exclusive GPU authorization / live-load compatibility | NOT ESTABLISHED | At 2026-10-23 13:34:38 UTC, `nvidia-smi` showed 8 RTX 4090s with 0 MiB used; GPU 6 reported 2% utilization. No compute-app PID was listed. This momentary snapshot is not an exclusivity reservation. No model load was attempted. |

## Model and checkpoint-selection boundary

The proposed common initialization is the exact Task117 `M2_POSTHOC_CANDIDATE` tree above. It is **not** a formally completed Task115 SFT checkpoint: Task115 remains `FAILED / ONE_SHOT_CONSUMED`, with no SFT completion receipt and no durable final per-rank optimizer-apply receipt. Task116 independently verified the saved adapter as an artifact candidate; Task117 merged that candidate and performed CPU structural/loadability checks, not a forward pass or capability evaluation.

Task116/117 evidence reviewed here shows artifact-integrity checks and a single adapter-to-merge path; it does not show a DEV-score-based choice among checkpoints. The name `POSTHOC` alone is not evidence of score selection. However, the resulting model's Task120 DEV40 observation (28/40) is now known and repeatedly discussed. It must not be treated as blind evidence or used for further checkpoint/method selection. Task120 remains failed; this report does not amend it.

Task97's training-data manifest explicitly excludes 10 held-out evaluation task IDs; the observed dataset task IDs do not overlap that list. This supports the recorded split for the SFT data, not a claim that all possible derived artifacts are uncontaminated. No DEV40 examples or DEV40 teacher trajectories were used in this audit or positive control.

Historical context remains non-comparable across initializations:

- Task96 Hindsight-only: old M2 initialization, five updates, reported 8/40 on DEV40. It does not establish the effect of Hindsight on the expanded SFT candidate.
- Task16 A/B/C mechanism runs: Qwen3-8B initialization, five updates per run and two seeds. They are evidence that the historical production path was exercised, not a same-init replication on `M2_POSTHOC_CANDIDATE`.
- Task115/117 provenance limits above remain attached to every future arm initialized from this candidate.

## Production path and model-free result

The production connection traced is:

`SkyRL GRPO episode advantage` → `TurnCreditTrainerMixin._apply_turn_credit` on action spans → (C only) patched worker teacher forward and `build_terminal_rlsd_advantages` using `sign(A_turn)` → `PolicyLoss(..., advantages_for_pg, loss_mask)`.

The positive control ran under server Python 3.12.14, Torch 2.7.0+cu128 and NumPy 2.2.6, with `CUDA_VISIBLE_DEVICES` empty. It verified:

- A: GRPO action gradients were finite and nonzero for a synthetic mixed-reward group.
- B: synthetic, non-flat per-turn critic scores passed through the production mixin and changed the actor gradient.
- C: nonzero synthetic teacher/student token deltas changed the action advantages and actor gradient; the patched worker's AST callsite was checked to pass `advantages_for_pg` into `actor_loss_fn`.
- Observation-token gradients were zero; the teacher tensor received no gradient.
- A zero-variance GRPO group stayed at zero advantage/zero actor gradient in all three arms.

Runtime identities: project trainer SHA `a7c845923fcc839af749f42b6460b8688f7693a44d1b0761b42128ae89ec2bc7`; RLSD advantage bridge SHA `a7bd65f697b0dd29bf24311b231b02ed7df65d3d849cc600a6d82ed2e02e38c5`; pinned SkyRL base commit `fc591709e31e215c0147db748cb03208bb1c9e8b`; applied patch SHA `1396a418e7eea8ef7a213e02ff869b65c53f3046eeccf5e7c360d42570308d3c`; patched worker SHA `5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477`.

This does **not** run the Hindsight Critic or RLSD Teacher models, a model forward, an optimizer step, FSDP, vLLM, a rollout, or a real environment. Synthetic critic scores and teacher/student log-probabilities are only mechanism inputs. It proves gradient-path behavior under the checked implementation, not that the candidate loads or a full production update succeeds. The three synthetic loss scalars are arbitrary fixture outputs and must not be compared as method performance.

### Positive-control debugging note

The first local assertion incorrectly required RLSD to change advantages even for a zero-variance GRPO group. The actual contract is the opposite: token reweighting must not manufacture a learning signal when the group advantage is zero. The fixture assertion was corrected to require a change only for the mixed-reward positive control and to preserve zeros in the negative control; production code and the RLSD rule were not weakened. Reusable check: pair every mechanism-positive test with a zero-signal negative control through the same production path.

## Proposed fair pilot budget — not frozen for execution

If/when a runnable fixed training pool is restored, a bounded starting budget matching the prior short-run scale is:

| Arm | Seed | Updates/run | Tasks/update | Rollouts/task/update | Rollouts/run |
|---|---:|---:|---:|---:|---:|
| A: candidate + GRPO | 17, 41 | 5 | 4 | 4 | 80 |
| B: candidate + Hindsight | 17, 41 | 5 | 4 | 4 | 80 |
| C: candidate + Hindsight + RLSD | 17, 41 | 5 | 4 | 4 | 80 |

Total: 6 runs, 30 optimizer updates, 480 student rollouts. With the prior Task16 generator limits (up to four turns and 256 generated tokens per request), the coarse student-generation ceiling is 491,520 tokens across all arms; actual usage must be recorded and matched by per-arm request/token caps. Hindsight would add up to 320 per-trajectory critic requests if the same lifecycle is retained; C would score the generated action-token sequences with the teacher. Teacher forward-batch count depends on the actual worker batching and must be measured, not guessed.

The four-task Task16 pool is a possible fixed *training* pool, but it had been outcome-screened as mixed under an earlier Qwen3-8B pilot and its server root is now absent. It is not an evaluation pool. The 10 Task97 IDs are SFT training tasks and the JSONL itself cannot substitute for an online environment. No choice between these pools is frozen here because neither currently has a verified, runnable environment bundle under this task's no-Docker boundary.

The old launcher `scripts/run_task16_one.sh` is **not** a valid command for this experiment: it expects the missing Task16 root/configs and the old Qwen3-8B resolved configs. The current config materializer can accept an explicit model path, but producing a runnable command without a frozen `train_data` artifact and environment identity would be misleading. Therefore exact launch commands and resolved-config hashes are **NOT FROZEN**; no training command was issued.

## Go/no-go and next authorization gate

**NO-GO now.** The CPU mechanism positive control passed, but the live online training pool, runnable A/B/C configs, candidate-model load test, and exclusive GPU reservation are not established. No GPU authorization is implied by the idle-looking snapshot.

Before a separate GPU request can be reviewed, freeze: (1) the exact fixed online task/environment bundle and its relation to Task97/DEV40; (2) a new A/B/C runner/config set with the same candidate tree SHA, seeds, ordered task schedule, optimizer and rollout/token budgets; (3) Critic and Teacher model identities and per-call limits; (4) model-load/one-update engineering smoke identity and output caps; (5) fresh exclusive GPU and disk reservation; (6) a result protocol that labels DEV40 as repeatedly observed development evidence and reports any independent task evaluation separately. The smoke itself and any training still require separate explicit authorization.

## Execution record

- Task157-E1/Docker Canary: paused; no Docker command was run in this task.
- Model load / forward / generation / optimizer / evaluation: not run.
- New training/evaluation Claim: not created.
- Historical Task120 and Task115 failures/one-shot states: unchanged.
- Recommendation: resolve the online training-pool/config identity first; then submit this `NO_GO` report for a separate GPU-pilot decision, without treating the model-free positive control as training readiness.
