# Protocol205 review — 2026-10-08

Decision: model-free engineering only; no production model-call authority.
See Protocol205 and its SHA-bound review authorization for acceptance criteria.

The reviewed research branch and GitHub remote both pointed to
`a35f062fe428e0ab3872884de0ee3645567b01cd`. Inspection confirmed the second
model-free loader call after runtime imports, and the probe lambda that bypassed
that loader. Repairing only the child without repairing test fidelity is insufficient.

Fresh SSH snapshot on lh4090-node031, approximately 2026-10-08 06:20 UTC:

- Eight GPUs occupied, 21,707–22,283 MiB each, sampled utilization 100%.
- Two groups of vLLM workers: PIDs 2091318–2091321 and 2051283–2051286.
  Their experiment ownership is not established by this snapshot. Do not stop them.
- `/mnt/data` free: 1,307,678,011,392 bytes; unchanged reservation:
  50,000,000,000; projected: 1,257,678,011,392; guard: 1,100,000,000,000.
- P204 server claim SHA remains
  `aabb57634306078daf85b0b6bcd9ecc05ab9e93b478856f6b3034673d06e6dba`.

This is a read-only snapshot, not Gate C PASS. GPU-idle qualification currently
does not pass. Resolve process ownership read-only and wait for legitimate
availability; no process termination, cleanup or resource stealing is authorized.
This review did not launch models, training, evaluation or a new claim; that
does not imply zero activity by other server workloads.

Next deliverable: a repaired, faithfully tested pre-loader path with an old-bug
negative control, then A–D closeout. R3 capability result remains unavailable.
No authorization JSON for production should be generated merely because the
documentation or unit tests pass.

Pinned-server suite result: commit
`2a6ce92f13336f0653550447d3ab05e0faa5c39d`, 230 passed, zero
failed/skipped/errors, 25.30s; Python compilation passed. The two earlier
Gate-B attempts failed only because one test assertion escaped its temporary
path patch; both attempts are separately preserved, and the corrected full
suite passed.

Gate C was rechecked at 2026-10-08 06:34:19 UTC. Two owner-sj vLLM groups
occupied all eight GPUs at 100% utilization. Their experiment ownership is
unverified, so they were left untouched. Disk projection passed its guard.
Gate D was not run because Gate C's GPU-idle requirement was false.
