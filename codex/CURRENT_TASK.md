# CURRENT TASK — Formal v2.3 Forward-Only Phase A Completion

> Supervisor protocol:
> `docs/104_FORMAL_V23_FORWARD_ONLY_PHASE_A.md`
>
> Protocol commit:
> `9015aab78637c7e4a60faf59bd197cd469cfdd7f`
>
> Accepted anomaly result:
> `e834838`

## Supervisor correction

Do NOT perform another full 86-row replay.

Phase A is a task-filtering stage. The objective is to obtain enough clean,
auditable, model-free-qualified tasks, not to repeatedly rescue every candidate.

## Execute

Read and execute exactly:

`docs/104_FORMAL_V23_FORWARD_ONLY_PHASE_A.md`

Required sequence:

1. finish the minimal r2 fully-offline verifier runtime;
2. run the fixed 5-task r2 validation gate;
3. if 5/5 pass:
   - keep the existing 81 qualified candidates;
   - permanently exclude indices 191/206/217;
   - resolve indices 137/151 from the r2 gate;
   - continue forward from ordered_index 219;
4. for new candidates:
   - first-attempt PASS -> accept immediately;
   - deterministic task-specific failure -> exclude immediately;
   - infra/runtime blocker -> at most 2 fresh retries;
   - both retries PASS -> accept with transient-infra provenance;
   - otherwise exclude and move on;
   - integrity/hash mismatch -> STOP;
5. continue deterministically until:
   - 16 blind primary,
   - 8 blind alternate,
   - 96 training-screen candidates
   are filled.

## Important

No more whole-panel replay is required by this task.

Historical qualification runtime provenance must remain visible in the final
manifests. Later formal model experiments will use one separately frozen
runtime contract.

## Still forbidden

- Qwen/model inference;
- H8/H16;
- difficulty screening;
- training/optimizer;
- critic/teacher;
- formal evaluation;
- blind model calls;
- unlimited retries;
- task/verifier semantic modification;
- deletion/cleanup;
- killing unrelated processes.

## Deliverables

Create/commit/push everything required by protocol 104.

Then STOP for Supervisor review.
