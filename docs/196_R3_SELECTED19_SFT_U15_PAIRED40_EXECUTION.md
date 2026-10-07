# Protocol196 — R3 selected19 SFT U15 and paired 40-key endpoint

Status: **new independent execution identity; model activity is not yet authorized by this document alone**. Protocol193 and Protocol194 remain permanently closed. Their claims, logs, roots, and assets are immutable and are never resumed, edited, overwritten, or reused as weights.

## Research question and scope

Test whether the already frozen selected19 text-reconstructed, action-only demonstrations can train the exact Qwen3-8B under the fixed N20 SFT recipe, then compare the resulting U15 checkpoint on the exact same 40 paired endpoint keys as the already sealed BASE. This is a single-seed, in-pool, preliminary supervision diagnostic. It is not a credit-method comparison, held-out/generalization claim, causal attribution, significance test, or model-capability claim.

The handoff taskbook `2026-10-07_R3端到端自主执行任务书.md` authorizes this independent successor protocol and autonomous progression through its gates. A new scoped production authorization may be sealed only after its stated prerequisites. This protocol never reopens a prior protocol or claim.

## Frozen scientific contract

The following are immutable and must be validated against the frozen manifest/config hashes before any production claim:

- Exact fresh Qwen3-8B at `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`; no prior attempt checkpoint.
- The already frozen selected19 JSONL and manifest; no resampling or reward-based selection.
- Text-reconstructed serializer, action-only labels, and no observation supervision.
- Seed 17; 3 epochs; 19 examples; 57 example presentations; 16,029 active action-label tokens per epoch and 48,087 token presentations total.
- Effective global batch 4; exactly 5 optimizer updates per epoch and 15 total.
- AdamW, constant LR `1e-6`, betas `(0.9, 0.999)`, epsilon `1e-8`, weight decay 0, max grad norm 1.
- FP32 parameters/optimizer state; BF16 forward/backward/reduce; FULL_SHARD with CPU parameter offload; `use_orig_params`; non-reentrant gradient checkpointing; FlashAttention2; `expandable_segments:True`; compiled pinned Qwen3 RMSNorm.
- Eight-rank execution; ranks 0–3 retain the four real scheduled rows in the same order; ranks 4–7 are explicit zero-loss pads. Preserve final-batch padding and the exact global active-action-token mean. No packing, truncation, extra rows, or updates.
- FSDP natural child wrap units are exactly Qwen3Attention and Qwen3MLP. Protocol196 named loader/wrap functions are aliases/adapters over the same already qualified P194 numerical implementation; no algorithm, dtype, parameter, loss, optimizer, or wrap-topology change is permitted.
- Final-only U15 export; no intermediate checkpoint selection or evaluation.
- The same frozen N20 endpoint manifest: 20 task IDs × 2 slots = 40 keys, with exact task/container/source/verifier/seed bindings. The same-interface BASE remains its already sealed 22/40 result.

The source/data identity is deliberately two-layered: `training_manifest.json` and `paired_n20_endpoint_manifest.json` bind historical data/evaluator source commit `35cd6df836a0ded088a5f9dc01c8762868f8e60a`; Protocol196 source identity is its separate research-branch commit and per-file SHA256 inventory. Never compare the historical `r3_execution_commit` to Protocol196 `HEAD`.

## Isolated roots and immutable predecessors

Protocol196 uses only its new status and run roots:

- status: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol196_20261007`
- training: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol196_selected19_seed17_3epoch`
- endpoint: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol196_u15_seed17_eval40`

These roots must be absent at their respective first-use gates. Preserve the P193 and P194 roots and claims; in particular, P194 Gate E claim SHA256 `d77643955976664ffe7c290ac423113e12752af61cd0d842ffb143b27c3d3b32` and claim-attestation SHA256 `802713c774f8945f9bd62400cc209b32103ed7f6b13643fa99164e7e9a4b2f5a` must remain unchanged. P194 stopped before dispatch; no P194 model load, training, or endpoint may be inferred from its claim.

The only permitted remote host is `lh4090-node031`, using pinned Python `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14). GitHub main is not the execution source; use the clean Protocol196 research branch, exact source SHA inventory, and reverse-fetch verification. Do not update main or touch dirty/stale checkouts.

## Gate sequence

### Gates A–D — model-free qualification and source seal

1. **A: source and regression.** Run the full pinned-Python suite and compile set, including actual producer→validator→supervisor→harmless-child dispatch, actual CLI argument parsing, one-shot rejection, ack-loss/reconnect and nonzero-child cases, output/path/hash/process/disk/GPU fault injection, and load/training/export/endpoint command/environment/marker contracts. Gate D must invoke the supervisor's actual four-case tmux self-test (`success`, nonzero child, disconnect/reconnect, and accepted-then-ack-lost); all must prove one execution and duplicate rejection. Record total/pass/skip/fail counts; a skipped test prevents Gate A–D qualification. Regress scientific-field parity, exact row schedule, zero-loss padding, action mask, 15-update arithmetic, duplicate manifest keys, and rejection of P193/P194 claims. Test-only stand-ins must never be a production bypass.
2. **B: real-path CPU/Gloo rehearsal.** On `lh4090-node031`, run `scripts/r3_protocol196_executor.py gate-b-gloo-rehearsal`. The executor launches the actual pinned Python `torch.distributed.run --standalone --nnodes=1 --nproc_per_node=8` path with `CUDA_VISIBLE_DEVICES=""`; it requires Gloo, ranks 0–3 mapped to the four frozen real rows, ranks 4–7 mapped to explicit zero-loss pads, the exact per-rank active-token schedule, global-token-mean gradient parity, one synthetic SGD update parity, and every model/runtime counter at zero. It preserves raw command output and atomically writes the source-bound Gate B JSON only after validation.
3. **C: exact Qwen3 meta-wrap sizing.** On the same host and pinned runtime, run `scripts/r3_protocol196_executor.py gate-c-meta-audit`. The executor launches the exact meta-wrap audit with CUDA hidden; it requires the frozen config hash, meta-only parameters, 36 Qwen3Attention and 36 Qwen3MLP units, no checkpoint reads/CUDA/forward/optimizer/endpoint/teacher/critic activity, and exact source hashes. It preserves raw output and atomically writes the Gate C JSON only after validation. This is meta construction only, never an actual model load.
4. **D: exact-source/reverse qualification.** After B and C have produced their raw logs and validated JSON, run `scripts/r3_protocol196_executor.py gate-d-tests`. It compiles the entire exact-source Python inventory, runs the full pinned-Python unit suite with **zero skips**, and invokes the actual four-case tmux supervisor self-test. Record total, passed, skipped, and failed counts. Seal Gate A–C plus exact input/source hashes on the Protocol196 branch. Verify from GitHub by full commit and per-file bytes, then commit a reverse-verification receipt and verify that receipt itself from GitHub. Fresh remote host/process/GPU/disk audit: 8 idle RTX4090s, no related training/evaluation, new roots absent, exact 12 model-file inventory, P193/P194 evidence unchanged, and projection `free − 50,000,000,000 >= 1,100,000,000,000` bytes. No cleanup to pass.

Any ordinary engineering defect before a claim may be narrowly repaired, tested through the affected real path, and resealed. Scientific changes, missing/changed frozen inputs, uncertain claim state, or any consumed production claim are terminal for that stage; no retry/resume/new root.

### Gate E — one exact-model load-only check

Only after A–D are sealed and their GitHub reverse-verification receipt is present in the fetched source tree, run Gate E once. It may load the exact 12 inventoried model files on eight ranks and construct the exact FSDP wrap tree. It must not load a tokenizer or training data, run a forward/backward/generation, construct or step an optimizer, call teacher/critic, or evaluate. Require 8/8 ranks to exit normally, exact source/config/model hashes, 36 attention + 36 MLP child units, and at least 6 GiB free per GPU after wrapping. Then verify all GPUs/processes return idle, both production run roots remain absent, disk projection remains above guard, and Gate E evidence is committed and reverse-verified; commit and reverse-verify the receipt as well.

Gate E proves only model load/wrap memory fit; it does not prove long-sequence training fit.

### One fresh U15 training claim

After Gate E closeout and reverse verification, the model-free sealer must freshly audit the Gate E pass, both earlier reverse receipts, frozen inputs, source/config, preserved P193/P194 evidence, roots, host, GPU, and disk before creating one Protocol196 execution binding and one narrowly scoped authorization for a single fresh SFT plus its single frozen endpoint. Commit those exact bytes, fetch GitHub again, and byte-verify both authorization and binding plus a reverse-verification receipt. Only after the receipt is itself committed, reverse-verified, and installed in the clean server checkout may the model-free training preflight/READY attestation run. Training uses a durable exclusive claim with retry/resume disabled; after claim, any failure is terminal.

Require exactly 15 ordered finite optimizer updates; 57 example presentations; 48,087 active action-label token presentations; final-only U15 export; eight successful rank-local model-load attestations; no training generation, teacher, critic, or endpoint calls. Record per-update sample order, real/pad rows, active-token denominator, loss, raw/clipped gradient diagnostics, LR, optimizer count, wall time, and per-rank peak memory. Large but finite raw diagnostics alone are not a failure criterion.

### Export, compatibility, and one fixed endpoint

Validate the U15 export inventory, all file hashes/shapes/dtypes/finiteness, exact model/tokenizer/config identity, and model-free loadability. Keep the original export immutable; compatibility is a separately hashed copy/metadata adaptation with identical tensors.

Only after training/export and endpoint preflight are sealed, execute the frozen 40-key endpoint once. No optimizer, teacher, or critic actions; no extra keys, seeds, judge model, or retries. Preserve each raw response before aggregation. Record key identity, model hash, parser/termination, turns, request count, verifier reward, timeout/runtime failure. Infrastructure failures are not reward zero and are not retried.

If endpoint aggregation code alone is defective, repair it offline from the unchanged 40 raw rows and frozen verifier; never call the model again or infer missing outcomes.

## Result seal and stop

Seal U15 training/export, exact 40-key canonical endpoint, same-key BASE/SFT paired rows, base-only/SFT-only/both-pass/both-fail counts, task-level summaries, parser/runtime/timeout distribution, cost/wall-time/memory diagnostics, all hashes, and GitHub/server reverse verification. Report SFT `x/40`, BASE `22/40`, the percentage-point difference, and limitations. Two slots per task are paired observations, not 40 independent tasks. Results remain single-seed, N20, in-pool preliminary; do not claim held-out generalization or significance.

After `R3_SELECTED19_U15_AND_PAIRED40_SEALED`, stop. Do not start R4, another seed, credit experiments, blind, Terminal-Bench, extra model calls, or cleanup.
