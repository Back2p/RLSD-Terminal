# Protocol187 — R3 Selective-Logits Text-Reconstructed SFT Attempt05

Date: 2026-10-04 (Asia/Shanghai)

## Research-line objective and interpretation boundary

This protocol continues the Oct 2–11 two-week research line: test whether the already frozen, text-reconstructed N20 demonstrations are learnable by the bounded Qwen3-8B SFT path, against the already sealed same-interface BASE condition. This is one single-seed, in-pool diagnostic. It is not a credit-method comparison, held-out generalization result, significance test, or estimate of the model's general capability.

The 19 frozen examples cover 19/20 tasks and have source-method skew (GRPO 15, Hindsight 2, Pure RLSD 1, Hindsight+RLSD 1). This is a property of the frozen pilot pool, not a balanced source-method design. The comparison asks whether this exact selected text supervision changes endpoint behavior; it cannot isolate which source method supplied a helpful example.

Protocol186 permanently closed attempt04 after its one-shot dispatch and SSH exit 255. The durable evidence does not establish whether a model load briefly began. Attempt05 is a **new, separately rooted protocol run**, not a retry, resume, continuation, or reuse of attempt04 state. Attempts01–04 and their evidence remain immutable. No prior weights or output roots may be reused.

## Frozen scientific inputs

- Model: exact inventory-bound `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`.
- Source commit: `35cd6df836a0ded088a5f9dc01c8762868f8e60a`; deployed runtime checkout must be detached at this exact base, with only the four allowlisted Protocol187 overlay files.
- Selected19 training manifest SHA256: `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336`.
- Selected19 JSONL SHA256: `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507`.
- Qwen3-8B model inventory SHA256: `3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d`.
- Model config SHA256: `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`.
- Paired N20 endpoint manifest SHA256: `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4` (20 tasks × 2 slots = 40 frozen keys, H8).
- BASE evidence is also pinned: summary `e82c11cab3d32e950a4b6b04842764c0c221120c3b483b81dd5b5b865cddefb3`; seal `28032839a7fa23d411fa4922cf6513248e0a0b4bdbb69c2efe2a4506a3042c1d`; trajectories `e81bab8576f086e6e4923d3c86c70a7c2248e03beb621a0daa05fde30c7cb619`; assistant outputs `a86a6b996ff593ba99322cc671aa986fd1a6f4021c532793b0555c58bdaeb50c`.
- BASE remains 22/40 (55.0%), 270 generation requests, 20 parser-failure events, zero runtime failures/timeouts. These are paired, in-pool, single-seed preliminary results.
- Exact frozen optimizer/data configuration remains the original manifest configuration: seed 17; 3 epochs; effective global batch 4; 15 optimizer updates; 48,087 action-label presentations; AdamW, constant LR `1e-6`, betas `(0.9,0.999)`, epsilon `1e-8`, weight decay 0, max grad norm 1.0; FP32 parameters/optimizer state; BF16 forward/backward and gradient reduction; FULL_SHARD FSDP with CPU offload; non-reentrant gradient checkpointing; no sequence packing/truncation; final-only U15 export.
- Existing attempt04 runtime profile is retained: `flash_attention_2`, `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`, and the pre-load `torch.compile(fullgraph=True,dynamic=True)` wrapper over the unchanged pinned Qwen3RMSNorm implementation (`modeling_qwen3.py` SHA256 `c65e07bf21e00faee9b53d8599b5bfd4608174597320f359e0aa714e80ff51ff`).

The frozen training manifest, JSONL, model inventory/config, endpoint manifest, source/SIF identities, prompt serialization, labels, optimizer, schedule, sampling, seed, and task set are not regenerated or edited. `execution_manifest_protocol187.json` is a separate operational binding sidecar; it does not replace or modify the original training manifest.

## Sole runtime optimization and equivalence boundary

The only new training-compute optimization is selective Qwen3 LM-head projection. The helper selects exactly the active positions in the already-causally-shifted `labels[1:]`, passes those positions through the pinned Qwen3 `logits_to_keep` API, computes summed cross-entropy over exactly those non-ignored action targets, and leaves the existing global active-token normalization unchanged. No prompt token, target label, row, batch, optimizer step, or scientific field changes.

The exact helper was compared against full logits on the pinned remote Transformers 4.53.0/Torch 2.7.0 environment using a tiny randomly initialized Qwen3 model: four CPU cases (mixed/empty supervision × FP32/BF16 autocast), eight synthetic forwards total, loss and selected logits matched within predeclared numerical tolerance, and observed parameter-gradient max absolute difference was 0. This is a model-free implementation-equivalence check. It does **not** prove full 8B peak memory, a successful training step, or endpoint efficacy.

The execution-binding sidecar is [`protocol187_execution_binding.json`](evidence/r3_text_reconstructed_20261002/manifests/protocol187_execution_binding.json): raw SHA256 `bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae`, canonical SHA256 `072138cf153a144a668442977b62c2932b6182a6241cbb0e9f45c4bdd7089912`. Runtime overlay SHA256s: trainer `4e11c82bd1327ab16d94d07a9eb6a09e870931c193df864e303b77b05a05ed4e`; selective-logits helper `104581cfbb9ded95c924a3f72fff619344f5b50b3e5ee9a3049e6bdb2dc5be02`; executor `ef80fbc561cd65a0c56607c7e4d21de383853b0b81e9ea8bfa4671691fdae10c`; job supervisor `2716260d2b4b5d6167752198deb972b5d622a37ce5ce7cd68e1dc9b382c62446`. These hashes are to be reverified after the research-branch commit and again on the remote source tree.

## Immutable attempt roots and one-shot boundary

Attempt05 uses only these new roots:

- Training: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_attempt05_selective_logits_seed17_3epoch`
- Endpoint: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_attempt05_u15_seed17_eval40`
- Active qualification status: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_sft_attempt05_selective_logits_qualification02`
- Preserved first model-free qualification evidence: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_sft_attempt05_selective_logits` (do not overwrite or remove)
- Operational data sidecar on server: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/data/execution_manifest_protocol187.json`

All were absent in the initial read-only server audit. Never remove or overwrite them if they appear. Preflight writes are exclusive, fsynced, and model-free. The training dispatch claim is a single-use boundary: once its claim is created, any failure or lost acknowledgement is resolved only by reading the supervisor status/evidence. Never submit again, resume, or create attempt06. The endpoint has its own one-shot claim, created only after a complete U15 training seal and CPU export-loadability check; after that claim, any failure is final and cannot be retried.

The exact executable source overlay allowlist in the remote detached-base checkout is:

1. modified `scripts/r3_train_sft.py`;
2. untracked `scripts/r3_sft_selective_logits.py`;
3. untracked `scripts/r3_sft_attempt05_executor.py`;
4. untracked `scripts/r3_sft_job_supervisor.py`.

All other executable source files are byte-identical to the frozen base. The base commit already contains the frozen Qwen3-8B inventory; it does not contain the paired endpoint manifest, which was committed later as a frozen evidence input. Materialize exactly [`paired_n20_endpoint_manifest.json`](evidence/r3_text_reconstructed_20261002/manifests/paired_n20_endpoint_manifest.json) at the same relative path in the detached worktree as a separate, regular non-symlink evidence file with SHA256 `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4`. This is not an executable source overlay and changes no runtime/scientific source; the executor independently enforces four exact executable source paths plus this one exact evidence path/hash, rejecting any other status entry. Tests, protocol, and binding generator remain outside the runtime worktree and cannot expand either allowlist.

## Gates before the one training dispatch

1. **Source and regression:** compile the exact runtime files under pinned Python 3.12.14; run the R3 unit suite, executor/supervisor model-free regression, Protocol187 input-binding regression, and selective-logits CPU equivalence preflight. Confirm module import does not import Torch/Ray/vLLM/Transformers before explicit test execution, does not load the frozen checkpoint, and has zero generation/update/endpoint activity.
2. **Frozen input binding:** regenerate the sidecar only after source hashes are final; require exact original manifest/JSONL/model-inventory/endpoint/base-evidence hashes above, base commit `35cd...`, unchanged canonical training-config hash `45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5`, and exact runtime source hashes. Copy the sidecar to the server exclusively and verify byte equality. Verify all eight frozen input evidence files are regular non-symlinks.
3. **Prior-attempt preservation:** verify immutable attempt01/02/03/04 markers and attempt03 diagnostics by the exact hashes in the executor. Attempt03/04 roots may contain only their historical `RUN_STARTED.json` file; preserve them unchanged. Ensure attempt05 status/run/endpoint roots and dispatch claims remain absent.
4. **Remote source deployment:** use a new isolated server-side checkout from the exact base commit; never use or modify old/dirty checkouts. Check out detached at `35cd...`, copy only the four allowlisted executable runtime overlay files plus the separately allowlisted frozen paired-endpoint manifest materialization, and require the exact status path/type set, runtime file SHA256s, and manifest SHA256. Source-tree/model-free tests run before any model import.
5. **Pinned runtime and host:** verify exact pinned interpreter/packages and Qwen3 source/config/inventory identities. On `lh4090-node031`, require eight idle RTX4090 GPUs, no related R3/TASK03/TASK04 process, no existing attempt05 output roots, and disk guard after the configured 50,000,000,000-byte reserve: projected free must remain ≥1,100,000,000,000 bytes. The frozen reservation estimate is 33,778,948,469 bytes, below the 50 GB reserve. Do not clean up data to pass.
6. **Real executor preflight:** run the exact server executor `preflight` and `launch-audit` paths. They must verify all inputs and the BASE 22/40 evidence before writing attempt05 model-free records, report zero model loads/forwards/generation/optimizer/critic/teacher/endpoint counters, and leave training/endpoint roots and claims absent. Recheck GPU/process/disk immediately before the one dispatch.
7. **One-shot dispatch:** commit and push this research-branch protocol/source/evidence, then reverse-fetch and compare exact hashes. Do not merge to `main`. Only after all gates pass, invoke `dispatch-training` once. A claim, child-start marker, or uncertain transport outcome permanently consumes the attempt.

Any gate failure before the claim permits only a narrow model-free engineering correction that preserves all scientific fields, followed by a complete rerun of affected gates and new hashes. Once the training dispatch claim is created, no source fix, retry, resume, alternate root, or attempt06 is allowed.

## Training and endpoint completion criteria

Training success requires exactly 15 ordered finite optimizer-update rows, 48,087 active action-label presentations over 57 example exposures, no intermediate checkpoint, complete exact-hash final U15 export, four matching rank attestations, and a fsynced completion seal. Any mismatch closes attempt05.

After full training seal only, run CPU-only safetensors/config/index/loadability verification on the final export, with CUDA/model-forward/generation/update/endpoint counters zero. Then rebuild and seal the frozen 40-key endpoint preflight. It must bind the exact same paired manifest and source/SIF/verifier identities as BASE, and have zero optimizer/critic/teacher/evaluation activity before dispatch.

Run the paired SFT endpoint once. Require 40/40 exact `(task_id, eval_slot, seed)` identities, a canonical endpoint seal, and report success `x/40`, model/generation request count, parser failures, runtime failures, timeouts, and mean turns. Before writing the outer attempt05 endpoint-completion seal, the executor reopens only regular non-symlink endpoint artifacts, verifies that the evaluator seal's summary/trajectory/assistant-output SHA256 values match the exact stored bytes, and cross-checks success count/rate, model calls, parser/runtime/timeout counts, mean turns, frozen manifest identity, and all zero non-training activity counters against `summary.json`. The executor's synthetic model-free regression accepts a valid completion and rejects trajectory tampering, summary-hash tampering, and summary/seal count disagreement. Endpoint optimizer, critic, teacher, blind, formal-evaluation, and Terminal-Bench counts must remain zero. Report only as single-seed N20 in-pool preliminary evidence; do not claim held-out generalization, statistical significance, or a causal credit-method effect.

After a successful sealed endpoint—or any consumed one-shot failure—commit/reverse-verify the terminal evidence on this research branch and stop. No R4, additional seed/LR, extra epoch, checkpoint selection, credit-method sweep, blind, Terminal-Bench, Batch-3, or unrelated cleanup is in scope.

## Initial read-only host snapshot (not the dispatch gate)

At `2026-10-03T17:34:39Z`, `lh4090-node031` reported 8×RTX4090, all 0 MiB used (GPU 7 at 1% utilization), no matching TASK03/TASK04/R3 process, and no unrelated tmux session except `docker_registry_proxy_20260901`, left untouched. `/mnt/data` free was 1,314,166,820,864 bytes; less the 50 GB reserve, projected free was 1,264,166,820,864 bytes, 164,166,820,864 bytes above the 1.1 TB guard. Attempt05 status/training/endpoint roots and Protocol187 sidecar were absent. Attempt04 RUN_STARTED SHA256 remained `9236b6be4fa1e64ee186af4df284f2734e1d8fb6770bb13304a79faeecc83a30`.

This snapshot is contextual only. All live gates must be repeated after exact bundle deployment and immediately before dispatch.

## Deployment package correction (preflight-only)

The first fresh detached-base deployment reached the exact executor preflight and stopped at `trainer.load_data()` because the frozen paired endpoint manifest was absent from the base commit's tree. This occurred before writing Protocol187 preflight/status records, creating a RUN_STARTED marker or run root, or importing/loading the target model. No generation, optimizer, endpoint, critic, or teacher activity occurred. The missing file is a frozen evidence input rather than runtime source; the allowlist above now explicitly permits only its byte-identical materialization at the original repository-relative path. The four executable overlay files and all scientific inputs/configuration remain unchanged. The failed staging checkout is preserved; the corrected qualification uses a new unique detached-base checkout and repeats all gates from the beginning.

## Pre-claim launch-audit correction — qualification02 namespace

The corrected detached-base deployment completed the real model-free `preflight` and wrote its `training_preflight.json` and `attempt_binding.json` to the original attempt05 status path. The subsequent exact `launch-audit` path stopped before writing its audit because the executor referenced `EXPECTED_BASE_ENDPOINT_EVIDENCE_SHA256` without defining it locally. This is a pure Python binding defect; all frozen BASE hashes already exist in both the trainer and Protocol187 manifest generator. It occurred before a training claim, `RUN_STARTED`, output root, model/runtime import, or any model behavior. The original preflight/binding and the second staging checkout are preserved unchanged; their exact preflight status/counters are retained as historical model-free evidence.

The narrow repair adds the same four-entry frozen BASE evidence hash mapping to the executor and an executable regression that runs through the actual `verify_binding()` path. Because the original status directory contains exclusive, immutable records, the repaired qualification uses the fresh operational status namespace `status_sft_attempt05_selective_logits_qualification02`; it does not alter the attempt05 training or endpoint roots, sidecar bytes, or scientific configuration. The existing `execution_manifest_protocol187.json` remains byte-identical and is reused. The first qualification directory, its two records, source checkout, and failure remain preserved. The repaired source must be resealed, reverse-verified, deployed in a third unique detached-base checkout, and all affected model-free gates plus fresh live resource checks repeated before any training authorization/claim. No attempt05 training claim currently exists.
