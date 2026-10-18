# Task89 R3 preclaim source package

This package is the versioned, CPU-only execution preparation for the single conditional Task89 run authorized by `Back2p/RLSD-Terminal#4` and issue comment `6253149001`. It is not a training claim and does not start model work.

## Frozen contract

- Initial weights: sealed M3 export, source-tree SHA256 `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`.
- Fresh GRPO run: seed 17, learning rate `3e-7`, 5 optimizer updates, 80 fresh rollouts, 4 tasks/update × 4 rollouts/task, H8, TP4/SP2, temperature 0.7, top-p 0.95, KL coefficient 0.001; all other optimizer and GRPO settings inherit the frozen Task88 B-v3 configuration.
- Task89 schedule: 80 unique runtime paths and 640 unique turn seeds, verified through the production `TurnCreditTrainer`/`PromptDataset` loader path. Frozen schedule SHA256 `731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf`; canonical SHA256 `9cd2126148405f92c88c688f6c6ed71620d59c97d34f8928ec8c09aeb91228fc`.
- Train parquet is referenced by digest only; no task text or parquet is published here. SHA256 `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`.
- The only planned evaluation is the already-frozen 40-slot Task86 DEV manifest, SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`, once after successful training/export validation.
- No resume, retry, second claim, endpoint retry, extra arm, or scientific parameter change is allowed.

## Model-free evidence so far

- Pinned server Python: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14.
- CPU Ray child entrypoint gate: `TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_PASS_NO_MODEL`; exact receipt SHA256 `c815ddcc5a4d900f3049593f5678e191e6d4c41c3c888f74c79e9c54ecb93099`.
- The real Task83 trainer imports via the stable Ray-child shim and resolves the M3 Qwen3 thinking-template path. The CPU import probe reports model loads, forwards, generation requests, and optimizer updates all zero.
- The 5-batch production-loader replay matches the frozen Task89 schedule: 80/80 unique runtime paths and 640/640 unique turn seeds. B0/B1 are not applicable to Task89; this is the 5-update training schedule.
- The static launcher-equivalent inspection passed all frozen source/config/model/schedule/resource checks without creating the Task89 training root or claim. Its result is captured separately during the final preclaim step.
- Host snapshot at the time of the successful static inspection: all 8 expected GPU UUIDs present, 0 MiB on every GPU, no NVIDIA compute PID, one GPU reported 2% utilization; available RAM `527,476,461,568` bytes; `/mnt/data/ywj` free `846,209,286,144` bytes. Estimated reservation `135,351,026,908` bytes and projected free `710,858,259,236` bytes. A long-lived `tmux` launcher and an sj Docker command were observed as wrappers only; neither was entered, stopped, or modified. The separate live-service/compute checks found no Ray/vLLM service or GPU compute process.
- Training claim and training run root were absent at that snapshot. All live resources must be checked again immediately before any claim.

## One preclaim repair recorded

Two runner-only issues were found before sealing: (1) the reused Task88 identity verifier calls its model path contract with logical arm `A`, while the Task89 worker uses arm `B`; both now map to Task89's own paths, while the immutable Task88 root remains unchanged; (2) a broad substring process scan treated `tmux`/Docker command wrappers mentioning `vllm` as running inference services. The final scanner distinguishes actual `raylet`/`gcs_server`/vLLM Python services and Task89/Task88 trainer workers from informational wrappers. Any GPU memory or NVIDIA compute PID still fails the resource gate. Three CPU tests cover the classifier.

## Files

- `task89_execution_runner.py` — Task89-only plan, preflight, authorization materialization and one-shot dispatcher.
- `build_task89_schedule_and_replay.py` — deterministic schedule builder and real production DataLoader replay.
- `task89_ray_import_gate.py` — real CPU Ray child import gate.
- `task83_frozen_n20_grpo_entrypoint.py` — stable import shim for the frozen Task83 trainer.
- `task86_ray_child_template_hook.py` — pinned Ray-child template identity hook reused for M3.
- `test_task89_process_gate.py` — CPU regression for process classification.
- `evidence/TASK89_TRAIN_SCHEDULE.json` — frozen non-text schedule and identity hashes.
- `evidence/TASK89_RAY_IMPORT_GATE.json` — CPU Ray child receipt; no model execution.
- `SHA256SUMS.txt` — source/evidence SHA256 ledger.

The earlier blocked report at commit `cec1a808f6a0e739950903724ea0a74de5b6b1ca` remains immutable and is not replaced. This R3 package only addresses the missing Task89-specific runner and binds to the same frozen scientific inputs.
