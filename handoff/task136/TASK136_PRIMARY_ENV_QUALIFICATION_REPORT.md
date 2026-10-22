# Task136 Primary Environment Qualification Report

## Frozen target

- Task: `task_000000_77c55706` (Task122 index 135; preassigned role PRIMARY)
- Source-tree SHA256: `4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a`
- Accepted semantic policy: Task135 commit `7aafad4af395b6fb7c95d270f6509b43b2ce876e`
- Docker: a new Task136-owned image must be built from the frozen Ubuntu 22.04 recipe; it is not represented as a byte-identical historical SIF.

## Final Task136 status

| Gate or phase | Status |
|---|---|
| Task135 policy self-validation and accepted-artifact binding | PASS |
| Task136 source-derived policy binding | BLOCKED: one frozen path digest differs from the source re-audit |
| Task136 local tests | 31/31 PASS (Python 3.14.6; not the fixed-server gate) |
| Fixed-server Python 3.12.14 regressions | NOT_RUN; preflight stopped before this gate |
| Task136-owned image build | NOT_RUN |
| Real Docker read-only assembly probe | NOT_RUN |
| Same-commit Docker synthetic four-phase E2E | NOT_RUN |
| Formal Claim / RUN_STARTED | NOT_CREATED |
| Pristine / Reference / Reset | NOT_RUN |

Final status: `PRECLAIM_BLOCKED`. The exact committed preflight stopped in source-bound policy validation before creating a Claim or performing any Docker build/run action. The frozen Task135 policy/evidence pair is internally valid and byte-bound to its accepted commit, but one path digest in a testcase does not match the digest recomputed from the frozen Verifier source. See `TASK136_PREFLIGHT_BLOCK.json` and the policy integration report. No environment qualification result was obtained.

## Required formal acceptance

Pristine must pass all five initial-state tests and produce a complete, source-bound `VALID_NEGATIVE` reward 0 for the exact policy branch. Reference must start from a fresh matching initial snapshot, execute the frozen script once, and pass all five frozen Verifier cases for reward 1. Two additional fresh Reset containers must match the Pristine normalized snapshot. The final summary must be independently read back and validate all four phase identities and event-chain evidence.

No Task136 Claim was created; Task136 did not consume the formal one-shot. No Docker image was built and no container was started by Task136. No frozen Verifier, Reference, model, GPU, SFT, GRPO, RLSD, or model-capability evaluation was run. Even if qualified later, index135 is not a strict researcher-blind task because it received source-level semantic analysis and environment qualification work.
