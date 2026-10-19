# Task90 Preclaim Gate — model-free evaluator preflight

**判定：`READY_FOR_SINGLE_LAUNCH_CHECK`；尚未创建 claim，尚未启动 evaluator。**  
此文件记录 preflight 快照，不替代 `--mode launch` 的即时复核。启动阶段会重新核验所有固定身份及 GPU/PID/RAM/disk；任一不通过则停止且不创建 claim。

时间：2026-10-19 09:11 Asia/Shanghai（服务器 `lh4090-node031`，UTC 01:11）

## Source and immutable input identity

- Task90 branch source tip at this preflight: `8a4bb0e1097c5b54b959ac0b8b142f70e12fcbb0`.
- Task90 evaluator adapter SHA256: `c72d6b995c6f51158ff40151b99b5390f7965bfbd9c35ac73eb746b14e8b7b85`.
- Task90 parser helper SHA256: `2664826d88831051f84f8f07ffef5cc49f382de623b728c9f8b34dee56430e86`.
- Strict runtime parser SHA256: `416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce`.
- Frozen M3 tree SHA256: `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`.
- Frozen Task86 40-slot manifest SHA256: `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.
- Pinned Task86 M3 adapter/harness/N20 core SHA256: `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a` / `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4` / `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`.

The actual evaluator-import path loaded `n20_termigen_adapter.N20TermiGenSkyRLEnv`; its inherited `step()` globals are the verified `terminal_rlsd.termigen_skyrl_env` module dictionary, and that dictionary's `extract_terminal_action` is the Task90 wrapper. Runtime binding status: `TASK90_PARSER_INJECTED_IN_PINNED_EVALUATOR_ENV`.

## Fresh resource snapshot (preflight)

| Resource | Snapshot | Required floor | Result |
|---|---:|---:|---|
| GPUs | expected 8 UUIDs, indices 0–7; each 0 MiB, 0% | exact frozen UUID/order, zero memory/compute PID | PASS |
| Compute PIDs | `[]` | none | PASS |
| `/mnt/data/ywj` free | 813,314,531,328 bytes | reservation + guard | PASS |
| Eval disk reservation | 137,438,953,472 bytes (128 GiB) | fixed | — |
| Post-reservation guard | 68,719,476,736 bytes (64 GiB) | fixed | — |
| Projected free after reservation | 675,875,577,856 bytes | ≥64 GiB | PASS |
| RAM available | 526,251,798,528 bytes | ≥137,438,953,472 (128 GiB) | PASS |

The adapter also took a read-only Docker inventory; no container was entered, stopped, or modified. The Task86 resource gate treats containers as a conflict only when a GPU compute PID is present.

## Counters and boundary

- Frozen M3/model tree and tokenizer/config checks: PASS; no model weights were instantiated for inference.
- `cuda_initialized=false`; vLLM import emitted its normal CUDA platform auto-detection message, which is not CUDA initialization or a model call.
- model loads/forwards/generation calls = 0; optimizer updates = 0; critic = 0; teacher = 0; completed evaluation trajectories = 0.
- Task90 claim: **ABSENT**; Task90 run root: **ABSENT**.
- Preflight SHA256: `ae37d3b948c3b9ea23eb65c032a2ce76913288390d7330888a18a612d67d487f`.
- Resource snapshot SHA256: `4608c5970df4c55c8e3f2315cee3c2102fa65a648e87837dfdeaee0c14a173a3`.

If the launch-time source, manifest, model tree, GPU UUID/PID, RAM, disk, or output-root check fails, stop before claim. If the one claim is written, it is consumed permanently: perform at most one fixed 40-slot DEV run, ≤320 request attempts and ≤8 turns/slot; no retry/resume. This is an already-observed DEV system comparison, not an unbiased generalization test.
