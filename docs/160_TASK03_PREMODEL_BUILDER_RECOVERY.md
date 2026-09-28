# TASK03 Model-Free Builder Recovery

Date: 2026-09-28

## Incident

The first TASK03 model-free build used the pinned remote interpreter
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` (Python 3.12.14) and
stopped before any model initialization, generation, training, or evaluation.
The failure was an exact resolved-config diff whitelist mismatch in
`_config_for_task03`, not a scientific/configuration mismatch.

The whitelist included five assignments whose values were already identical
to TASK02 (`resume_mode`, `resume_path`, `eval_before_train`,
`eval_interval`, and `hf_save_interval`). The observed changed-path set
contained the intended TASK03 output paths, event/accounting paths, checkpoint
schedule, and training parquet only. The original equality guard correctly
failed closed.

The original builder created its output tree and wrote the deterministic
80-row parquet before evaluating that config guard. Preserve that failed
pre-model root unchanged at:

`/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928`

Its only file is
`data/task03_train_seed17_schedule20001_20020.parquet` (96,387 bytes,
80 rows, frozen source schema; SHA256
`f25169637f4db37a1b0fca4b9af4c1b1a26ae4e22144ca54a903db8ded659463`).
No manifest, launcher, model output, checkpoint, or evaluation output was
created there. It is not a canonical run input and must not be resumed,
overwritten, or deleted.

## Narrow engineering repair

- Remove the five no-op assignments from the exact config-diff whitelist;
  retain the equality guard over every actually changed path.
- Move resolved-config and runtime-source transformation checks before
  output-root creation, so a model-free contract failure leaves no partial
  root.
- Use a new unique output root
  `/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build02`;
  the sealer and builder agree on this path. This preserves attempt 01 and
  does not alter model, data, seeds, optimizer, sampling, update count,
  checkpoint schedule, or evaluation contract.
- Add regression tests for exact changed paths and for config validation
  preceding output-root creation.

The fixed tool files are committed and their GitHub-main contents were
reverse-compared byte-for-byte with the local sources (5/5). The local
model-free suite passes 17/17. Before building attempt 02, stage these exact
committed sources in a unique remote tooling directory, verify SHA256, run
the same suite under Python 3.12.14, then run the builder. Continue to
verify the resulting frozen manifest and all source hashes. No model calls
are authorized by this recovery.

## Accounting

At incident close: model calls=0, training rollouts=0, optimizer updates=0,
critic calls=0, teacher forwards=0, endpoint evaluations=0. The earlier
3.10.12 interpreter check was only a no-model syntax/unit-test invocation;
the pinned 3.12.14 suite was subsequently run and passed. No files from
the old project venv were used to build the package.
