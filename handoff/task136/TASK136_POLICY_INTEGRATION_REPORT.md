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

The exact committed preflight was run on the fixed server with Python 3.12.14 and returned `PRECLAIM_BLOCKED` before resource checks, image build, or Docker execution. It reported `Task135 source-bound policy validation failed`. A diagnostic call exposed the underlying mismatch:

- Task135 policy self-validation passes, and the policy/evidence/source artifacts match the accepted Task135 commit.
- The frozen Task122 source tree matches its pinned SHA.
- For testcase identity SHA256 `afd35f18ea6927770ab86076208ca48eed144d5ee8c86b08f7a2d615db4a735c`, the policy binds the file access at lines 35 and 146 to path SHA256 `0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb`.
- Independent Task134 and Task136 source re-audits agree that those same accesses resolve to `0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb`.

The difference is in the frozen policy/evidence binding, not between the Task134 and Task136 analyzers. The path itself is omitted here and remains in the controlled source tree. Task136 will not alias the hashes, widen a failure allowance, or rewrite the accepted Task135 policy. A reviewed, source-derived policy correction is required before this task can proceed.

No Task136 Claim, `RUN_STARTED`, task image build, container, frozen Verifier execution, or Reference execution was created. The Task136 formal run root and Claim are absent. The post-check Docker-root free space was 50,948,104,192 bytes; no Task136-owned container was present. The Docker assembly probe and synthetic four-phase E2E therefore remain `NOT_RUN`; formal Pristine/Reference/Reset remain `NOT_RUN`.

The next safe step is for the Supervisor to review a versioned correction to the single source-bound path digest (and its evidence), or to direct a different resolution. Until then the Task136 code remains frozen at `c0bc20320ebfe5576db15b0b7cb33328ccbd801c` and no formal qualification is authorized by this run.
