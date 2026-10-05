# Protocol190 — R3 Selected-19 SFT and Frozen Paired Endpoint

Status: **authorized bounded execution; model-free qualification must pass before the first one-shot dispatch.** The explicit user direction to continue the selected-19 R3 diagnostic covers exactly one fresh SFT run and, only after a validated U15 export, one frozen 40-trajectory endpoint. This protocol does not authorize any other training or evaluation branch.

## Research-line check

The Oct 2–11 research line asks whether the already-frozen, text-reconstructed selected-19 demonstrations are learnable under the existing Qwen3-8B SFT path when compared on the exact same in-pool endpoint as BASE. This is a bounded supervision/optimization diagnostic, not a credit-method comparison. A result is one seed, in-pool and preliminary; it is not held-out generalization, causal proof, or a significance test. Keep the interpretation at that level even if the endpoint improves.

The next task is not TASK04/LR tuning, R4, more data, another seed, blind evaluation, or Terminal-Bench. Do not clean up old assets to create space. Preserve all previous attempts and evidence, especially consumed Protocol187 attempt05 and the completed Protocol189 rehearsal.

## Frozen scientific inputs

The following remain byte-identical to the previously frozen R3 package:

- Model: Qwen3-8B at `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`, inventory SHA256 `3e1214d1d8bf3ca631dafe2b04462720e8003d463fff82fda0dccb110816ff4d`, config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`.
- Selected-19 training manifest SHA256 `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336`; JSONL SHA256 `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507`.
- Endpoint manifest: 20 tasks × 2 slots = 40 trajectories, SHA256 `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4`.
- Training configuration canonical SHA256 `45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5`: seed 17; 3 epochs; global batch 4; 15 optimizer updates; AdamW at LR `1e-6`; original frozen optimizer, masks, dtype, FULL_SHARD/CPU-offload, gradient-checkpointing, and no packing/truncation; final-only U15 export. Expected total action-label presentations are 48,087 (16,029 per epoch).
- BASE's already sealed endpoint is 22/40 on that same manifest. Treat it as an observed in-pool reference, not a held-out benchmark.
- Immutable Protocol187 binding SHA256 `bccc4dc55b1be0d7c7722334025ecfa93c332b1b2df0602025f38ad8e1933dae`; consumed attempt05 `RUN_STARTED.json` SHA256 `3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677`; Protocol189 attestation SHA256 `29dffd0365cf7c3e680b8a8daa029f280da54925a13eb3d3a90ab2c475660b01`. Preserve these bytes; do not resume, rewrite, or reuse their roots.

Protocol190 changes execution identity and output roots only. The binding and one-run authorization also explicitly bind the existing BASE endpoint evidence, Qwen3 config SHA256, and complete pinned runtime identity. The server checkout must be a new isolated checkout at base commit `35cd6df836a0ded088a5f9dc01c8762868f8e60a` with the exact committed Protocol190 overlays. Do not modify the dirty Protocol189 checkout. Runtime remains the pinned `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14; torch 2.7.0+cu128; transformers 4.53.0; vLLM 0.9.2).

## Distinct one-shot roots

- Training: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol190_selected19_seed17_3epoch`
- Endpoint: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol190_u15_seed17_eval40`
- Data execution binding: `data/execution_manifest_protocol190.json`
- Evidence/status: `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol190_20261005/`

All three Protocol190 roots must be absent before preflight. Every real stage uses its own exclusive, fsynced claim and a unique job/session. The training claim may be consumed once; the endpoint claim may be consumed once after training is validated. Any error after either claim is fail-closed: no retry, resume, alternate root, or replacement run. Never overwrite a status record. Protocol187 and Protocol189 roots/evidence remain untouched.

## Required pre-model qualification

### 2026-10-06 pre-claim binding correction

The first Protocol190 model-free preflight failed before creating any claim or
output root. Its preserved failure record is
`docs/evidence/r3_text_reconstructed_20261002/status/protocol190_20261005/preflight_gate_failure_attempt01.json`.
That record identified a malformed 63-character manifest digest in the
Protocol190 binding and an inconsistent source-map contract: the executor
bound ten sources while the trainer compared a six-source map. The actual
training manifest remains byte-identical to its historical committed blob.

The authorized pre-claim repair uses the actual 64-character SHA256 and one
canonical ten-entry source map produced by `r3_train_sft.execution_source_hashes()`;
the executor delegates to that function. The map verifies every source byte,
including the executor, endpoint wrapper, job supervisor, and this protocol
document. Regression coverage must execute both the executor's full
binding/authorization validator and the trainer's real binding loader. After
sealing and reverse-verifying the corrected source and binding bytes, run one
fresh model-free preflight. If it passes, the already authorized one-shot
Protocol190 training and endpoint dispatches remain limited to their original
scope. The failed pre-claim attempt remains preserved and consumes no claim.

Before either claim is created:

1. Pass the complete model-free test suite on the pinned server Python and compile the exact deployed sources.
2. Verify the research-branch commit and reverse-fetch every changed file from GitHub; then deploy only those exact bytes into the isolated server checkout and compare SHA256s.
3. Confirm all frozen training, endpoint, model, runtime, BASE endpoint, legacy Protocol187 and Protocol189 evidence bindings exactly. The data-side Protocol190 manifest must be byte-identical to the committed execution binding and the authorization must bind its raw SHA256.
4. Confirm all 8 RTX4090 are idle within the existing utilization threshold, no related trainer/evaluator process is active, all Protocol190 output roots are absent, and `/mnt/data` remains at or above the frozen 1.1 TB guard after reserving 50 GB. Do not delete files to satisfy the guard.
5. Run the real trainer model-free preflight and immediate launch audit. No model/tokenizer weights may be instantiated during either gate; expected model/generation/update/critic/teacher/endpoint counters are all zero.
6. Check that the run uses exactly four distributed workers, fresh Qwen3-8B initialization, the frozen training configuration, and final-only U15 export. If any immutable input, runtime identity, resource guard, or test fails, stop before creating the training claim.

The model-call authorization is limited to **one** fresh seed17 selected-19 SFT dispatch and **one** endpoint dispatch conditioned on validated 15/15 training completion. It forbids TASK04, R4, additional seeds, retries/resume, blind, Terminal-Bench, credit experiments, cleanup, and any change to the frozen science fields.

## Training completion contract

Accept training only if the preserved run shows:

- 15 ordered optimizer updates, each marked complete, with finite action-token losses;
- exactly 19 selected training examples per epoch, 16,029 active action tokens per epoch and 48,087 total presentations;
- the frozen training/config/data/model/runtime hashes;
- a final-only U15 export manifest and validated export structure;
- model/generation/critic/teacher/evaluation counts consistent with supervised SFT (no critic or teacher path).

Do not accept a partial run, use an intermediate checkpoint, or resume. Preserve all logs and partial artifacts on failure.

## Frozen paired endpoint

After training validation, run the existing paired endpoint evaluator once against exactly the frozen 40-key manifest, using the U15 export and the same H8, task order, slot seeds, source/SIF/verifier identities, tokenizer, generation settings, and runtime. First pass the model-free evaluator preflight: it must verify the export/config/shard headers and every task/SIF binding while reporting zero model loads, forward calls, generations, optimizer updates, critic calls, teacher forwards, and endpoint trajectories. Then require a fresh host/resource audit and a distinct endpoint claim. The evaluator must produce exactly 40 unique canonical keys; only then may the result pack report `success x/40`, parser/runtime failures, timeouts, and paired BASE differences.

If the 40 rows or any binding is incomplete, the endpoint is **NOT AVAILABLE**, never 0/40. No post-hoc checkpoint selection or extra evaluation is permitted.

## Interpretation and stop

Final reporting is descriptive and must show BASE and SFT on the same 40 keys, including paired wins/losses/ties and failure modes. Label it **single-seed, N20, in-pool, preliminary text-reconstructed-supervision diagnostic**. Do not claim generalization, statistical significance, or that the training recipe caused an observed difference. Report training, model generation, and endpoint counters separately.

After the one endpoint is either sealed successfully or fail-closed and its evidence is committed and reverse-verified from GitHub, stop. No TASK04, R4, new seed, blind, Terminal-Bench, or further run is authorized by Protocol190.
