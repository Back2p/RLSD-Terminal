# Task85 preflight handoff

This package records model-free startup preparation for the proposed Task85
B0→U1→B1 GRPO diagnostic. It is based on Task84-R2a review commit
`0fc6acaa0bbcd659696102bfc952789320bee55d` and is **not an execution
authorization**.

## Read in this order

1. `TASK85_PREFLIGHT_REPORT.md` — observed evidence, status, and blockers.
2. `TASK85_EXECUTION_DRAFT.md` — bounded execution contract for review; all
   model/GPU actions remain disabled pending separate authorization.
3. `TOKENIZER_OFFSET_PROBE.json` — machine-readable result of the CPU-only
   synthetic tokenizer/offset check.
4. `SHA256SUMS.txt` — hashes of this package's review files.

The Task84-R2a source, CPU tests, hashes, and 64/64 result remain in the parent
commit's `handoff/task84-r2a/`. This package contains no model weights,
authorization JSON, raw task prompts, raw trajectories, credentials, SIFs, or
private environment dumps. No server run root, claim, or Task85 authorization
was created.

## Decision boundary

The tokenizer probe establishes only that the pinned Qwen3 custom template and
Task84-R2a region mapper agree for one synthetic assistant/observation/
assistant message sequence. It does not prove production rollout identity or
authorize a model call. See the report for remaining gates.
