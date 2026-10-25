# Step3 DEV40 R2 result

## Outcome

`FAILED_ONE_SHOT_CONSUMED` / evaluation `NOT_RUN`.

The new R2 Claim was consumed after the frozen preclaim passed. The pinned Core's `run_base()` was called once and rejected the persisted preflight record before model initialization or any evaluation trajectory. The evaluator produced **0/40 completed slots and 0 model calls**. This is not a `0/40` score; success rate is not computable and no per-task score exists.

No retry, resume, or R3 run was started. The original R1 Claim remains unchanged.

## Frozen identity

- Run ID: `task117-v12-step3-dev40-r2-20261026`
- Authorization: Issue #28 comment `6400640846`
- Execution commit: `d1a08586364d1d2265f866f732cf686dcdd084bd`
- Config SHA256: `0aefafe9474cca729894f940396e4c1a186075a3e10b69a34d63042c63b3b4e3`
- Runner SHA256: `41e429c3511ef97b6ff2f7368d5037f7013d3f34964fb93f3122de05b7ab862a`
- Result root: `/mnt/data/ywj/task117_v12_step3_dev40_r2_20261026`

## Gates and execution evidence

- Server runtime: Python 3.12.14.
- Targeted contract tests: 15/15 PASS locally and on the server.
- Production `--cpu-check`: `STEP3_DEV40_CPU_LAUNCH_BOUNDARY_PASS`; 40 frozen slots and Core binding plan validated; CUDA/model/environment/`run_base`/Claim were not invoked during this CPU check.
- Fresh one-shot preclaim: `TASK117_V12_STEP3_DEV40_PRECLAIM_PASS`; Step3 weights SHA matched `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`; Task86 manifest SHA matched `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`; 10/10 SIF and 10/10 source-tree identities checked.
- At preclaim: available RAM `511187156992` bytes; `/mnt/data` free `563926831104` bytes. Authorized GPU indices 0–3 matched the frozen UUIDs, each at 0 MiB and 0% utilization, with no compute PID.
- New Claim SHA256: `6fc15dc7130168ad4891ce358fc58d004cdb8394264f38c6bd32e74a1089a44e`.
- Failure: `RuntimeError: N20 preflight record does not match current frozen task/environment identities`, from the pinned Core's `run_base()` at line 424.
- After failure: no run directory/trajectory file, no vLLM/Ray evaluation process, no GPU compute PID; all GPUs reported 0 MiB. Existing unrelated processes were left untouched.
- Original R1 Claim SHA256 still matches `067b8ad3d669f1ac6c4e1f1c464c7b5fa1051a2dd4790ad1e57608b2e4f4701b`.

## Root-cause evidence

The Core compares the JSON-read `PREFLIGHT.json` with the in-memory preflight object for exact equality. The runner's `_gpu_snapshot()` builds `all_host_devices` with integer GPU-index keys; JSON serialization converts those keys to strings. The persisted R2 preflight has keys `"0"`–`"7"`, while the in-memory map uses integer keys `0`–`7`. This is a deterministic identity mismatch in the preflight comparison and is consistent with the observed exception. The one-shot is consumed; this report does not authorize a code change followed by another evaluation.

## Evidence file hashes

| Server file | SHA256 |
| --- | --- |
| `status/DEV40_CLAIM.json` | `6fc15dc7130168ad4891ce358fc58d004cdb8394264f38c6bd32e74a1089a44e` |
| `status/FAILURE.json` | `34bedb1a2b8b75e0a7e4b58e17cbcded02d7752a75da51094944c3dff3b939f7` |
| `status/PREFLIGHT.json` | `2c81e804bb2bf49c4c444ea0160a8a7baf5095d44ec0ca56172d4b7576cdc5da` |
| `status/RUN_PLAN.json` | `2bb211c5626eb573c75eaf7af33b46d54e86a4e94c7443f79be8b500b267e31e` |
| `status/STEP3_DEV40_MANIFEST.json` | `74a03ef5bf4192f63090f0d58b73abf1fc886730c2e2f65d5a38db6fe09be4f4` |
| `logs/R2_LAUNCH.log` | `72b5d5fdb43cf708ed2df6d78084fa145ad6a333135415496fc8be1287fc5eaa` |
| `logs/R2_LAUNCH.exitcode` | `741d14df730e53a5a019a710116f696db4ec23a132b74cf6fbb3cf7617e68313` |

The preserved raw files remain under the R2 server root. `INIT_IDENTITY_UNPROVEN` remains in force; no causal Hindsight+RLSD performance conclusion is available.
