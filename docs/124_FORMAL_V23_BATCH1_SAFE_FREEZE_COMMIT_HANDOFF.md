# Formal v2.3 — Safe Batch-1 Pre-Qwen Freeze Commit Handoff

Date: 2026-09-24

## 0. Scope

This is an execution-safety amendment only.

It does NOT change any scientific setting, task identity, family label, seed,
runtime, reward, difficulty band, qualification disposition, or screening
budget.

Current authoritative scientific state:

- Batch-1 qualification complete;
- 32 RUNTIME_QUALIFIED tasks;
- ordered_index 264 and 272 excluded by failed reference positive control;
- Batch-1 H8 screening = 0 / 256;
- Batch-1 target-model calls = 0;
- optimizer/critic/teacher/evaluation = 0;
- free space ~1.507 TB.

The only immediate blocker is committing the already-produced pre-Qwen freeze
artifacts to GitHub main safely.

---

## 1. Dirty/stale checkout is not an execution surface

A local RLSD-Terminal checkout has been observed to be:

- behind current origin/main by approximately 42 commits;
- containing untracked files.

Do NOT:

- pull/merge/rebase in that dirty checkout;
- delete or clean its untracked files;
- commit from it;
- use it as the source of truth for CURRENT_TASK;
- overwrite any local user work.

Leave that checkout untouched.

---

## 2. Required clean execution surface

Create a fresh isolated worktree or fresh temporary clone rooted at the latest
`origin/main`.

Before copying any Batch-1 evidence:

1. fetch origin;
2. resolve exact latest `origin/main` SHA;
3. verify that SHA contains:
   - Protocol 122;
   - Protocol 123;
   - current CURRENT_TASK;
4. create the clean worktree/clone from that exact SHA;
5. verify clean status;
6. record the base SHA in the Batch-1 seal report.

No scientific artifact may be generated from an older checkout.

---

## 3. Copy only already-produced server evidence

Copy only the completed Batch-1 pre-Qwen freeze artifacts from the approved
server output root.

Do not regenerate qualification outcomes merely because the Git worktree is
fresh.

Required copied artifacts include the completed:

- qualification manifest;
- family/type manifest;
- source-resolution manifest;
- screening execution manifest;
- qualification attempts ledger;
- build ledger;
- exclusion/disposition ledger;
- staging/source/SIF integrity evidence;
- state/pre-Qwen summary;
- implementation/runtime/relay/base-SIF identity evidence.

Copy must preserve bytes exactly.

For each copied file record:

- source server path;
- destination repo path;
- byte count;
- SHA256 before copy;
- SHA256 after copy;
- equality PASS.

If any copied evidence differs:

`BATCH1_FREEZE_COPY_INTEGRITY_BLOCKED`

STOP.

---

## 4. Required semantic verification before commit

From the copied artifacts independently verify:

- 32 selected RUNTIME_QUALIFIED tasks;
- deterministic ascending qualification order;
- exclusions exactly include ordered indices 264 and 272;
- those exclusions each have one qualification attempt and no retry;
- all 34 encountered candidates have BUILD_PASS;
- global screening ranks exactly 97..128;
- 256 rollout keys;
- seeds exactly 70768..71023;
- unchanged frozen family classifier identity;
- source/task-tree/metadata/SIF identities PASS;
- no Batch-0 overlap;
- no blind-primary/alternate overlap;
- Batch-1 target-model calls = 0;
- Batch-1 canonical outcomes = 0;
- optimizer/critic/teacher/evaluation = 0.

Cumulative Formal-v2.3 counters remain:

- canonical outcomes = 768;
- target-model attempts = 769;
- infrastructure failures/retries = 1/1.

If any semantic check fails:

`BATCH1_PRE_QWEN_FREEZE_SEMANTIC_BLOCKED`

STOP.

---

## 5. Commit and push

Commit only:

- Batch-1 pre-Qwen freeze evidence/manifests/ledgers;
- a compact Batch-1 pre-Qwen freeze result report;
- no unrelated local files.

Push to GitHub main.

After push, fetch the committed files back from GitHub and verify:

- content hashes equal the server-sealed hashes;
- selected task/rank/seed identities still match;
- GitHub main commit is descendant of the Protocol-123 commit.

Only after GitHub-side verification record:

`BATCH1_PRE_QWEN_FREEZE_COMMITTED_AND_VERIFIED`

---

## 6. Old Apptainer starter

The unconfirmed old Apptainer starter remains read-only unless a conflict is
proven.

Before Qwen screening inspect:

- owner;
- start time;
- full command line;
- cwd;
- parent tree;
- open files;
- current Apptainer instance association;
- GPU/resource use;
- references to Batch-1 paths.

If non-conflicting:

`NONBLOCKING_UNCONFIRMED_LEGACY_PROCESS_LEFT_UNTOUCHED`

Proceed.

If it demonstrably holds current Batch-1 resources or conflicts with Qwen
screening:

`BATCH1_PROCESS_CONFLICT_BLOCKED`

STOP.

Do not kill by PID alone.

---

## 7. Screening authorization after verified push

Only after Section 5 PASS:

run Batch-1 H8 screening exactly as Protocol 122/123:

- global ranks 97..128;
- 32 tasks;
- 8 rollouts/task;
- 256 canonical outcomes if complete;
- seeds 70768..71023;
- exact Qwen3-8B/H8/runtime08/vLLM-0.9.2 contract;
- no task/seed replacement;
- no valid-outcome resampling.

Then continue the already-authorized end-to-end chain.

