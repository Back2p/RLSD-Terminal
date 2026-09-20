# Formal v2.2 Endless Environment Readiness Result

Date: 2026-09-20  
Audit scope: one fresh public Endless task, no model inference

## Decision

Status: `PARTIAL_READINESS_CONTINUE_WITH_RUNTIME_PRECONDITIONS`

The public Endless source is viable enough to continue auditing, but this audit does **not** establish a formal v2.2 training pool. One fresh task was staged from the fixed public dataset revision and built into a user-space Apptainer SIF. The task preserved persistent state, reset isolation, expected pristine-verifier failure, reference-solution completion, and teardown. Two runtime conditions remain explicit: the reference contract requires `umask 022`, and the official `tests/test.sh` wrapper downloads `uv` from `astral.sh`, which timed out on the shared server.

No Qwen call, target-model reward rollout, optimizer update, critic call, teacher forward, guideline use, or formal evaluation occurred.

## Source and identity

- Official source repository: `https://github.com/kanishkg/endless-terminals`
- Source commit: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- Public dataset: `obiwan96/endless-terminals`
- Dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Fresh canary: `task_000000_015c9641`
- Historical exclusion scan: task ID was not found in the repository-side exclusion inputs used for this audit.
- Data handling: the task was downloaded on the networked Mac and relayed to the server because direct server HF access timed out.

The canary is now `DEV_CANARY_CONSUMED` and must be permanently excluded from any future blind or training pool. Running the official reference solution/verifier is a source-readiness check, not target-model screening.

## Asset contract

The relayed task contained 11 expected files: Dockerfile, Apptainer definition, task metadata, initial/final tests, instruction, task TOML, solution script, verifier wrapper, and two solution summaries. Source and staged file SHA256 values are recorded in:

[endless_environment_readiness_manifest.json](evidence/formal_v22/endless_environment_readiness_manifest.json)

The staged source tree was copied byte-for-byte. The server-side task asset total was 1,630,032 bytes; the relative file-hash manifest SHA256 was `7bfeb517dbd9ba3e405760faa53aede361b08bd56bf25ef2108bdfb78cca55ab`.

## Runtime gates

| Gate | Result | Interpretation |
|---|---|---|
| HF-to-server relay | PASS | Local download and server-side file hashes matched. |
| Ubuntu base SIF | PASS | Existing project-owned SIF, 30,027,776 bytes, SHA256 `05ee501e...427b1`. |
| Fresh task build | PASS | User-space Apptainer 1.5.3 built `container.sif`; no sudo/system change. |
| Persistent episode | PASS | A later command read the file produced by the earlier command in the same instance. |
| Reset isolation | PASS | A new instance had no prior `/home/user/uptime` state. |
| Pristine final verifier | PASS as a negative contract | It failed before the solution, as an unresolved task should. |
| Reference solution | PASS with `umask 022` | The official `solve.sh` produced the required health-check file. |
| Final verifier | PASS with `umask 022` | Four final-state tests passed. |
| Teardown | PASS | Instance list was empty after normal stop; no audit worker remained. |

The task's initial-state suite has two deterministic local checks that pass. Its external `example.com` check was transport-flaky: direct curl succeeded in bounded probes, while a pytest invocation also observed a timeout/return code 56. This is recorded as an external network condition, not a task-quality failure.

The official `tests/test.sh` wrapper was also attempted in a fresh instance. It reached `apt-get` successfully but timed out while downloading `https://astral.sh/uv/0.9.5/install.sh`. Therefore the complete official wrapper is not yet reproducible on the shared server without an explicit dependency/network decision.

## Important runtime finding

The server's root-mapped instance inherited `umask 0002`. The official solution creates `/home/user/uptime` with the process umask; without correction, the final verifier observed mode `0775` instead of the contract's required `0755`. Replaying with an explicit `umask 022` made the reference solution and all four final tests pass.

This is a runtime reproducibility precondition, not a change to the task, verifier, or scientific protocol. A future runner must set and hash this runtime setting before any model screening.

## Recommendation

Continue the Endless audit rather than rejecting the public source. The source has the right environment/verifier/reference-solution shape and one fresh canary is materially runnable. Do not yet start difficulty calibration or Qwen screening.

Before broad materialization, freeze:

1. the official verifier dependency strategy, because `tests/test.sh` performs an external `uv` installation;
2. `umask 022` (or an equivalent task-preserving runtime contract);
3. a model-free structural qualification sample and an exclusion manifest;
4. the rule that this canary is excluded permanently.

The exact server paths, SIF hashes, log hashes, and counters are in the machine-readable manifest linked above. No files outside the project-owned YWJ tree were modified, and no files were deleted.
