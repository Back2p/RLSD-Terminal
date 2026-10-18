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

At the same snapshot, B3 status, authorization, claim, and run root were absent. The old `aw_tb_20260901` tmux session existed, but no Task88 trainer or vLLM process was present in the inspected process list. A fresh check is required immediately before any dispatch.

Required before one-shot dispatch: reverse-verified GitHub commit; server byte-hash verification of B3 runner/builder and schedule artifacts; pinned Python 3.12.14 runtime `inspect` pass; B3 plan and fresh resource preflight; B3-only authorization receipt; final live GPU/PID/RAM/disk check; no B3 run root/claim. If any preclaim gate fails, stop without claim. Once the exclusive B3 claim is written, any failure is terminal: no retry, resume, or replacement.

The first remote static-inspection attempt using the initial adapter copy stopped at `configure()` before any model/runtime work because it assumed an attribute not present on the frozen B2 module (`base.B2_RUNTIME`). That exact source copy is preserved in the new, unclaimed runtime directory `runtime_bv3_exec_20261018_v1`; it produced no B3 config, status plan, auth, claim or run root. The narrow correction binds the shim/gate paths to the B3 adapter's explicit immutable `B2_RUNTIME` constant. The correction is covered by a CPU test that imports the actual B2 runner module. A new server runtime version and fresh remote inspect are required; the v1 file is not overwritten.

No claim has been created by this preparation. The conditional authorization is bounded to one fresh M0 run of exactly 20 updates/320 rollout slots and, only after complete valid export, one fixed DEV evaluation. Experimental activity must stop by `2026-10-20 07:00 Asia/Shanghai`; no new GPU dispatch after `2026-10-20 02:00 Asia/Shanghai`.
