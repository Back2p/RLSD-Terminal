# Task86 M0/M2 paired evaluation plan

Status at authoring: model-free implementation and CPU schedule tests only. No evaluation claim has been created and no model inference has run through this evaluator.

## Authorized question and evidence boundary

Measure whether the completed Task86 Terminal SFT checkpoint (M2) changes success on the ten-task heldout partition compared with the Task83 merged-SFT initialization (M0). This is a single-seed, in-pool Task86 comparison, not external generalization. The ten tasks were excluded from the new Task86 SFT and GRPO train partition, but they belong to the earlier N20 task pool; do not describe them as never-seen tasks or substitute historical 22/40 and 20/40 results.

The current authorization is the Supervisor's Task86 Issue #1 comment `6240586357`. It allows one fixed evaluation pass per condition, M0 first and M2 second, each on the same frozen 40 `(task_id, seed, slot)` entries. If M0 fails or does not complete 40/40, M2 is not launched. Each condition has a distinct exclusive claim and output root. A claim is never reused; no resume or retry is allowed.

## Frozen data and model identities

- Task86 split manifest: `handoff/task86/task86_split_eval_manifest.json`, SHA256 `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`.
- Frozen Task86 grid: 10 heldout tasks × seeds `[311, 313]` × slots `[0, 1]` = 40 trajectories per model, in manifest order.
- Source N20 train Parquet SHA256: `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`.
- Source N20 evaluation manifest SHA256: `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`.
- M0 is the exact Task83 merged-SFT initialization, tree SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`, config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`.
- M2 is the Task86 Recovery-03 merged checkpoint, tree SHA256 `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6`, config SHA256 `434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4`, merge receipt SHA256 `1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00`.
- M0 and M2 tokenizer JSON/config/template files must match byte-for-byte, and real tokenizer output must match on every heldout student prompt before either evaluation starts.

## Frozen evaluation behavior

Reuse the previously exercised N20 evaluation core and environment/verifier. Decode: temperature 0, top-p 1, top-k -1, min-p 0, stop strings `</command>` and `</action>` included in output, 4096 max generated tokens per turn, H8, 36,608 input-token cap, 20,000-character environment output cap. vLLM: Qwen3-8B BF16, tensor parallel 4, GPU memory utilization 0.4, max sequences 4, max batched tokens 4096, chunked prefill on, prefix cache off, eager mode, remote code off. No optimizer, critic, teacher, endpoint outside these 40 frozen Task86 evaluation trajectories, or model export is part of this stage.

The pinned evaluator forms runtime directory names from a legacy `n20_task_order + task_id + slot`, which would collide for the same task/slot at both Task86 seeds. The adapter therefore maps the frozen global order `0..39` into that legacy order field. The canonical comparison key remains the unchanged frozen `(task_id, eval_seed, eval_slot)` tuple, which is retained in trajectory and output records. This mapping is deterministic, committed before first model call, and does not affect prompt, seed, slot, or sampling.

## Resource and stop gates

Before each one-shot claim, require the exact eight GPU UUIDs, zero GPU memory use, no compute PID, no concurrent Task86 trainer/`torchrun`, at least 128 GiB available host RAM, and at least 128 GiB reserved disk plus a 64 GiB free-space guard. The historical 1 TB/1.1 TB floor is not applied. The active shared Docker container is only listed read-only; the evaluator never enters, stops, or changes it. User-provided GPU access authorization is recorded at the preclaim gate.

Each condition is limited to 40 trajectories and at most `40 × 8 = 320` generation requests. Any runtime/verifier failure is sealed with the pinned evaluator's no-retry event and consumes that condition's claim. Report success/40, parser failures, timeouts, runtime failures, turns, and model calls. No result is presumed positive.

## CPU-only implementation

`task86_paired_eval.py` constructs and verifies a deterministic derived manifest from the frozen Task86 split and the frozen N20 row/environment identities; runs actual pinned tokenizer comparisons and one benign model-free environment/verifier probe; writes separate per-condition preflight and claim records; then calls the exact pinned evaluator loop with only condition-specific identity/output globals. `test_task86_paired_eval_cpu.py` verifies exact schedule completeness, pair-key preservation, unique runtime paths, failure on corrupted order/grid, and isolated claims/output roots. CPU tests do not establish GPU execution or model capability.
