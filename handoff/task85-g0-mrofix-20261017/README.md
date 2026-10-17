# Task85 G0 MROFix — review handoff

**Disposition: CPU-only repair complete; Task85 G0 remains blocked pending Supervisor review. GPU execution is not authorized by this handoff.**

This package addresses only the Task85 sampler MRO bypass and the post-`super().train()` HF export hook. It preserves the frozen Task83 runner and data, adds a Task85-only runtime Mixin/entrypoint, and records how the 32 planned manifest slots will bind to runtime-generated UUIDs without changing UUID generation.

Start with `TASK85_G0_MROFIX_CLOSEOUT.md`, then inspect `TASK85_G0_MROFIX_CONFIG_DELTA.json`, `TASK85_G0_MROFIX_TEST_RESULTS.md`, `TASK85_G0_MROFIX_REAL_DATASET_EVIDENCE.json`, `TASK85_G0_MROFIX_RUNTIME_IDENTITY.json`, `TASK85_G0_MROFIX_SOURCE_SHA256SUMS.txt`, `TASK85_G0_MROFIX_CODE.diff`, and `TASK85_G0_MROFIX_PACKAGE_SHA256SUMS.txt`.

The Task83 parquet, model/tokenizer tree, runtime modules, and Task84-R2a sources are preserved input evidence. The new candidate source is under `../task85-final-preflight/source/task85_composed/`; no Task83 historical file was edited. Prior Task85 preflight checksums remain historical for commit `2ca0a72954747203f61152fc26dab9ee8209f193`; use the new MROFix source checksum inventory for the candidate included here.

No Task85 claim or run root was created. No model weights were loaded, no CUDA device was exposed, and no model generation, optimizer, or evaluation was performed. A test-only CPU fixture exercises the base trainer's B0/U1/B1 branch; it is not a training result.
