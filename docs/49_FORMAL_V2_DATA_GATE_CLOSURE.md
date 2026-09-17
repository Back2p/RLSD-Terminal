# Formal v2 Data-Gate Closure

Status: `CLOSED_DATA_GATE_FAILED`

Formal v2 is closed as a data-gate failure. This append-only closure preserves
the preregistered scientific question and records that no outcome-producing
run was authorized.

## Evidence chain

- Parent protocol: `docs/46_FORMAL_V2_PREREGISTRATION.md`
- Materialization amendment: `docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md`
- Corrected verifier lifecycle: `docs/48_FORMAL_V2_VERIFIER_GATE_CORRECTION.md`
- Pinned Endless commit: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- Pinned dataset revision declared by protocol: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Materialized candidate pool: `36` candidates, reused without regeneration
- Corrected verifier-valid count: `0/36`
- Required gate: at least `14` verifier-valid tasks before blind reservation

The corrected lifecycle was: pristine initial-state check, pristine unsolved
final-verifier check, frozen official reference replay, and solved final-verifier
check. The generated candidates did not contain an executable official witness;
the four pristine-final passes were therefore treated as leakage/already-solved,
and reference-stage candidates without a frozen executable witness were not
counted as valid.

## Scientific non-actions

- Target-model reward screening: `0`
- Optimizer updates: `0`
- Blind primary identities frozen: `0/12`
- Blind alternates frozen: `0/2`
- Blind evaluation trajectories: `0`
- Teacher, critic, and guideline execution: `0`
- Candidate regeneration or adaptive second extension: `NO`
- Formal-v1, Task14, Task15, and Task16 assets: unchanged

This closure is not a result about Hindsight or Hierarchical performance. It is
only a conclusion that the Formal-v2 task source did not satisfy the frozen
structural data contract. Any continuation must use a separate append-only
source-recovery decision and must not reuse the failed 36-candidate pool as a
fresh confirmatory pool.
