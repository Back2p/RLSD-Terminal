# Task88 Arm B-v3 Schedule Invariants and Pre-Dispatch Status

Status at preparation: **CPU schedule gate PASS; exact production-launcher CPU inspection still required before plan/auth/claim.**

## Frozen scientific scope

- Initialization: exact Task86 M0 merged-SFT initializer; source-tree SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`.
- 20 logical updates; 4 prompts/update; 4 fresh rollouts/prompt; 320 training rollout slots.
- Seed base 17; LR `1e-6`; temperature `0.7`; top-p `0.95`; KL coefficient `0.001`; TP4/SP2; H8; pure GRPO.
- No Task86 added-SFT initialization, Hindsight, RLSD, teacher/critic, resume, intermediate checkpoints, or extra updates/rollouts. Final HF export only after complete training.
- If and only if 20/20 updates, 320/320 rollout slots and final export/loadability pass, the conditional authorization permits one already-frozen 40-slot Task86 **DEV** evaluation. This is previously observed DEV, not blind or generalization evidence.

## Corrected actual-loader schedule

The producer replays the actual Task83 MRO path (`TurnCreditTrainerMixin.build_dataloader`), `PromptDataset`, real local Qwen tokenizer, and pinned `StatefulDataLoader` settings: `shuffle=False`, `num_workers=0`, `batch_size=4`, `drop_last=True`, seed 17. It creates 80 physical rows for 20 sequential production batches. Each batch contains four distinct tasks in the exact repeated Task86 five-update group order; each of the ten frozen training tasks appears eight times. Train/DEV task sets remain disjoint.

Each physical row's stale Task86 schedule identity is replaced with its global logical update ID 1..20. Prompt, `env_class`, `env_extras`, task input hash, SIF hash and verifier bindings remain unchanged. No `runtime_root`, `sample_index`, `rollout_slot`, `effective_seed` or journal path is carried from old runs. The Task83 seed formula then derives fresh rollout randomness from base seed 17 plus the new `(update, task, sample, turn)` identity.

| Invariant | CPU evidence |
|---|---:|
| Source prompt rows | 80 |
| Actual Mixin DataLoader batches | 20 |
| Four distinct frozen task IDs per update | 20/20 |
| Logical update IDs | exactly 1..20 |
| Fresh rollout slots | 320 |
| Unique runtime keys / paths | 320/320 |
| Unique per-turn seeds over H8 | 2,560/2,560 |
| Existing B-v3 run paths before dispatch | 0 |
| B2 negative-control duplicate keys | 212 (first matches recorded path collision) |
| Model / generation / optimizer / eval activity during CPU gate | 0 |

Candidate hashes:

- B-v3 schedule manifest: `65641741d026ae57a44c90a35f64c9c309717b348a3f3f5c7a1e8d1057e3a47f`.
- B-v3 80-row Parquet: `661657c4b98a48261069aec09ce50e07ded8782a9565f58582ab2c5c3c35c18d`.
- Schedule builder: `5acce7a1a09613f65f002bb2793567fb2c39b72716c6598b6241fcc44fb59a05`.
- B-v2 schedule and Parquet remain unchanged and are used only as the sealed negative fixture.

## B-v3 adapter and config-binding regression

The B-v3 runner is a separate adapter around the immutable B-v2 runtime revision 4. It rebinds only B-v3-owned schedule/config/plan/auth/claim/output identities; it does not edit B-v2, Task83, SkyRL, or a shared environment. A local model-free regression test exercises `ensure_b3_config()` while `base.CONFIGS["B"]` points to the B3 destination, proving the immutable B2 source is read from an explicit B2 path and only allowlisted operational pointers change.

- Frozen B-v2 runner: `32abb0a92e2a00cca187be17948f1d048b71bd056cd772eb0cb0929282b63986`.
- Frozen B2 resolved config: `5de629a7e4a8f06ec2f3ae8ff46620ca3ae3415c3ee8e2d9af39f47daaeb8627`.
- B3 runner source: `c795aa62cd3c1264c2b89048ecd35f4b457eca25fc60f062e9c3c7517e43b690`.
- Regression test source: `de62e245d12886c1164dc30185fbb71c55c91786fee56b2629bb0397aa675297`.
- Local syntax compile and regression: PASS; 2 targeted tests, including import/configuration of the actual frozen B2 runner module.

## Live host snapshot and remaining gates

At `2026-10-18T10:27:31Z` (18:27:31 Asia/Shanghai), `lh4090-node031` reported the eight authorized RTX 4090 UUIDs, all `0 MiB`, no compute PIDs. GPU utilization readings were 0–2% without allocated memory. Available RAM was `527582248960` bytes; `/mnt/data/ywj` free space was `879550484480` bytes. Frozen resource guard is 150 GB reserve plus 100 GB post-run free floor; the conservative planned-output estimate is `82737677532` bytes. No process/container was stopped, entered, or modified. A pre-existing `sj` Docker process has GPU access configured, but was not entered or touched; the live NVIDIA compute list was empty.

At the same snapshot, B3 status, authorization, claim, and run root were absent. The old `aw_tb_20260901` tmux session existed, but no Task88 trainer or vLLM process was present in the inspected process list. The later v2 `inspect`/`prepare`/`preflight` receipts below supersede this earlier “no plan/preflight” state; the v1 runtime remains preserved.

## Fresh B-v3 plan and preflight receipts (2026-10-18)

The corrected v2 adapter was copied to the server's new immutable path and verified byte-identical to the GitHub-reviewed source (`task88_bv3_runner.py` SHA256 `c795aa62cd3c1264c2b89048ecd35f4b457eca25fc60f062e9c3c7517e43b690`). Remote `inspect` returned `TASK88_B_V3_STATIC_GATES_PASS_NO_CLAIM`; it validated the 20-update schedule, model identity, config allowlist, 10 existing Task86 TRAIN SIFs, actual Task83 loader replay, Task86 DEV manifest, and existing CPU Ray-child gate. No model, CUDA, vLLM, rollout, optimizer, or evaluation activity occurred.

The raw server receipts are included beside this report:

- `ARM_B_V3_EXECUTION_PLAN.json`: file SHA256 `fef0a4ab4773ed8ba32e499c47cf57793d7b158a3cfffc83d20e4d3e4eed4642`; embedded canonical plan identity `906c7f99fe3f90570a0cda8d7990b1598a046d62a3bf6fd44fb7844576d4c5d6`.
- `ARM_B_V3_PREFLIGHT.json`: file SHA256 `ae17542d36372a8fb3bc64612299792ecf35c733d6c9f79ab207f0a5d450fcf6`; it binds the same canonical plan identity and reports `TASK88_B_V3_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH`.
- `ARM_B_V3_ONE_SHOT_AUTHORIZATION.json`: materialized from the already-issued conditional authority in Issue #3 comment `6248458519`; file SHA256 `e68fd0956a93aa549d01bfb125fa171125b036a48569b1ee060512a90e641e88`. It binds the canonical plan SHA, 20 updates, 320 rollout slots, and `no_retry_or_resume=true`; it does not itself create a claim.
- Both files were copied read-only from the server and `sha256sum` matched local and remote bytes exactly.
- Plan scope: 20 updates, 320 rollout slots, exact M0 tree SHA above, `no_retry_or_resume=true`, no intermediate checkpoint, final export only. The plan currently records `max_generation_requests: null`; the hard scientific budget remains the frozen 320 rollout slots/H8/20 optimizer updates. This field is disclosed rather than silently presented as a separate request cap.
- Plan/preflight counters: model calls 0, generation requests 0, rollout completions 0, optimizer updates 0, critic calls 0, teacher forwards 0, DEV trajectories 0. `claim_created=false`; `run_root_created=false`.
- Fresh preflight at `2026-10-18T10:37:22Z`: host `lh4090-node031`; eight approved GPU UUIDs present, all 0 MiB, compute PID list empty; available RAM `527516205056` bytes; `/mnt/data/ywj` free `879550238720` bytes; estimate `82737677532` bytes; reserve `150000000000` bytes and post-run floor `100000000000` bytes both satisfied. No Docker container was entered or modified.
- A later read-only state check at `2026-10-18T10:39:53Z` still found the B3 authorization, exclusive claim, and run root absent; all eight UUIDs remained at 0 MiB and compute PID list remained empty. Disk free was `879550214144` bytes. This is not the final dispatch-time resource check; it must be refreshed immediately before dispatch.

Two preclaim-only adapter/environment failures are preserved, not overwritten: v1 `inspect` stopped because the frozen B2 module has no `B2_RUNTIME` attribute; an early `prepare` invoked with `CUDA_VISIBLE_DEVICES=` stopped because the environment snapshot rejects an empty value. Neither created a B3 plan/claim/run root or caused model activity. The corrected v2 path uses its explicit immutable B2 path and invokes CPU preparation with `CUDA_VISIBLE_DEVICES` unset.

## Dispatch and runtime status snapshot (2026-10-18T10:46:53Z)

All source/plan/preflight/authorization artifacts were committed to and reverse-fetched from the Task88 branch before the final live audit. The final static inspect returned `TASK88_B_V3_STATIC_GATES_PASS_NO_CLAIM`; all eight GPU UUIDs were present at 0 MiB, compute PID list and relevant trainer processes were empty, RAM was `527528701952` bytes, disk free was `879550210048` bytes, and resource floors passed. The runner then revalidated its bound inputs and resources during the single dispatch.

The one-shot was consumed at `2026-10-18T10:45:26Z` under canonical plan SHA `906c7f99fe3f90570a0cda8d7990b1598a046d62a3bf6fd44fb7844576d4c5d6` and auth SHA `e68fd0956a93aa549d01bfb125fa171125b036a48569b1ee060512a90e641e88`. The claim, durable dispatch-return, and worker-boot receipts were copied read-only from the server; local and remote file hashes match:

- `TASK88_GRPO_CLAIM.json`: `02fa9a7010b10515cfd8d56124dd990de15d1e2ff41bf862ff7270680353ecc9`.
- `DISPATCH_RETURNED.json`: `402b8011cf6b1d4ab6cadace0023f23be878a344655f9fe37cf93d49e5f58678`; child PID `2562618`.
- `WORKER_BOOT.json`: `4f0cd9beda0003e3281b0b1c73fcf4f9f0d13140251b821777d4aff544f09c5e`; boot counters were model calls 0, generation requests 0, optimizer updates 0.

At the 10:46:53Z snapshot, vLLM and policy/reference model initialization were visible in trainer logs and GPU memory was allocated across all eight cards (approximately 8.5–9.9 GiB/card). The worker process was alive. No accounting JSONL or optimizer-update metric had yet appeared, so training progress beyond model/runtime initialization was not established at that snapshot. Disk free was `879545270272` bytes. This is an in-progress engineering/training run, not an outcome. The claim is irrevocable: if the run fails or exits early, seal it and do not retry, resume, or replace it.

The initial remote static-inspection attempt using the first adapter copy stopped at `configure()` before any model/runtime work because it assumed an attribute not present on the frozen B2 module (`base.B2_RUNTIME`). That exact source copy is preserved in `runtime_bv3_exec_20261018_v1`; it produced no B3 config, status plan, authorization, claim, or run root. The narrow correction binds the shim/gate paths to the B3 adapter's explicit immutable `B2_RUNTIME` constant and is covered by a CPU test importing the actual B2 runner module. The corrected v2 copy is the only candidate runtime path for this campaign.

No claim has been created by this preparation. The conditional authorization is bounded to one fresh M0 run of exactly 20 updates/320 rollout slots and, only after complete valid export, one fixed DEV evaluation. Experimental activity must stop by `2026-10-20 07:00 Asia/Shanghai`; no new GPU dispatch after `2026-10-20 02:00 Asia/Shanghai`.
