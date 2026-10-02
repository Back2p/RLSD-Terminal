# R3 delegated research decision — 2026-10-02

## Authority and scope

The user explicitly delegated the decision to authorize and choose the next
action on 2026-10-02. Accept R3 as a new text-reconstructed, N20 in-pool
supervision diagnostic. Earlier local drafts requiring a separate human
decision on these semantics are superseded by this decision. Protocol178
remains COMPLETE / STOP; no historical TASK04 attempt is reopened.

Authorize data preparation, implementation, and one bounded paired SFT/BASE
experiment once the actual executable interfaces and resource checks pass.
The executor decides routine engineering details and gate readiness without
requesting another approval. This is not a claim that those gates already pass.

## Two-week question and priority

The September 28–October 11 research window asks whether the lack of stable
gains comes from optimization, insufficient usable supervision, or model/tool
capability. Training-length and measured LR results already exist; another
round of historical parity searching does not resolve the supervision question.
R3 is now first priority. R4 isolated-runtime preparation is second, after this
paired diagnostic; no stronger-model load or external data transfer is included.
No HIGH, credit sweep, extra seed, pool expansion, blind, or Terminal-Bench run.

## Chosen bounded scientific design

- Pristine exact Qwen3-8B, training seed 17, full-parameter SFT; no LoRA switch.
- Keep the exact selected 19 demonstrations and their original action labels;
  do not replace the missing twentieth task or rebalance the 15/2/1/1 sources.
- Shared text-reconstructed prefix with `add_generation_prompt=False` and
  `template_default_no_override`; no claim of historical full-token replay.
- Three complete epochs: 57 example presentations and 48,087 action-label
  presentations. This modest exposure is a diagnostic choice, not an optimized
  SFT recipe or an equal-compute comparison to RL.
- Effective batch four examples, with an explicit final three-example batch
  each epoch: five updates/epoch, exactly 15 updates. No padding by duplicated
  examples. Shuffle each epoch deterministically from seed 17.
- AdamW, LR 1e-6 constant, betas (0.9, 0.999), epsilon 1e-8, weight decay 0,
  gradient norm clip 1.0. Store parameters and Adam moments in FP32; use BF16
  forward/backward compute and gradient reduction, upcasting gradients before
  the optimizer step. No warmup or LR sweep.
- Causal next-token cross entropy, normalized by the total active action-label
  count of the entire effective batch across accumulation and ranks, not by
  averaging differently sized microbatch means. Prompt/observation/padding
  labels ignored. No sequence truncation or packing across demonstrations.
- Final-only export after update 15; no endpoint-driven checkpoint selection.
- New zero-update BASE and final SFT each evaluate the same frozen N20 40 keys.
  Use a new per-task/slot seed mapping `830000 + n20_task_order * 10 + slot`
  (task order 1–20; slot 0/1), after confirming none overlaps earlier evaluation
  manifests. Seal exact decoding/evaluator/runtime/SIF identities before calls.
  Historical BASE 22/40 is context, not the paired causal control.
- Report 20 task-level paired results, 40 trajectory outcomes per condition,
  parser/runtime/timeouts and generation counts. Separately report the 19
  demonstrated tasks and the one without a demonstration, without calling the
  latter a generalization benchmark.

## Implementation acceptance before model activity

1. Persist a reproducible model-free preflight and immutable selected19 data
   manifest, with exact task/rollout/update/sample joins and source hashes.
2. Wire real training and every-turn inference paths, not only a mock callback;
   test causal label shift, action-mask loss, distributed normalization and
   19-example partial-batch accounting. Preserve the pinned historical runtime.
3. Seal the scientific configuration, paired endpoint manifest and source
   revision. Validate current task→Parquet→symlink→SIF dependencies without
   deleting or changing historical assets.
4. Fresh process/GPU audit and conservative peak storage reservation must leave
   at least 1,100,000,000,000 bytes. Include export temporary copies and any
   optimizer checkpoints in the peak calculation. No cleanup to pass this gate.
5. Launch only after executable preflight passes. An actual model-consuming
   failure is preserved and assessed, never silently retried or replaced.

## Live snapshot and current execution state

Fresh read-only SSH audit at 2026-10-02 08:37 UTC confirmed `lh4090-node031`,
no matching TASK03/TASK04/R3 process, no R3 output root, and all eight RTX4090
at 0 MiB allocated (one at 2% utilization, the rest at 0%). `/mnt/data` had
1,314,323,877,888 bytes free. After the frozen 50 GB reserve, projected free
space is 1,264,323,877,888 bytes, 164,323,877,888 bytes above the 1.1 TB guard.
The pinned venv reports Python 3.12.14, PyTorch 2.7.0+cu128, Transformers
4.53.0, safetensors 0.5.3, vLLM 0.9.2, PyArrow 20.0.0, and tokenizers 0.21.2.
Preserve unrelated services; do not stop them or reclaim historical assets.

Local and remote implementations have 32/32 R3 CPU tests passing and six R3 Python files
compile. A read-only seed-overlap audit scanned 566 JSON and 173 JSONL evidence
files, found 44 prior unique evaluation seeds, and found no overlap with the
40 proposed R3 seeds. One malformed historical JSON copy is allowed only by
its exact path, byte count, and SHA256; any other malformed JSON or JSONL
evidence fails closed. Remote tokenizer/data preflights from earlier preparation remain
supporting evidence, not a pass for the new trainer/evaluator integration. No
R3 data pack, paired manifest, training, or endpoint has run on the server;
model/generation/update/critic/teacher/evaluation counters remain zero. The
first remote materializer invocations exposed a missing shared canonical JSON
SHA helper and a check comparing the nested survivor digest with the full
execution-manifest object, both before writing any output. The helper and exact
nested raw/canonical hash checks were added, and the repaired pinned-runtime
suite passes 32/32. The local
full-suite attempt was incomplete because optional test dependencies are
absent and one archived test references a missing historical helper; no
dependencies were installed.

## Decision after results

Positive paired SFT change supports learnability under this particular direct
supervision and input pipeline, not supervision as the sole historical cause.
Null/negative change does not establish an 8B ceiling: inspect fit/loss and
runtime diagnostics, then prioritize an independent stronger-model reference.
Do not automatically increase epochs or restart credit experiments based on
the endpoint. Complete this result before choosing the next GPU experiment.
