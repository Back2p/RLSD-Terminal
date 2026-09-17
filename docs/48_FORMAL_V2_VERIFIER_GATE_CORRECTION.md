# Formal v2 Verifier Gate Correction

Status: `BLOCKED_BY_TRUE_DATA_GATE`

This is an append-only correction to the verifier-integrity operationalization
in the blocked materialization attempt. It reuses the same 36 candidates and
does not rewrite `docs/47_FORMAL_V2_MATERIALIZATION_AMENDMENT.md`.

## Identity and safety checks

- Origin/main after synchronization: `2b3176390df32c3cf430210dbb3239e9690e8a38`
- Frozen preregistration: `9be792471075425e4ca64618e8b661465c08754b`
- Prior blocked materialization: `e7d34a10b315aca651da9850dc4ed49efd7f92d7`
- Frozen candidate count reused: `36/36`
- Candidate identity/definition drift: `NONE`
- Candidate-definition manifest SHA256: `2a41bb133d0551581f246248b2f45b4e8ccec47c6a0ae6d8a9f613ca4488c505`
- No candidate was regenerated, replaced, or content-repaired.

## Corrected lifecycle

Each of the 26 already-built SIFs was tested in fresh read-only Apptainer
processes using the frozen initial and final verifier files:

1. pristine initial-state check;
2. pristine unsolved final-state check;
3. frozen reference-solution lookup/execution;
4. solved final-state check.

The candidate bundles contain only an empty `solutions/summary.json` and no
executable frozen reference solution. No reference solution was invented or
edited. Therefore candidates reaching the reference stage are explicitly
classified `REFERENCE_EXECUTION_INVALID`.

The corrected evidence is
`docs/evidence/formal_v2/formal_v2_structural_verifier_results_v2.json` with
SHA256 `2784f934cf8ea24bcc32d3f8a9f791672f82d44a61bcdb782c66805f4d162319`.

## Corrected counts

| Classification | Count |
|---|---:|
| `VERIFIER_VALID` | 0 |
| `INITIAL_STATE_INVALID` | 17 |
| `TASK_SPECIFIC_RUNTIME_INCOMPATIBILITY` | 7 |
| `CANDIDATE_DEFINITION_INVALID` | 2 |
| `UNRESOLVED_EXTERNAL_DEPENDENCY` | 1 |
| `FINAL_VERIFIER_LEAKAGE_OR_ALREADY_SOLVED` | 4 |
| `REFERENCE_EXECUTION_INVALID` | 5 |

The four candidates that passed final checks on pristine state are not
grandfathered; they are classified as leakage/already-solved. The five
reference-stage candidates are not counted as valid because the frozen bundle
has no executable official reference artifact.

## Stop condition

The corrected preregistered gate requires at least 14 `VERIFIER_VALID`
candidates. The result is `0/36`, so this continuation stops as
`BLOCKED_BY_TRUE_DATA_GATE`.

No blind identities were frozen. No model reward rollout, training-candidate
qualification, teacher/critic execution, optimizer update, or evaluation was
started. The previous one-off Ubuntu probe remains only an engineering log and
was not used as a per-task repair path.

## Non-actions and server state

- Model reward rollouts before blind freeze: `0`
- Blind primary frozen: `0/12`
- Blind alternates frozen: `0/2`
- Optimizer updates: `0`
- Blind evaluation trajectories: `0`
- Files deleted: `NONE`
- Other-user processes/files and system configuration: untouched
- Last observed free space: `539033092096` bytes
- GPU memory: `0 MiB` on all eight GPUs at completion

Any future continuation requires an explicit append-only decision about the
missing frozen reference artifacts; it must not generate a second adaptive
candidate pool or use this blocked attempt as an outcome-producing result.
