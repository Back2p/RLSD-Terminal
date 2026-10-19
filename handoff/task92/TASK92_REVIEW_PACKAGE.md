# Task92 preflight package — source and candidate gate (2026-10-19)

## Frozen experiment

One candidate only: `W92 = FP32(0.75 * M3 + 0.25 * M0)` for every floating tensor; non-floating tensors must be identical. No alpha search, training, optimizer, DEV-conditioned choice, or edits to M0/M3. The only possible model inference is the already-authorized single Task86 40-slot DEV evaluation, after all CPU and live-resource gates pass.

## Source and model identity

- GitHub repository: `Back2p/RLSD-Terminal`; source branch starts from verified current `main` commit `c4071aa808081a857a6b645006bb60e68add0d0e`.
- M0 tree SHA256: `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`.
- M3 tree SHA256: `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`.
- Candidate tree SHA256: `da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`.
- Candidate contains 399 tensors / 8,190,735,360 parameters / 7 safetensors shards; output is FP32. BF16-cast comparison to M3 changes 171,597,473 elements (2.095%), so the candidate is distinguishable at evaluation dtype.
- M0/M3 tokenizer and template assets are byte-identical. Their configs resolve identically under Transformers 4.53 after the already-documented metadata-only fields; candidate architecture metadata is normalized to native `Qwen3ForCausalLM`.

## Current gate state

The CPU interpolation build is sealed with `BUILD_PASS_CPU_ONLY_NO_MODEL_FORWARD`; candidate structure was previously loaded on CPU with 8,190,735,360 parameters and no missing/unexpected/mismatched keys. This package adds a durable CPU-load receipt and a production-harness preflight before any evaluation claim.

Local Python syntax and six CPU tests for exact Task86 task/seed/slot order pass. This Mac does not have PyTorch, so the interpolation numerical self-test is run in the pinned server Python 3.12.14 environment. At package publication, the durable Task92 CPU structural-load receipt, fresh Task86 runtime/resource preflight, and READY attestation are pending.

Current scope counts: model generation 0; evaluation model calls 0; optimizer updates 0; claim absent; run root absent. No GPU model has been loaded and no Task92 evaluation has been launched.

## Frozen evaluation if gates pass

Reuse the byte-frozen Task86 manifest SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` and its exact 10-task × 2-seed (311, 313) × 2-slot order. Reuse the pinned Task86 harness (`3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`) and N20 evaluator core (`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`). Settings remain temperature 0, top-p 1, top-k -1, min-p 0, H8, 36,608 input tokens, 4,096 generated tokens/turn, TP4, BF16 inference; maximum 40 trajectories and 320 generation requests; zero optimizer, critic, and teacher calls.

An exclusive fsync claim is created only after source commit reverse-verification, fresh model/config/tokenizer/manifest/runtime checks, 8-GPU UUID/compute-PID check, and disk/RAM gates. Claim consumption is irreversible: no retry or resume. The evaluated DEV has been repeatedly observed and is not a blind/generalization result. Passing 24/40 does not count as improvement; threshold is at least 25/40.
