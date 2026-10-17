# Task85 Final Preflight — review bundle

**Disposition: `BLOCKED` / GPU and one-shot execution are not authorized.**

This bundle contains the final model-free preparation requested for Task85: a
proposed frozen B0/B1 task-and-slot manifest, an isolated Task83 V2 + Task84-R2a
source composition, source identities, a resource budget, and an execution
proposal. It does not contain an authorization, claim, launcher invocation,
model output, or training result. It must not be used to start a run.

The remaining hard blockers are:

1. At the final snapshot (2026-10-17 09:11 UTC), the server had
   929,280,647,168 bytes free, below the proposed 1.1 TB pre-run line and the
   1 TB post-run retained floor.
2. The `/verl` Docker container (`c1635be4f670…`) remains running with a GPU
   device request for all cards. No NVIDIA compute PID or allocated GPU memory
   was observed, but GPU 7 showed 1% utilization and this is not an exclusive
   reservation.
3. A proposed B0/B1 manifest is frozen in this review bundle, but Task85 has
   no separate execution authorization or claim. This bundle does not create
   either.

The original Task83 nested-vs-flat worker mismatch was resolved in the
independent Task85 composition by materializing the exact accepted R2a flat
worker bytes at the nested path selected by the Task83 entrypoint. The source
handoff and historical Task83 tree were not modified. 69 CPU tests and a
CUDA-hidden import check passed; actual FSDP/NCCL/vLLM execution remains
unknown.

Start with `TASK85_FINAL_PREFLIGHT_REPORT.md`, then review:

- `TASK85_SOURCE_IDENTITY.json` and `source/` — exact source composition and
  SHA256 inventories;
- `TASK85_B0_B1_MANIFEST.json` — deterministic, reward-blind proposed slots;
- `TASK85_CONFIG_DELTA.json` — review-only inherited settings and bounded work-volume delta;
- `TASK85_RESOURCE_BUDGET.md` — measured snapshot and proposed protection
  thresholds;
- `TASK85_EXECUTION_PROPOSAL.md` — bounded B0 → U1 → B1 acceptance and stops.

`SHA256SUMS.txt` binds the delivered package files except itself. The focused
source-tree checksum manifests under `source/` list each preserved source and
reference file. The accepted Task84-R2a candidate checksum list remains at
`../task84-r2a/CANDIDATE_SOURCE_SHA256SUMS.txt`.

The source copies are for review and identity comparison only. Task83 server
assets were not overwritten. No Task83 historical run data or model weights
are included.
