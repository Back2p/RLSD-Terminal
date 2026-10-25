# R3 closeout erratum: completed trajectory count

This is an additive correction; the original R3 Claim and failure receipt remain unchanged.

- Run: `task117-v12-step3-dev40-r3-20261026`
- Original disposition: `FAILED_ONE_SHOT_CONSUMED / DEV40_NOT_RUN`
- The frozen failure receipt reports `completed_trajectories: 1` because the old error path counted every non-empty JSONL line.
- The original `run/trajectories.jsonl` contains exactly one line: `{"event":"file_created"}`. The pinned Core writes this initializer before model-engine initialization; it is not a completed slot.
- Corrected count: **0 completed trajectories**; model calls: **0**; DEV40 score: **NOT_RUN / not computable**, not `0/40`.

The original receipt is preserved byte-for-byte. The repaired counter now requires a canonical Task86 result row with the run condition, task ID, seed, slot, binary reward, matching turn count/turns, and termination cause. The same canonical-row filter is used for successful trajectory readback, so initializer events cannot inflate success or failure counts.
