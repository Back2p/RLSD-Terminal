# TASK03 Partial Training and BASE Evidence (2026-09-28 UTC)

**Status: partial evidence preservation only; TASK03 is incomplete and remains hard-stopped under Protocol 159.** This record does not authorize checkpoint repair, another model call, update-10/update-20 endpoint evaluation, or TASK04.

## Scope and integrity

On 2026-09-28 UTC, the server artifacts listed in `TASK03_PARTIAL_COPY_SHA256SUMS` were copied from `lh4090-node031` into this append-only evidence package. Local SHA256 values match the server values obtained during the same read-only inspection. The original frozen `SHA256SUMS` and run outputs were not modified.

The transferred files are limited to numeric/accounting telemetry and the BASE canonical ledger (`RUN_STARTED.json`, `summary.json`, `events.jsonl`, `trajectories.jsonl`). The following raw-text-bearing files were deliberately not copied: training `metrics/provenance.jsonl` (27,174,766 bytes), training `runner.log` (1,105,202 bytes), and BASE `assistant_outputs.jsonl` (1,121,568 bytes). Their server-side SHA256 values are recorded below; the source files remain untouched on the server:

| Server artifact retained in place | Bytes | SHA256 |
|---|---:|---|
| `runs/task03_grpo_seed17_fullft_20updates/metrics/provenance.jsonl` | 27,174,766 | `06f68e5718868d4acf495828eda8e8f3b283fb99c2bf874b4d8d770ed8d321dd` |
| `runs/task03_grpo_seed17_fullft_20updates/runner.log` | 1,105,202 | `b78796fa9d6640bcca3d6f63a03fae24de036add621becaff4429258af4c3c1c` |
| `runs/eval_base_reference/assistant_outputs.jsonl` | 1,121,568 | `f3a4ad3b008b2e527d81a6cd3f6f3ee3aae824d6f04f6649e61b868877687d00` |

## TASK03 GRPO training evidence

- Run: seed17, full fine-tuning, frozen 20-update schedule; server run exit code `0`.
- Wall time: `2026-09-28T16:56:26Z` to `2026-09-28T21:15:46Z` (4 h 19 min 20 s).
- Training ledger: 20/20 optimizer-step events, all marked finite; 320/320 canonical training reward rollouts; 2,063 target-model generation-request attempts; critic calls 0; teacher forwards 0.
- Three checkpoint/export pairs were recorded at updates 5, 10, and 20.
- Training-batch success counts below are diagnostics from training rollouts, **not endpoint capability results**. Their sum is 154/320; do not compare this as an endpoint score.

| Update | Training successes / 16 | Generation-request attempts |
|---:|---:|---:|
| 1 | 8 | 96 |
| 2 | 10 | 97 |
| 3 | 3 | 116 |
| 4 | 8 | 84 |
| 5 | 5 | 103 |
| 6 | 10 | 105 |
| 7 | 10 | 107 |
| 8 | 6 | 118 |
| 9 | 7 | 95 |
| 10 | 8 | 92 |
| 11 | 8 | 101 |
| 12 | 11 | 103 |
| 13 | 5 | 112 |
| 14 | 7 | 99 |
| 15 | 8 | 110 |
| 16 | 9 | 105 |
| 17 | 11 | 104 |
| 18 | 5 | 115 |
| 19 | 8 | 96 |
| 20 | 7 | 105 |

The optimizer ledger records 20 finite steps; its maximum logged `raw_grad_norm` is `177648368.0`. This is preserved as a raw diagnostic only; this record does not infer an applied-gradient magnitude, instability, or efficacy from it.

## Runtime-matched BASE endpoint

The copied canonical ledger has 40 trajectory rows plus one `file_created` placeholder. `summary.json` records 40/40 completed trajectories, 22 successes (55.0%), 270 model-generation requests, mean turns 6.75, parser-failure count 20, timeout count 0, runtime-failure count 0, and optimizer/critic/teacher/blind/formal/Terminal-Bench counters all 0. Scope is `IN_POOL_PRELIMINARY_TASK03_ENDPOINT`; this is a single-seed, in-pool preliminary endpoint, not a held-out or generalization result.

The update-5 checkpoint endpoint attempt remains a hard stop: runner exit code 1 occurred at vLLM initialization before generation due to the exported `FSDPQwen3ForCausalLM` architecture not being registered in the pinned runtime. It has 0/40 canonical endpoint trajectories; this is **not** a zero-reward result. Do not retry update 5 or evaluate updates 10/20 under the existing authorization.

## Current host snapshot and boundary

At inspection, `/mnt/data` had `1,642,552,393,728` bytes free, above the 1.1 TB guard; all eight RTX 4090s reported 0 MiB allocated. No TASK03 runner or evaluation process was active. An unrelated legacy Terminal-Bench/AgentWorld tmux process was observed and left untouched.

TASK03 cannot produce its registered 5/10/20 endpoint curve or `U*` until the checkpoint/runtime loadability blocker is addressed under a separate explicit main-branch authorization and the required model-free compatibility preflight. TASK04, further checkpoint evaluations, and all other model work remain unstarted and unauthorized. Blind evaluation and Terminal-Bench remain unrun. Preserve all remote artifacts; do not repair, retry, delete, or overwrite under this record.
