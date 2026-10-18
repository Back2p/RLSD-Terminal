# Task89 R4 preclaim report

Captured: 2026-10-18 18:47:55 UTC (2026-10-19 02:47:55 Asia/Shanghai)

## Decision

`TASK89_PRECLAIM_PASS_PENDING_FINAL_GITHUB_EVIDENCE_BINDING`. No training claim or training run root exists. The one-shot has not been consumed. This report does not itself authorize any experiment beyond the conditional authorization already frozen in `Back2p/RLSD-Terminal#4` and Supervisor comment `6253149001`.

## Immutable source and input identity

- R4 source branch: `codex/task89-r4-preclaim-20261019`
- Exact source-package commit: `38a5709a2a1f86ebcfd2943444cd0e41ec8c5ccc`
- GitHub reverse-read: all 11 published source/evidence files matched the local bytes exactly.
- Source SHA256 ledger: `handoff/task89-r4/SHA256SUMS.txt`; all 9 listed source/evidence entries pass `sha256sum -c` locally and on `lh4090-node031`.
- Exact M3 tree: `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` (17 files, 32,778,904,174 bytes).
- Task89 training schedule SHA256: `731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf`; canonical SHA256 `9cd2126148405f92c88c688f6c6ed71620d59c97d34f8928ec8c09aeb91228fc`.
- Production DataLoader replay: 5 batches; 80/80 unique runtime roots; 640/640 unique turn seeds. Frozen training Parquet SHA256 `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`.
- Frozen Task86 40-slot DEV manifest SHA256: `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.

## CPU/runtime gates

- Host: `lh4090-node031`; pinned Python 3.12.14 at `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`.
- R4 model-free tests: 7/7 PASS in the pinned environment, including two tests through the actual immutable Task88 `worker_main()` contract: missing `arm` fails before claim/model access; `arm="B"` reaches the preclaim run-root guard.
- Real CPU Ray child import/deserialization gate: `TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_PASS_NO_MODEL`, evidence SHA256 `de85f8868818ada8b2cfe4278239e37bcbb6df99ea44834fc740593a1f3e0f0b`.
- Exact Task83 trainer, Task86 adapter/runner/preflight and Task88 worker/config hashes match frozen values. Qwen3 config/template and the Task89 resolved config checks pass; the only scientific configuration change is LR `3e-7`. The config confirms fresh optimizer, seed 17, five updates, 80 rollouts, H8, TP4/SP2, temperature 0.7, top-p 0.95, KL 0.001, and final-U5-only export.
- R4 plan includes `arm="B"`, validates the immutable worker schema, and enforces the UTC dispatch deadline `2026-10-19T18:00:00Z` (2026-10-20 02:00 Asia/Shanghai).

## Fresh plan and preflight

- Plan canonical SHA256: `62509af8f8d25d75be5c35b6bf990545c515e56658babe0dc05c6c73feca587d`.
- Plan file SHA256: `d26e420b4fdead056e26195900b9f41b5874f763ba0b1773e79f8c67b0f7436b`.
- Fresh preflight status: `TASK89_PRECLAIM_PASS_PENDING_GITHUB_REVERSE_VERIFICATION`.
- Preflight file SHA256: `72df763bb09619dbc79d67cb2b8c5933bc08f8ca8a31f28918a54f70e387485f`.
- Plan schema/arm: `task89-m3-low-lr-grpo-one-shot-plan-v1` / `B`; source commit matches the R4 package commit above; 5 updates and 80 rollouts.
- At capture: `TASK89_GRPO_CLAIM.json` absent; training run root absent; R4 authorization absent. Model/generation/rollout/optimizer/critic/teacher/evaluation counters are all zero.

## Fresh resource snapshot

- 8/8 expected GPU UUIDs present; each 0 MiB used; compute PID list empty. GPU utilization was 0–2% instantaneous background samples.
- `/mnt/data/ywj` free: `846,208,380,928` bytes.
- Frozen reservation estimate: `135,351,026,908` bytes; projected free: `710,857,354,020` bytes; runner's disk guard: `150,000,000,000` bytes; post-run free floor: `100,000,000,000` bytes.
- `MemAvailable`: `527,421,374,464` bytes of `540,863,000,576` total.
- No active relevant trainer/Ray/vLLM service was found. The existing tmux launcher and `sj` Docker wrapper were recorded as non-blocking wrappers and left untouched; no container was entered or modified.

## Preserved failed preclaim

R3 plan/preflight remain immutable and retired: plan `e4e9831265a37b37040b9135268a737df4d4175dad947cf16df8d45fbae63ccb`; preflight `8443f92cde261a77a00f036d6aab8a021969c354eea0d9794f1228e909b12346`. R3 omitted the required worker `arm` field. R4 uses a separate directory and does not overwrite R3.

## Boundary

No training has started. This report records preparation only. Any later dispatch must use the exact GitHub-bound source, plan, preflight, and authorization bytes; it must be preceded by a fresh resource gate and occur before the frozen dispatch deadline. After claim creation there is no retry, resume, or redispatch.
