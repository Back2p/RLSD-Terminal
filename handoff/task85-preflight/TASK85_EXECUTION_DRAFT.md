# Task85 execution envelope — draft for review only

**Status: NOT AUTHORIZED.** This is a bounded preparation draft, not a model
call permit, launcher authorization, protocol, or run claim. Do not launch from
this file.

## Scientific question and invariant

Verify the production GRPO training loop's evidence path on the Task83 V2
Qwen3-8B merged-SFT initialization, without testing a new hyperparameter or
claiming capability improvement. Hold model initialization, frozen Task83
configuration, sampling, prompt/task data, optimizer, TP/SP topology, and GRPO
algorithm fixed. No Hindsight, RLSD, endpoint evaluation, or extra update.

## Proposed bounded sequence

1. **Pre-model:** seal an exact composed runtime inventory: Task83 V2 source and
   task-specific overlays + the Task84-R2a candidate from GitHub commit
   `0fc6acaa0bbcd659696102bfc952789320bee55d`; bind every source file, Python
   distribution/container image, tokenizer/template, model initialization,
   config, manifest, and launcher SHA. Run the complete 64-case CPU suite and
   actual-runtime model-free checks.
2. **Freeze data:** create and hash explicit ordered B0 and B1 manifests,
   each with four unique task IDs × four rollout slots. Do not select tasks by
   reward. Preserve task family/order constraints from the approved pool.
3. **Resource gate:** immediately recheck 8×4090 UUIDs, compute PIDs/owners,
   available RAM/disk, external/container reservations and the numeric storage
   floor. No cleanup to satisfy a floor. Obtain a fresh resource snapshot.
4. **Only after separate authorization:** one fresh initialization; B0 exactly
   16 rollouts; validate G1 identity/action-span/mask and G2 old/current/
   reference probability alignment before the sole optimizer step; perform
   exactly one U1; validate update/parameter-delta and policy→vLLM evidence;
   B1 exactly 16 fresh rollouts using the asserted new policy version; validate
   G4; stop before any second optimizer, endpoint, or further experiment.
5. Seal evidence and report; never resume/retry after a consumed one-shot claim.

## Frozen reference settings to preserve

Use the Task83 V2 sealed resolved config as the source of truth, identified by
canonical SHA256
`c5dcd6c813073c848108ec7cf501b31bc6611a8daefa01fa2f81382ae3db8b26`. The
reviewed values include Qwen3-8B merged-SFT initialization, seed 17, H8, 4
tasks × 4 rollouts, temperature 0.7, top-p 0.95, 4096 generation tokens per
turn, 36,608 prompt-token limit, TP4/SP2, LR `1e-6`, KL coefficient `0.001`,
and the Task83 optimizer/reduction settings. No value may be reconstructed
from this summary if it differs from the sealed config.

The exact B0/B1 task IDs, split/order, initialization tree hash at launch, and
runtime image must be bound in fresh manifests before execution. This draft
does not choose them.

## Evidence gates and fail-closed stops

- **G0 source:** all composed source/runtime/config/tokenizer/model hashes
  match their frozen manifests; no unexplained file/path discrepancy.
- **G1 identity:** actual rollout prompt/response IDs, independently mapped
  action spans, loss masks, context, and training input identities agree.
- **G2 probability:** old/current/reference logprob arrays exist, align by
  rollout UID/turn/token position, and are finite; sampling-vs-training
  distribution semantics are explicitly recorded without changing them.
- **U1:** exactly one applied optimizer step; pre/post global parameter
  evidence is collected without requiring every FSDP shard to change.
- **Sync:** distinguish payload ACK, manager version, and resident-weight
  proof; do not add an unapproved model forward to manufacture evidence.
- **B1:** 16 fresh rollouts only after sync; assert policy version and no UID
  reuse. No second optimizer step.
- Stop on any missing/mismatched identity, nonfinite/misaligned probability,
  unexpected forward/step/call count, runtime-source drift, ownership
  ambiguity, insufficient storage, exceeded resource/time cap, or missing
  durable evidence. Preserve the scene; no retry or resume.

## Resource budget: open items

Reference topology is 8×RTX 4090 (TP4/SP2 as recorded in Task83). Current
preparation observed 528.3 GB available RAM and 929.3 GB available disk; these
are not peak projections. Task83's five-update export occupied 32.78 GB, but
Task85's one-update checkpoint/log peak has not been measured. The candidate
allows up to 1,048,576 generated tokens; per-token JSON expansion and runtime
temporary files need a conservative byte estimate. Freeze a numeric disk
guard before authorization; if using a 1 TB decimal floor, the current snapshot
is short by about 70.7 GB. Do not delete or clean unrelated/historical data.

## Explicitly excluded

No new model or tokenizer weights, no training/evaluation now, no endpoint,
no Hindsight/RLSD, no LR/KL/temperature/sampling/optimizer/topology changes,
no second update, no retry/resume, no cleanup, no blind or Terminal-Bench, and
no automatic authorization creation.
