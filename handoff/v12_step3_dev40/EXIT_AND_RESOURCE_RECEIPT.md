# Exit and resource receipt

- Final CPU entry check: `STEP3_DEV40_CPU_ENTRY_PASS` (Python 3.12.14), before the unique run.
- Fresh production preclaim: `TASK117_V12_STEP3_DEV40_PRECLAIM_PASS`.
- Claim: `DEV40_CLAIM_CONSUMED_ONE_SHOT`; Claim SHA256 `067b8ad3d669f1ac6c4e1f1c464c7b5fa1051a2dd4790ad1e57608b2e4f4701b`.
- Process exit code: `1`.
- First fatal error: `AttributeError: module 'task86_pinned_n20_eval_core' has no attribute 'EXPECTED_TRAIN_PARQUET_SHA256'`; the pinned core exposes `EXPECTED_PARQUET_SHA256`.
- Failure point: `_configure_core()` after Claim creation, before `core.run_base()`.
- `RUN_STARTED.json`: absent. `run/`: absent. Completed slots/model calls: `0/40` / `0`.
- Model loaded: no. vLLM initialized: no. Terminal environment instantiated: no.
- Post-exit GPU snapshot: selected GPU UUIDs 0–3 each at 0 MiB and 0% utilization; no compute-app processes on the selected GPUs. No process from this run remains active.
- Preclaim snapshot: available RAM `511,159,816,192` bytes; `/mnt/data` free `563,985,145,856` bytes at Claim. All four selected GPU UUIDs were idle. The unrelated GPUs were not changed.

No retry, resume, or second Claim is permitted for this run. Raw Claim, preflight, plan, manifest, failure receipt, launch log, and exit code are under [`evidence/raw`](evidence/raw/).
