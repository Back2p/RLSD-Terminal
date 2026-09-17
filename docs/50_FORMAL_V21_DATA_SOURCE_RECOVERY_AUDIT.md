# Formal v2.1 Data-Source Recovery Audit

Status: `BLOCKED_BY_SOURCE_ACCESS_OR_RUNTIME`

This is a source-recovery audit only. It does not create a new
preregistration, select a blind set, screen a target model, train, evaluate, or
modify the Formal-v2 scientific question.

## Executive result

The currently accessible Endless-like task assets do not provide a fresh pool:

| Gate | Result |
|---|---:|
| Pinned Endless commit | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| Pinned checkout task directories | `0` |
| Historical/project task copies inventoried | `80` records / `63` IDs |
| Records surviving the unified exclusion boundary | `0` |
| Fresh structurally replayable tasks | `0` |
| Capacity for 12 primary + 2 alternate blind tasks | `NO` |
| Target-model reward rollouts | `0` |
| Optimizer updates | `0` |
| Blind evaluation trajectories | `0` |

The first inventory showed 16 apparent survivors from `turn_credit_pilot_v1`.
That was an exclusion-ledger defect, not fresh data: the Task 14 candidate
manifest was not included in the earlier Formal-v2 exclusion boundary. After
adding all 24 Task 14 candidate identities and their recorded artifact hashes,
all 80 inventoried records are excluded. No one of those tasks was replayed or
used for reward screening in this audit.

The pinned repository checkout contains source code but no task directories,
and the declared dataset revision was not materialized in that checkout. A
recursive whole-`YWJ` file search was also stopped by the shared-storage
timeout; it did not modify files or processes. Therefore this audit cannot
claim that the complete upstream dataset is globally exhausted. It can only
claim that no fresh, accessible, witness-backed pool is currently available in
the audited project assets.

## 1. Formal-v2 closure carried forward

The reused 36 generated Formal-v2 candidates remain permanently outside any
fresh pool. The corrected lifecycle produced `0/36` `VERIFIER_VALID` tasks:

| Prior corrected classification | Count |
|---|---:|
| `VERIFIER_VALID` | 0 |
| `INITIAL_STATE_INVALID` | 17 |
| `TASK_SPECIFIC_RUNTIME_INCOMPATIBILITY` | 7 |
| `CANDIDATE_DEFINITION_INVALID` | 2 |
| `UNRESOLVED_EXTERNAL_DEPENDENCY` | 1 |
| `FINAL_VERIFIER_LEAKAGE_OR_ALREADY_SOLVED` | 4 |
| `REFERENCE_EXECUTION_INVALID` | 5 |

The four pristine-final passes are not valid tasks: they are retained as
leakage/already-solved evidence. The five reference-stage records are not valid
because the generated bundle did not contain a frozen executable official
witness. No candidate was repaired, regenerated, or reused.

## 2. Upstream contract audit

The pinned `prepare_endless.py` filters source task directories by
`solutions/o3_summary.json` and `pass_at_k["16"] > 0`, then sorts and shuffles
the eligible names. That is an upstream source-eligibility contract; it does
not itself execute a reference solution. The audited generator bundle writer
creates `task.json`, initial/final verifier files, `container.def`, and
`solutions/summary.json`, but does not write an executable official witness.

Accordingly, a future task is `STRUCTURALLY_REPLAYABLE` only if it additionally
has a frozen, executable or equivalently replayable official witness and passes
the full lifecycle:

```text
build -> pristine initial PASS -> pristine final FAIL
      -> frozen witness replay -> final PASS
```

The exact pinned source code hashes and line references are recorded in
`docs/evidence/formal_v21/endless_source_contract_audit.json`.

## 3. Exclusion and inventory evidence

The unified exclusion manifest combines:

- the archived Formal-v2 historical boundary;
- all 36 failed Formal-v2 candidate identities and artifact hashes;
- all 24 Task 14 candidate identities and recorded container hashes.

It contains `138` excluded task IDs and `915` excluded artifact hashes. The
inventory covers the project-owned roots used by Formal-v1/Task11, Task14, the
runtime smoke copies, and the server-unblock Endless smoke assets. Large
`container.sif` files were recorded by size and mtime in this count-only audit;
they were not reread for a new content hash. No fresh record remained, so no
replay decision was made for a historical or excluded task.

## 4. Strategy comparison

### Strategy A — validated upstream Endless tasks

This is the preferred scientific source if a complete, accessibly staged
upstream task asset is provided. It preserves the original Endless contract,
but it is not executable from the current pinned checkout because the task
payload/witness assets are absent. Do not start Formal-v2.1 training until a
fresh upstream pool is staged, its identities are excluded against the sealed
manifest, and the 12+2 blind reservation is committed before any reward.

### Strategy B — repair the generator

This is the preferred fallback if the upstream task payload cannot be staged.
The generator must first be repaired and tested on an independent development
pool so that every bundle carries a frozen official witness/reference and
supports the full verifier lifecycle. Only then may a new confirmatory pool be
designed with a new append-only protocol amendment. The failed 36 candidates
cannot be repaired in place or reused.

### Strategy C — switch to a new external source

Do not take this route yet. It changes the environment/task-source variable and
would require a separate source contract, exclusion boundary, and protocol
design. It is a later option only if validated Endless assets and a repaired
generator are both unavailable.

## 5. Decision and next allowed action

Current decision: `BLOCKED_BY_SOURCE_ACCESS_OR_RUNTIME`.

This status is deliberately narrower than claiming “the entire Endless source
is insufficient”: the pinned source checkout is missing the task assets needed
to establish that claim. The next safe action is a source-staging/access audit
or a separately authorized generator-development task. No Formal-v2.1
preregistration, blind freeze, target-model screening, training, or evaluation
is authorized by this report.

## Safety and non-actions

- Task16, Formal-v1, Task14, Task15, and fourway assets were not modified.
- No file was deleted.
- The first large-artifact inventory workers were normal-terminated after
  confirming they were this audit's own hash processes; no unrelated process
  was touched.
- No system configuration or other-user asset was touched.
- No model reward, teacher, critic, guideline, optimizer, or blind evaluation
  work was started.
