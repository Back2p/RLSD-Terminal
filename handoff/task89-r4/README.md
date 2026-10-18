# Task89 R4 preclaim source package

This is a fresh, versioned preclaim package for the single conditional Task89 run authorized by `Back2p/RLSD-Terminal#4`, Supervisor comment `6253149001`. It does not create or consume a training claim.

## Frozen scientific contract

- Initial weights: sealed M3 export, tree SHA256 `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`.
- Fresh GRPO optimizer; seed 17; LR `3e-7`; 5 outer updates; 80 fresh rollouts; 4 tasks/update × 4 rollouts/task; H8; TP4/SP2; temperature `0.7`; top-p `0.95`; KL coefficient `0.001`. All other optimizer/GRPO settings inherit frozen Task88 B-v3 configuration.
- Task89 schedule SHA256 `731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf`; canonical SHA256 `9cd2126148405f92c88c688f6c6ed71620d59c97d34f8928ec8c09aeb91228fc`; production DataLoader replay covers 5 batches, 80/80 unique runtime roots and 640/640 unique per-turn seeds.
- Training parquet SHA256 `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`; no parquet or task text is included in this package.
- The only allowed post-training evaluation is the frozen Task86 40-slot DEV manifest SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`, once, after export validation.
- No resume/retry, second claim, second evaluation, extra arm, or other science-parameter change.

## Source and runtime identity

- GitHub `main` base observed for the R3 source package: `c4071aa808081a857a6b645006bb60e68add0d0e`. R4 will be separately committed and reverse-verified before plan creation.
- Server: `lh4090-node031`; Python `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14.
- Task83 trainer SHA256 `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`; Task83 adapter SHA256 `f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051`.
- M3 metadata-view Qwen3 config SHA256 `ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393`; M3 source config SHA256 `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8`.
- R4 CPU Ray child receipt: `TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_PASS_NO_MODEL`, SHA256 `de85f8868818ada8b2cfe4278239e37bcbb6df99ea44834fc740593a1f3e0f0b`. It imports the exact Task83 stable entrypoint from the R4 runtime path; model loads, forward calls, generation, rollouts, optimizer updates and evaluation are all zero.

## R3 retirement (preclaim only)

R3 produced a static PASS, plan SHA `e4e9831265a37b37040b9135268a737df4d4175dad947cf16df8d45fbae63ccb` and preflight SHA `8443f92cde261a77a00f036d6aab8a021969c354eea0d9794f1228e909b12346`, but subsequent inspection found that the immutable Task88 `worker_main()` requires `plan["arm"] == "B"`. R3 had omitted it. R3 plan/preflight are preserved as failed preclaim evidence; no claim, model, rollout, update, endpoint, or training root was created. R4 adds fail-closed validation and an integration test against the actual Task88 `worker_main()` source before any new plan.

## R4 bounded execution changes

- `arm="B"` is explicitly present in the new plan and validated before writing it and again in the worker, matching the actual Task88 worker contract.
- The UTC dispatch boundary is enforced in the runner at `2026-10-19T18:00:00Z` (2026-10-20 02:00 Asia/Shanghai); tests cover the exact boundary.
- Process scan distinguishes live services/task runners from idle shell wrappers mentioning vLLM. Actual Ray service, actual vLLM Python service, Task89/Task88 worker, any NVIDIA compute PID, or any nonzero GPU memory still blocks dispatch. Observed external wrappers are reported and never touched.
- Seven CPU tests pass in the pinned server environment, including two calls through the actual frozen Task88 `worker_main()` to prove missing `arm` fails before claim/model access and valid `arm="B"` reaches the run-root guard.

## Evidence files

- `task89_execution_runner.py`: Task89-only config/identity/resource checks, plan/preflight, one-shot authorization materialization, deadline enforcement, and single dispatch.
- `build_task89_schedule_and_replay.py`: frozen schedule builder and production-loader replay.
- `task89_ray_import_gate.py`: real local Ray child import/serialization gate, run in CPU-only mode with CUDA and vLLM disabled.
- `task83_frozen_n20_grpo_entrypoint.py`: stable import shim to the immutable Task83 trainer.
- `task86_ray_child_template_hook.py`: frozen Task86 Ray-child Qwen3 template hook.
- `test_task89_process_gate.py`: process-gate and plan/deadline CPU tests.
- `test_task89_task88_worker_contract.py`: tests the actual Task88 worker plan contract on the pinned host.
- `evidence/`: frozen Task89 schedule and R4 Ray child receipt; no training parquet, task text, model weights, or credentials.
- `SHA256SUMS.txt`: source/evidence SHA256 ledger.

R3 artifacts and Task88 assets remain immutable; R4 uses `/mnt/data/ywj/task89_m3_lr3e7_20261019/preclaim_r4/` and will not reuse R3 plan/preflight or any old claim.
