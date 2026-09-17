# Formal v2.1 HF Source Staging and DEV Replay

Status: `BLOCKED_SOURCE_STAGING`

This task stopped before inventory and replay because the exact pinned Hugging
Face dataset revision could not be resolved from the server within bounded
network timeouts. No fallback to dataset `main` or the GitHub source checkout
was used.

## Stage result

| Field | Result |
|---|---|
| Dataset | `obiwan96/endless-terminals` |
| Requested revision | `26ecf78458e7f756e4d06780d5fbf3dd78e91815` |
| Exact revision resolved | `NO` |
| Payload staged | `NO` |
| Local staging path | `/mnt/data/ywj/formal_v21_source/endless_hf_26ecf78` |
| Payload bytes | `0` (only empty-directory metadata observed) |
| huggingface_hub | `0.33.1` |
| Current free space | `539032645632` bytes |

The first `HfApi.repo_info` plus `snapshot_download` attempt was bounded at 30
seconds and produced no payload. A second exact-revision `repo_info` probe was
bounded at 5 seconds and returned exit code `124`. Evidence is retained under
the project-owned server paths recorded in
`docs/evidence/formal_v21/hf_snapshot_stage_manifest.json`.

## Phases not started

Because exact staging failed, the following were not performed:

- full HF metadata inventory;
- historical collision check against staged HF tasks;
- DEV batch freeze;
- initial/final verifier replay;
- `solution/solve.sh` witness execution;
- task-specific or global harness changes;
- Qwen3-8B reward screening;
- optimizer updates;
- blind identity selection or evaluation.

Therefore source metadata eligibility, fresh capacity, replayability, and the
100-task untouched-reservoir gate are `NOT MEASURED`, not zero. The source is
not ready for a new Formal-v2.1 preregistration.

## Safety

- No prior scientific asset was deleted or modified.
- No dataset payload was uploaded to GitHub.
- No task was consumed as DEV-only.
- No target-model or verifier replay process remains from this attempt.
- The only terminated workers were the staging workers started by this task;
  unrelated processes were not touched.

The next permitted action is to provide project-owned access to the exact
revision, then rerun the staging gate. It is not permitted to silently use
`main`, regenerate tasks, or proceed to Formal-v2.1 training.
