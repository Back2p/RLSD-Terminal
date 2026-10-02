# Protocol 186 — R3 Attempt04 Compiled-RMSNorm One-Shot Recovery

Date: 2026-10-03 (Asia/Shanghai)

## Research-line purpose

R3 remains the first active item in the October 2–11 two-week line: test whether the already frozen, text-reconstructed N20 demonstrations are learnable under the bounded Qwen3-8B SFT pipeline. This is a single-seed, in-pool diagnostic, not a credit-method comparison, held-out generalization test, significance test, or model-capability bound. Attempt01/02/03 OOMs are engineering outcomes, not negative SFT quality results. The paired BASE result remains 22/40; no SFT endpoint is available until this protocol completes.

The user has delegated routine engineering and run-readiness decisions for this goal. This protocol authorizes exactly one new, isolated attempt04 after every gate below passes. It does not reopen or retry attempt03.

## Incident boundary

Protocol185 permanently closed attempt03 after all four ranks loaded Qwen3-8B and rank1 OOMed on the first training forward at `post_attention_layernorm`, before any optimizer update. Preserve its `RUN_STARTED`, four rank attestations, launcher log, and closeout unchanged. Do not resume, overwrite, reuse weights, or write into the attempt03 roots.

The model-free diagnostic isolated the eager RMSNorm forward's large FP32 intermediates. Compiling the unchanged installed method reduced isolated peak allocation by 91.5–124.3 MiB for the failing and maximum frozen sequence lengths. A subsequent four-rank synthetic FSDP preflight covered 36 decoder-layer-shaped blocks and 72 distinct RMSNorm module instances, observing two compiled graphs across the two sequence lengths, finite backward, and no per-module graph explosion. This supports one bounded test; it does not establish that a complete 8B training step fits.

## Only runtime intervention

Before loading weights in each of the four training ranks, install:

```python
Qwen3RMSNorm.forward = torch.compile(
    original_Qwen3RMSNorm_forward,
    fullgraph=True,
    dynamic=True,
)
```

The installed Transformers `modeling_qwen3.py` must match SHA256 `c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff`. Do not edit the method body, weight values, normalization epsilon, model/config, attention implementation, trainer source, or numerical tolerance after this freeze. The compile patch is a runtime kernel transformation: it preserves the mathematical expression but is **not bit-identical** in BF16. Its numerical differences must remain within the predeclared model-free limits in the preflight evidence.

The existing `flash_attention_2` backend and `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` setting from attempt03 remain unchanged. The compiled patch applies only to SFT training; endpoint evaluation returns to the exact BASE/default allocator and attention profile.

## Frozen scientific fields — unchanged

- Model: exact inventory-bound `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.
- Data: the exact selected 19-example manifest and `selected19_sft.jsonl`; no replacement, rebalance, or re-tokenization.
- Seed 17; three full deterministic epochs; effective global batch 4; exactly 15 updates and 48,087 action-label presentations.
- AdamW, constant LR `1e-6`, betas `(0.9, 0.999)`, epsilon `1e-8`, weight decay 0, gradient clip 1.0.
- FP32 parameters/optimizer state; BF16 forward/backward and gradient reduction; FULL_SHARD FSDP; CPU parameter offload; non-reentrant activation checkpointing; no packing or truncation; final-only U15 export.
- Paired endpoint: same frozen 40-key manifest, task/slot/seed mapping, evaluator, verifier, timeouts, decoding and source/SIF identities. No endpoint-based checkpoint selection.

Required immutable identities: training JSONL `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507`; training manifest `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336`; endpoint manifest `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4`; model inventory `3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d`; model config `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`; R3 source commit `35cd6df836a0ded088a5f9dc01c8762868f8e60a`.

### Prelaunch manifest-hash binding correction

The first attempt04 `train-preflight` invocation stopped before any attempt04 status/run root or model activity. The executor and this document contained the same malformed 63-character training-manifest digest. The actual frozen manifest bytes, the tracked copy, and the already sealed `sft_train_preflight.json` all agree on the 64-character identity above. Protocol186 permits correction of a prelaunch engineering defect; only this digest literal is corrected. The selected examples, JSONL, manifest bytes, configuration, and all other scientific inputs remain unchanged. The rejected invocation is recorded in `docs/evidence/r3_text_reconstructed_20261002/sft_attempt04_compiled_rmsnorm/prelaunch_manifest_hash_gate_rejection.json`.

After that correction, the pinned-host preflight and immediate trainer launch audit both passed. Their exact returned JSON is committed under `docs/evidence/r3_text_reconstructed_20261002/sft_attempt04_compiled_rmsnorm/live_prelaunch/`: `training_preflight.json` SHA256 `6ad9bff4d03e3c3d4ecdf0b523b176190432558244eff5519690d9f4ffb6d79d`, `attempt_binding.json` SHA256 `4f7960d5668813f8ad735fa85e6d59c9a03160883966951bd4944bb5af16c4a0`, and `training_launch_audit.json` SHA256 `4d276c30e86dcb7bb6a2fdf127aa1a47b81af6b92ee1e45da754b6f5540bfd93`. Both live audits report zero model loads/forwards, generation requests, optimizer updates, critic calls, teacher forwards, and endpoint trajectories.

## Gates before attempt04

1. **Preserve and verify:** exact attempt01/02/03 markers, attempt03 OOM log and four rank model-load attestations match the immutable hashes in the executor. Attempt04 training and endpoint roots, status evidence files, and model-load attestation directory are absent.
2. **Model-free tests:** run the R3 CPU suite and attempt04 executor suite; compile all R3 Python files. Confirm the worker installs the pinned compiled method before any model load and restores loader hooks exactly.
3. **Exact runtime preflight:** pinned interpreter, package set, source commit and trainer hashes match the frozen manifest. Re-run the 4-rank FSDP/activation-checkpoint synthetic preflight at lengths 3,903 and 5,269 with 36 blocks × 2 norms, finite forward/backward, at most two unique Dynamo graphs, and all predeclared output/gradient tolerances. No full model load, generation, optimizer, or endpoint activity.
4. **Frozen input/prelaunch gate:** rerun the trainer's real model-free preflight and launch audit with the attempt04 roots bound. Validate selected19, BASE's existing 40/40 seal, endpoint manifest, all SIF/source dependencies, exact scientific config, and no output collisions.
5. **Fresh host/resource audit:** `lh4090-node031`; eight RTX4090; no related process; all GPUs idle; no attempt04 marker/root; attempt01/02/03 evidence unchanged. Recalculate the trainer's storage estimate and require projected free space after the 50 GB reserve to remain at least 1,100,000,000,000 bytes. Do not clean up or reclaim unrelated data to pass.
6. **Seal before dispatch:** commit the protocol, tests, exact executor, and model-free evidence on the isolated research branch; push that branch and reverse-fetch/hash-check the commit and all executable bytes. Materialize the exact executor and unchanged pinned source files to the server; verify all hashes. Repeat the immediate GPU/process/disk/root check immediately before launch.

Any failed gate means no model activity. Correct only a prelaunch engineering defect, re-run the model-free suite and all affected gates, and keep a complete failure record. The actual attempt04 one-shot is consumed once its training command is dispatched; any failure after dispatch, `RUN_STARTED`, model load, or forward permanently closes attempt04. No attempt05, resume, alternate kernel, retry, or scientific-field change is allowed under this protocol.

## One-shot training, then paired endpoint

Launch exactly one four-rank training command using the pinned interpreter via `python -m torch.distributed.run`, with `--max_restarts=0`. Each rank must attest before the first training forward: exact Qwen3 source hash; compiled method active; `fullgraph=True`, `dynamic=True`; exact model config and FlashAttention-2; 36 Qwen3 decoder layers / 73 RMSNorm modules; and the same `RUN_STARTED` digest.

If training finishes, require 15/15 ordered finite update rows, 48,087 active action-label presentations, no intermediate checkpoint, a valid final-only U15 export, model-free safetensors/index/config/loadability validation, and four matching per-rank runtime attestations. Fsync a training completion seal. If any condition fails, preserve the evidence and stop; do not retry.

Only after that seal, run the frozen paired endpoint once against the same 40 keys using the BASE/default runtime profile. Require 40/40 canonical task/slot/seed identities and a valid endpoint seal; record success count, generation requests, parser failures, runtime failures, timeouts, mean turns, and zero endpoint optimizer/critic/teacher counts. If endpoint execution fails after its root is claimed, do not retry.

## Authorized scope and stop line

This protocol authorizes only: the model-free qualification, exact bundle transfer/verification, one fresh attempt04 SFT training run, U15 export/loadability validation, and one frozen paired 40-trajectory endpoint if training fully seals.

It does not authorize another attempt, another seed/LR, extra epochs, checkpoint selection, LoRA, credit methods, stronger teacher, pool expansion, blind, Terminal-Bench, Batch3, unrelated cleanup, or changes to any scientific field. After a paired result is sealed—or any consumed one-shot failure—stop and report. Interpret the result only as a single-seed N20 in-pool preliminary diagnostic about this exact demonstration/pipeline combination.

## Attempt04 final closeout — dispatched transport failure, fail closed

On 2026-10-02 at `2026-10-02T17:16:19.721380+00:00`, the single authorized attempt04 training command was dispatched once. The SSH client then exited `255` with `Connection to 120.221.130.26 closed by remote host.` The immutable remote `RUN_STARTED.json` was preserved and copied byte-for-byte; its SHA256 is `9236b6be4fa1e64ee186af4df284f2734e1d8fb6770bb13304a79faeecc83a30`. Exact failure record SHA256 is `c1461718435138d4887329f71bec8482f1e4f66c155542df49314bb6ba54e820`; it and the follow-up audit details are recorded in [`attempt04_dispatched_ssh_failure.json`](evidence/r3_text_reconstructed_20261002/sft_attempt04_compiled_rmsnorm/dispatched_failure/attempt04_dispatched_ssh_failure.json).

The immediate read-only audit at `2026-10-02T17:22:58Z` confirmed the remote run root contains only `RUN_STARTED.json`; no rank model-load attestations, update metrics, completion/export seal, or endpoint root exist. The Protocol186 pre-dispatch durable counters were zero. In the post-dispatch evidence, generation, optimizer, critic, teacher, and endpoint counts remain unrecorded as activity (no corresponding outputs or completion rows); whether a model load/forward briefly began is **not established** by durable rank attestations, so it is not asserted as a verified zero. A later read-only host snapshot found no matching training process and all eight GPUs at 0 MiB used. Disk: free `1,314,166,820,864` bytes; reserve `50,000,000,000`; projected `1,264,166,820,864`; guard `1,100,000,000,000`; margin `164,166,820,864` bytes.

Disposition: the Protocol186 one-shot was consumed at dispatch and attempt04 is permanently closed. No retry, resume, attempt05, endpoint evaluation, cleanup, or scientific input change is permitted under Protocol186. The paired endpoint score is **NOT AVAILABLE**, not 0/40. The research objective is therefore not achieved by this attempt; any future execution requires a separately authorized protocol.
