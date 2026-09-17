# Formal v2.1 GitHub-Native TermiGen Source Audit

Status: `BLOCKED_GITHUB_SOURCE_ACCESS`

This task stopped during source staging. The exact pinned GitHub commit could
not be resolved or downloaded from the lab server within bounded attempts, so
no source-contract or runtime conclusion is made about TermiGen itself.

## Staging result

| Field | Result |
|---|---|
| Repository | `ucsb-mlsec/terminal-bench-env` |
| Requested commit | `03bddac74ada2fa344df0e93b4a3ace2034294d1` |
| Exact commit verified | `NO` |
| Repository payload staged | `NO` |
| Local project path | `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env` |
| Local bytes | `69049` (partial git metadata only) |
| Task directories | `NOT MEASURED` |
| Current free space | `539032518656` bytes |

A bounded `git fetch --depth 1` produced no remote output or objects. A second
exact-commit `git ls-remote` probe timed out with exit code `124`. The workers
started by this task were normally terminated after the bounded attempts; no
unrelated process or prior scientific asset was touched.

## Not run

Because the pinned repository was unavailable, the following phases did not
start:

- Harbor/TerminalBench metadata inventory;
- witness/reference contract audit;
- SkyRL adapter compatibility inspection;
- 12-task DEV freeze;
- environment build/start or verifier execution;
- target-model reward, training, critic, teacher, or blind evaluation.

The TermiGen source is therefore not classified as runtime-incompatible or
contract-invalid. Its status is strictly an access blocker.

## Next recommendation

Restore project-owned access to the exact GitHub commit, or provide a verified
immutable archive of that same commit under `/mnt/data/ywj/`. Then repeat the
source staging gate before designing an adapter or a new Formal-v2.1
preregistration. Do not fall back to floating `main`, Hugging Face, or another
source, and do not begin training from this partial checkout.

## Safety and non-actions

- HF was not retried.
- No target-model reward rollout or optimizer update occurred.
- No confirmatory task identity was selected.
- No prior scientific file was deleted or modified.
- No large repository payload or archive was committed to GitHub.
