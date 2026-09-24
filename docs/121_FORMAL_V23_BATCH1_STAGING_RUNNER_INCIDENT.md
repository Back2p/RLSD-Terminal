# Formal v2.3 Batch-1 qualification — staging runner incident

Date: 2026-09-24  
Status: `INVALIDATED_RUNNER_BUILD_CONTEXT`; no candidate qualification result
was produced.

## Incident scope

The first Batch-1 qualification attempt used this output root:

`/mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924`

The runner copied raw Endless source trees directly into its build-context
directory. Raw sources place `container.def` at
`environment/container.def`; the established SkyRL build context requires the
byte-identical projection at the context root as `container.def`. Consequently,
Apptainer failed before building every image.

## Preserved evidence and disposition

The remote root is preserved in place and must not be resumed or used as a
candidate-exclusion ledger. Its evidence reports:

- 432/432 build attempts: `BUILD_FAILURE_REVIEW`, return code 255;
- 144 distinct candidates, ordered indices 257–400, with three attempts each;
- 144 provisional `EXCLUDED_UNSTABLE_BUILD_AFTER_BOUNDED_ATTEMPTS` rows;
- zero `qualification_attempts.jsonl` rows (the file is absent);
- no successful SIF build and no target-model/Qwen, screening, optimizer,
  critic, teacher, or evaluation work.

All 144 provisional exclusions are invalidated as runner-generated artifacts;
none is a task-specific failure and none may be carried into the corrected
qualification. The original evidence remains immutable. Remote SHA256:

| Artifact | SHA256 |
|---|---|
| `evidence/build_attempts.jsonl` | `3a151334668bd92959cd490a649bb641359ba35f196c8764f6894d8e91aff498` |
| `evidence/candidate_dispositions.jsonl` | `cca1aff218fb6000ac056bbbd4fa25c542d146bd63da017148917faeeee7d4bf` |
| `evidence/events.jsonl` | `b08b63cbff1ab5daf710a9fb3960330ef015113ddb5d390451838ef299e1349b` |

A representative preserved build log ends with:

`FATAL: Unable to build from container.def: unable to open file container.def: open container.def: no such file or directory`

This is a staging-contract implementation failure, not a task result.

At incident review, no Batch-1 runner or Apptainer process was active. The
server had approximately 1.51 TB free. GPUs showed 0 MiB allocated (one device
reported 2% utilization); an unrelated long-lived Seta loopback proxy and an
AgentWorld tmux launcher were left untouched. No Qwen/vLLM Python worker was
present.

## Corrective implementation

The corrected runner now:

1. verifies the canonical source task-tree hash;
2. stages through the existing `scripts/stage_endless_task_pool.py` fixed
   source-to-SkyRL file map;
3. checks every mapped source/staged file SHA, staging provenance, verifier
   byte-preservation assertion, and the frozen base-SIF path/hash;
4. records source-tree and staging-provenance identities for each build;
5. classifies build failures conservatively: clearly external network failures
   get only the frozen bounded retries, recognized malformed definitions are
   candidate-specific, and staging/unknown failures stop for review rather
   than being silently excluded.

Frozen base image identity:

- path: `/mnt/data/ywj/rlsd_terminal_fakeroot_helper_retry/images/ubuntu_22.04.sif`
- SHA256: `05ee501ee7f4e17e3d9403ceb0a5ee48a571fc65a70030317f2d49d828d427b1`

The new qualification run must use a fresh output root:

`/mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2`

Do not delete or mutate the invalidated root.

## Source availability boundary

The deterministic candidate stream reaches ordered index 401 after the first
144 materialized candidates. At the time of this audit,
`task_000000_7d66dd84` at index 401 was not present under the pinned
`incoming`, `staged`, `source_batch_01`, or `source_batch_02` task roots. It was
not reached by the failed runner. If the corrected qualification needs this
candidate, its exact source must first be resolved against the frozen task-tree
hash. Missing source bytes are a source-availability/integrity blocker, never a
task-specific failure and never permission to skip/reorder it.

## Counters and restart gate

The failed attempt made zero model calls. The corrected run may start only
after the code/tests and this incident record are committed to `main`, its
inputs/runtime/base-SIF hashes are rechecked, and the fresh output root is
confirmed empty. The first completed evidence must keep model/Qwen,
optimizer-update, critic, teacher, and formal-evaluation counters at zero.
