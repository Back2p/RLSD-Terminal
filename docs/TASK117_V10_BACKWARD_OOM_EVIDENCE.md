# Task117-Rebuild-C v10: Backward OOM evidence

## Scope and status

- Run: `task117-rebuild-c-v10-seed17-five-updates`
- Execution commit: `924bc3063a40afe70187e12f18fd847aaba3b6f3`
- Outcome: `TRAINING_FAILED / ONE_SHOT_CONSUMED`; history remains sealed.
- This note records the existing run only. No model was reloaded, and no GPU work was run while preparing this report.

## Observed progress before failure

The saved v10 report records 16/16 complete Episodes, 11/16 verifier-positive rewards, 16/16 valid Critic responses, 101 numerical Turn Credits, and 58 real plus 6 coordinated dummy Teacher forwards. The failure happened during Student `loss.backward()`; optimizer updates remained 0/5. These facts establish that rollout, verifier, Critic parsing, and Teacher execution reached their respective stages. They do not establish that RLSD produced an optimizer update or improved capability.

## First recorded exception

The server log ends with a CUDA OOM from autograd backward:

```text
torch.OutOfMemoryError: CUDA out of memory. Tried to allocate 6.79 GiB.
GPU 0 total capacity 22.03 GiB; free 4.15 GiB.
This process used 16.02 GiB including non-PyTorch allocations;
15.29 GiB was allocated by PyTorch and 105.30 MiB reserved but unallocated.
Another process used 1.79 GiB.
```

The trainer wrapper exited with code 1 at `2026-10-25T02:43:51+00:00`. The exception locates the immediate failure at backward. It does not establish a single exclusive root cause; concurrent GPU use and allocator state are part of the recorded context.

## Saved per-rank memory evidence

The v10 snapshot (`task117_v10_teacher_student_memory_v1`) for rank 2, global step 1, local step 1 records:

| Stage | Allocated after | Peak allocated | Peak reserved | Turns | Prompt / Action |
|---|---:|---:|---:|---:|---:|
| Teacher | 1.177 GiB | 4.654 GiB | 16.793 GiB | 8 | max prompt 5710, max action 4096 |
| Student | 15.294 GiB | 17.613 GiB | 18.111 GiB | 8 | max prompt 5630, padding ratio 0.38365 |

Rank 3 records effectively the same Student peaks. Ranks 0 and 1 had seven real Turns and lower Student peak allocation, about 7.25 GiB. These are observations from one run, not a capacity guarantee for a future run.

## Source evidence and hashes

Original read-only server evidence paths:

- `/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates/run/TASK117_V10_TRAINING_20261025.log`
- `/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates/run/metrics/terminal_rlsd_evidence/teacher_student_memory/rank_00.jsonl`
- `/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates/run/metrics/terminal_rlsd_evidence/teacher_student_memory/rank_01.jsonl`
- `/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates/run/metrics/terminal_rlsd_evidence/teacher_student_memory/rank_02.jsonl`
- `/mnt/data/ywj/task117-rebuild-c-v10-seed17-five-updates/run/metrics/terminal_rlsd_evidence/teacher_student_memory/rank_03.jsonl`

SHA256 values read from the server:

```text
984553f41a9aaf77411a5cab1d2e648b5882425f4a7f32bdb461531412d68066  TASK117_V10_TRAINING_20261025.log
1bf36b49e3a83789f51961cb60b9dfb671303d1d7d70098ba285acc433d12b35  rank_00.jsonl
868f7ab214de70bfba3d04a71f65b2f158a0b172705b2aeec0f8598eb23f665f  rank_01.jsonl
cf5ad23f405d4cabf3a543ecef93e6eb43ba83c1249e8d39788206c95fe32730  rank_02.jsonl
ccf5459bf8c708a41d52910bfd41264b34238548a72773e69a78e9fd73e0c009  rank_03.jsonl
```

The tracked summary preserves the digest values and the original server paths; the original run files remain untouched on the server.

## Code-path observation motivating v11

In the v10 Worker, Teacher scoring was locally chunked, but all Student TurnRecords were packed together and sent through one gradient-bearing forward. The resulting logits remained referenced until entropy was computed after `backward()`. This creates a concrete memory-lifetime and padding risk consistent with the observed high Student allocation, but the saved trace cannot prove that either condition alone caused the OOM.

The v11 change therefore uses local per-Turn padding and releases each Student chunk graph immediately after its own backward, while preserving the rank-local token-mean objective and Episode-level KL normalization. This is an engineering remediation hypothesis until real FSDP/NCCL and GPU execution are independently authorized and observed.
