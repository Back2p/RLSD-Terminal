# Task88 pre-claim identity and resource closeout

Snapshot: 2026-10-18 08:14 UTC (Asia/Shanghai 16:14). This is a model-free pre-claim report, not evidence of training.

## Decision boundary

Task88 Issue #3 supplies conditional authorization for the two independent, one-shot arms after their gates pass. This report does not claim or dispatch either arm. At this snapshot both run roots and claim files are absent; model calls, generation requests, optimizer updates, critic/teacher calls, and DEV trajectories are all zero. Arm A remains first priority; Arm B is frozen before observing any new outcome and must run sequentially, not concurrently.

## Frozen scientific plan

| Arm | Initialization | Fresh updates | Fresh rollout slots | Schedule canonical SHA256 |
|---|---|---:|---:|---|
| A | sealed Task86 M3 export | 15 | 240 | `9f83e751bcc23ee526aeb5a430a5d505b72e572c233109ae19db68ba2bbd9e14` |
| B | exact Task83 M0 merged-SFT initializer, no Task86 added SFT | 20 | 320 | `16b0f63488519795da874c032383ed35c8744c9fc520a79adaf397971454a83a` |

Both arms use only the same ten previously verified Task86 TRAIN task IDs/SIFs. They retain Task86 pure-GRPO settings (seed 17, LR 1e-6, temperature 0.7, top-p 0.95, KL 0.001, TP4/SP2, H8, context 36,608, four rollouts per prompt, batch 4, fresh optimizer, no resume). A and B differ only by the predeclared initial weights, schedule/update budget and independent operational output paths. No Task87 environment, new SFT, Hindsight/RLSD, blind evaluation, or Terminal-Bench is included.

The corresponding resolved configs and config manifests are attached. Training-time evaluation and periodic checkpoints are disabled; only the normal final export after successful completion is enabled. Arm A/B schedule parquet SHA256 values are respectively `58caf99a8bf133eef54d08ba9f2f6fc86f64ca39999f280f7aed0ed708b38656` and `f5d0885c420fc5023d6e57d17ffb6a0abd4c36a723d054799b1375452bae2b46`.

The previously observed Task86 DEV baseline remains M3=24/40. Any repeated use of the same 40 slots remains DEV-only, not blind, external generalization, or significance evidence.

## Runtime identity and version reconciliation

Pinned server runtime: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14. The same environment reports:
- `importlib.metadata.version("torchdata") == "0.11.0"`;
- `torchdata.__version__ == "0.11.0+cpu"`;
- imported module path `.../site-packages/torchdata/__init__.py`;
- `torchdata/__init__.py` SHA256 `21a12f0c7381d5faeab810b5027d1f1ded4ec912ade48a94272c50737ba7bb45`.

This is not a runtime mismatch: the frozen schedule builder records the module's self-reported version (source line 269), while the Task88 runner gates the installed distribution metadata. The exact schedule builder is SHA256 `46c9dc6b6f523961e81114064efd34aa3c2c738f1c78592896f96b746dd03de0`; its Git blob matches the already published `handoff/task88/build_task88_schedule.py`. Both version values were read from the same pinned interpreter and package tree. No code, schedule, or scientific parameter was changed to reconcile them.

The exact execution schedule JSON copies are included separately from the canonical handoff schedules. Arm A's runtime copy is byte-identical to the already published schedule object. Arm B's execution copy has a different raw-file digest from the earlier canonical handoff file but the same frozen canonical SHA256 above; both representations are retained, not overwritten. The execution plan binds the exact runtime schedule and parquet file hashes.

## Model and child compatibility gates

- M0 tree SHA256: `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`.
- M3 sealed source tree SHA256: `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab`.
- M3's Task88 metadata view changes only the copied `config.json.architectures` label to native `Qwen3ForCausalLM`; model weight files are linked read-only to the sealed source tree and individually checked. Source weights are not modified.
- CPU `AutoModelForCausalLM.from_pretrained` compatibility checks passed for M0 and M3: 399/399 tensor keys and shapes match. No forward, CUDA initialization, generation, or optimizer step was run.
- A real CPU Ray child selected the pinned Qwen3 template for both models. Attestation status is `TASK88_REAL_CPU_RAY_CHILD_TEMPLATE_GATE_PASS`, SHA256 `2f7c3ef59d9031ad4600c292fbb222c54309b982898da386835c1c1924b7c32f`. This proves child/template selection only, not distributed training or vLLM resident-weight behavior.

## Resource gate

Fresh per-arm preflights on `lh4090-node031` found all eight expected RTX 4090 UUIDs, 0 MiB allocated on every card, no compute PIDs, no matching Task83/88 trainer processes, and about 527.5 GB available RAM. The live snapshots are attached in each preflight JSON.

Disk:
- Arm A free bytes: 879,615,389,696.
- Arm B free bytes: 879,615,299,584.
- Reserved bytes: 150,000,000,000.
- Estimated peak Task88 output: 82,737,677,532 bytes.
- Required post-run free floor: 100,000,000,000 bytes.

Thus both snapshots exceed reserve + estimated output + post-run floor by more than 546 GB. No cleanup was performed. A labmate's Docker container remains present and GPU-mapped, but it was not entered, stopped, or modified; no compute process was visible. GPU dispatch remains subject to the fresh live recheck immediately before claim.

## Preflight receipts and one-shot boundary

- Arm A plan SHA256: `a712d2b43a549cc1a47e38da54b18b390367c68e6e9728676fe98a32177beb40`.
- Arm A preflight file SHA256: `e462611d1a75fa6c3ea4fa3b743b5b3fc2a6996830fd4b6e2cce44ea3e579e49`.
- Arm B plan SHA256: `241d2a14095f05fa13f1c19d5d48710e7dac77e0ad88c00381fdcba38fdb3fe6`.
- Arm B preflight file SHA256: `8b07c070be1f5627cd50770c575f82b7f95afba5095532a38106b304a5a55635`.

Both preflights state `TASK88_ARM_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH`, bind the exact plan, and report no claim and no run root. Dispatch code requires the plan and authorization digests, performs a new resource check, exclusively creates and fsyncs the claim, then immediately launches once. A consumed claim is final: no retry or resume. Current status is therefore **preclaim gates PASS; no training has started**.
