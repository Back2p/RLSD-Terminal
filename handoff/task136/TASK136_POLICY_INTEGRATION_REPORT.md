# Task136 Policy Integration Report

## Scope

Task136 integrates the accepted `TASK135_INDEX135_SEMANTIC_POLICY_V1` for the frozen index135 PRIMARY candidate, `task_000000_77c55706`, into the Task134-derived four-phase runner. Task132, Task133, Task134, and Task135 evidence is treated as immutable input. No frozen Verifier, Reference script, model, GPU, or formal Claim is exercised by the local test run.

## Integration contract

- The runner revalidates Task135 policy and evidence and compares the copied policy, evidence, and semantics source byte-for-byte against the accepted Task135 commit.
- The generated Task136 config binds task/source, five Verifier cases, five initial-state cases, three Reference-created files, the conditional output-directory state, process-state case, source hashes, runtime path bindings, image identity, and container identity.
- The pytest plugin records the actual call-phase outcome, canonical testcase identity, exception type, and traceback frame metadata in an fsynced JSONL file. It does not alter pytest outcomes.
- The host classifier independently checks the frozen Verifier SHA, testcase inventory, JUnit/XML counts, console summary, return code, call report, failure type, exact source frame, AST assertion hash, and the path accessed on that same assertion line.
- Pristine accepts only the expected source-bound failure set for the observed directory branch. Unexpected exception types, missing outputs in the wrong location, an unapproved assertion line, or any fixture/import/collection error is `INVALID` and writes no reward.
- Reference is positive only when every frozen test passes, all structured evidence agrees, and return code is zero.
- The container-reported `/tests/test_final_state.py` frame path is kept separate from the host-mounted file used for SHA/AST validation. This prevents host/container path differences from invalidating correct evidence or being mistaken for source identity.
- Summary validation binds the formal result to index135 PRIMARY, full source/runtime/Claim identities, four distinct container names, all four phase snapshots, Pristine/Reference rewards, and Reset equality.

## Engineering checks in this checkout

Local Python 3.14.6 `unittest` run: 31/31 Task136 tests passed. `compileall` passed. The local run covers policy-aware classification, both permitted directory states, path/source/line/exception mismatch rejection, result-count consistency, four-phase state-machine behavior, and summary identity. It does not satisfy the fixed-server or real-Docker gates.

Fixed-server Python 3.12.14 regression, real Docker assembly probe, and Docker synthetic four-phase E2E are `NOT_RUN` at this code-freeze point. They must be executed against the exact committed code and matching runtime/config/image identities before any formal Claim.

## Formal execution boundary

No Task136 Claim or `RUN_STARTED` has been created. The frozen index135 Verifier and Reference have not been executed. If the fixed-server or Docker engineering gate fails, stop before Claim creation. A successful engineering gate permits only the single separately authorized formal qualification attempt.
