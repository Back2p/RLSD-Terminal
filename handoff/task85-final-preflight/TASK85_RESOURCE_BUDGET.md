# Task85 resource budget and live observation

## Observation (server, read-only)

Host `lh4090-node031`, SSH endpoint `120.221.130.26:56015`; last detailed
snapshot: `2026-10-17T09:11:18Z` (UTC; 17:11:18 Asia/Shanghai).

| Resource | Observed | Interpretation |
|---|---:|---|
| RTX 4090 devices | 8 | UUIDs below |
| GPU memory allocated | 0 MiB on each | No memory allocated at snapshot; not reservation |
| GPU utilization | 0% on indices 0–6; 1% on index 7 | One card had nonzero utilization; not a completely idle snapshot |
| NVIDIA compute-app process rows | 0 | No active CUDA compute PID reported at snapshot |
| Host RAM total | 540,863,000,576 B | — |
| Host RAM available | 528,290,693,120 B | Above proposed 300 GB planning floor |
| Swap | 0 B | No configured swap; retain the available-RAM gate |
| `/mnt/data/ywj` free | 929,280,647,168 B | Below proposed pre-run requirement |
| Docker container | ID `c1635be4f670…`; name `/verl`, running 9 days | Device request `Count=-1`, capability `gpu`; all GPU devices remain assigned |

GPU UUIDs:

| Index | UUID | Memory | Utilization |
|---:|---|---:|---:|
| 0 | `GPU-76a1c4d1-4f62-4d52-081d-0d3406025924` | 0 MiB | 0% |
| 1 | `GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7` | 0 MiB | 0% |
| 2 | `GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39` | 0 MiB | 0% |
| 3 | `GPU-73ef710e-5c90-9bda-cd02-40f0295154ec` | 0 MiB | 0% |
| 4 | `GPU-c864a3c2-62de-9294-0351-07ac36735d4f` | 0 MiB | 0% |
| 5 | `GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a` | 0 MiB | 0% |
| 6 | `GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7` | 0 MiB | 0% |
| 7 | `GPU-5445fba8-bd1c-f11f-889b-280f85e7859c` | 0 MiB | 1% |

Other visible processes included a `ywj` AgentWorld tmux process and an
Apptainer helper. No Task83/84/85 trainer, `torchrun`, vLLM trainer, or Task85
run root was observed. No process was stopped, inspected inside a container,
or modified. The `sj` Docker has all GPUs mapped; memory utilization alone
cannot prove that its reservation was released. Prior verbal permission is
not a current scheduler/host reservation record, so exclusive access remains
unverified.

## Proposed numeric protection line (review proposal, not authorization)

1. **Disk:** require at least `1,100,000,000,000` bytes free immediately
   before start; preserve at least `1,000,000,000,000` bytes free throughout
   and after completion. The `100,000,000,000`-byte working reserve is a
   conservative allowance exceeding three times the historical 32.78 GB
   Task83 final-export size. No cleanup is permitted to satisfy it.
2. **Host RAM:** require at least `300,000,000,000` bytes available at the
   final preflight, with no active memory-pressure/swap escalation. This is a
   planning floor, not a measured Task85 peak: the frozen model tree is
   16,397,432,912 B, eight full-tree equivalents are about 131.18 GB, and an
   additional 128 GB runtime/offload headroom yields about 259.18 GB; this is
   rounded up to 300 GB. The current 528,290,693,120 B passes this proposed
   floor, but exact Task85 peak remains unknown.
3. **GPU ownership:** all 8 expected UUIDs must be visible and have no foreign
   compute process, and an explicit exclusive-use reservation/owner release
   must be evidenced. `0 MiB` alone is insufficient. The currently running
   `sj` container with `--gpus all` means the ownership gate is not met.
4. **Run root:** must be new and absent before any future authorization; this
   preflight did not create one.

## Storage estimate and uncertainty

Known reference sizes:

- Qwen3-8B merged-SFT model tree: `16,397,432,912` B, read in place; not
  copied by Task85.
- Task83 complete historical run root: `32,789,978,283` B.
- Task83 final export: `32,778,912,366` B.
- Task85 bounded generation allowance: at most 1,048,576 new tokens across
  32 rollouts (H8 × 4,096 generated tokens/turn). This does not include
  prompt-side token records or JSON field overhead.
- Task85 periodic checkpoints/HF exports: **not expected** because
  `ckpt_interval=0` and `hf_save_interval=-1`.
- Task85 final HF export: **expected**. The N20 `TurnCreditTrainerMixin.train()`
  calls `super().train()` and then calls `save_models()` when
  `turn_credit.save_final_export=true`. R2a's B0/U1/B1 return is inside the
  base trainer; it does not skip the wrapper's post-return export. Historical
  Task83 export size was `32,778,912,366` B.
- The entrypoint creates empty checkpoint/export directories before training.

Expected output comprises one HF export (~32.78 GB historical reference),
bounded rollout and per-token diagnostic evidence, parameter/update hash
summaries, and possible runtime temporary/cache files. Compact token-ID arrays
at the stated cap should be tens of MB; per-token JSON with IDs, positions,
regions, masks, and multiple log-probability fields can reach hundreds of MB
or more. Parameter/hash and sync ledger records are expected to be small
relative to a model export, but their maximum serialized size was not measured.
The frozen config disables periodic reference refresh; no disk-backed sync
payload was identified in the reviewed path, but runtime cache/temp peak is
not measured or capped. Exact serialization expansion and runtime transient
peak are therefore unknown. The proposed
100 GB write allowance leaves about 67 GB after the known export for logs and
transient writes; it is a conservative planning allowance, not a proven upper
bound. A future authorization must fail closed if the allowance is exhausted.

Current free space is `929,280,647,168` B: `170,719,352,832` B below the
1.1 TB pre-run threshold and `70,719,352,832` B below the 1 TB retained floor.
No cleanup was run. Disk gate: **FAIL**.
