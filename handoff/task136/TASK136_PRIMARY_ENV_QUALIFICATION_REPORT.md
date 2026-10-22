# Task136 Primary Environment Qualification Report

## Frozen target

- Task: `task_000000_77c55706` (Task122 index 135; preassigned role PRIMARY)
- Source-tree SHA256: `4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a`
- Accepted semantic policy: Task135 commit `7aafad4af395b6fb7c95d270f6509b43b2ce876e`
- Docker: a new Task136-owned image must be built from the frozen Ubuntu 22.04 recipe; it is not represented as a byte-identical historical SIF.

## Current status at executable-code freeze

| Gate or phase | Status |
|---|---|
| Task135 policy integration and local Task136 tests | PASS locally (31/31; Python 3.14.6) |
| Fixed-server Python 3.12.14 regressions | NOT_RUN |
| Task136-owned image build | NOT_RUN |
| Real Docker read-only assembly probe | NOT_RUN |
| Same-commit Docker synthetic four-phase E2E | NOT_RUN |
| Formal Claim / RUN_STARTED | NOT_CREATED |
| Pristine / Reference / Reset | NOT_RUN |

This is an engineering checkpoint, not an environment qualification result. The formal Claim may be created only if the server regressions, image/resource gate, actual assembly probe, and same-commit Docker synthetic E2E all pass. A formal failure consumes the one-shot authorization and must not be retried.

## Required formal acceptance

Pristine must pass all five initial-state tests and produce a complete, source-bound `VALID_NEGATIVE` reward 0 for the exact policy branch. Reference must start from a fresh matching initial snapshot, execute the frozen script once, and pass all five frozen Verifier cases for reward 1. Two additional fresh Reset containers must match the Pristine normalized snapshot. The final summary must be independently read back and validate all four phase identities and event-chain evidence.

No model, GPU, SFT, GRPO, RLSD, or model-capability evaluation is in scope. Even if qualified, index135 is not a strict researcher-blind task because it received source-level semantic analysis and environment qualification work.
