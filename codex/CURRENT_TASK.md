# CURRENT TASK — Unblock Teacher Guidelines, Implement Adapter, Run Method Gate

> Monday pilot protocol:
> `docs/133_MONDAY_DEADLINE_N36_PILOT_PROTOCOL.md`
>
> Teacher-guideline policy:
> `docs/134_FROZEN_TEACHER_GUIDELINE_DERIVATION_POLICY.md`
>
> Teacher-guideline policy commit:
> `66ac5151ebbc183f0b085c394eee4a146410f169`

## Current state

The N=36 train manifest and DEV4/DEV6 split are already frozen and
reverse-verified.

Current hard blocker was the missing teacher-only guideline derivation policy.

That policy is now resolved prospectively before any model/teacher/optimizer
call.

Use each frozen task's exact, model-free-validated:

`solution/solve.sh`

as the sole teacher-only privileged guideline source under Protocol 134.

Do not human-rewrite or LLM-summarize solutions.

## Execute now

### A. Freeze teacher guideline manifest

1. Fetch latest main.
2. For exactly:
   - 36 frozen TRAIN36 tasks;
   - 4 frozen DEV4 method-gate tasks;
   derive the guideline mechanically under Protocol 134.
3. Require exact `solution/solve.sh` source identity and bind each record to
   existing model-free positive-control/reference-solution validation evidence.
4. If an exact validation link is missing, rerun only the model-free reference
   solution + verifier positive control for that task. No Qwen/teacher/optimizer.
5. Produce exactly 40 unique guideline records with:
   - raw solution SHA256;
   - effective guideline SHA256;
   - teacher-message SHA256;
   - frozen source-tree identity;
   - teacher_only=true;
   - student_prompt_inclusion=false;
   - provenance.
6. Record and hash:
   - `src/terminal_rlsd/alignment.py`;
   - literal `ORACLE_GUIDELINE_PREFIX`;
   - derivation-policy identity.
7. Run strict leakage preflight:
   student serialized prompt/token IDs must be identical with teacher sidecar
   attached vs absent.
8. Commit/push the 40/40 manifest and report.
9. Reverse-fetch from GitHub main and verify all raw/canonical hashes.
10. Record:
    `MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL`.

### B. Implement/apply active SkyRL adapter

11. Active checkout remains pinned at:
    `fc591709e31e215c0147db748cb03208bb1c9e8b`.
12. Use the project-owned credit primitives in `src/terminal_rlsd/`.
13. Reuse/audit the existing project patch:
    `patches/skyrl_fc591709_terminal_rlsd.patch`.
14. Extend the active adapter only as required to expose all four trainable
    methods:
    - GRPO
    - PURE_RLSD
    - HINDSIGHT
    - HINDSIGHT_RLSD
15. Do not change method coefficients from Protocol 123/133.
16. Preserve exact sampled response token IDs as RLSD teacher targets.
17. Preserve observation/non-action zero-credit masking.

### C. Run the mandatory DEV4 one-update method gate

18. BASE: inference timing only.
19. For each trainable method:
    - exact Qwen3-8B initialization;
    - frozen DEV4;
    - H8;
    - 4 rollouts/task;
    - exactly one optimizer update;
    - discard updated gate weights afterward.
20. Require diagnostics:
    - GRPO: no critic / no teacher transform;
    - PURE_RLSD: no Hindsight + nontrivial token reweighting;
    - HINDSIGHT: turn variation + no RLSD teacher transform;
    - HINDSIGHT_RLSD: turn variation + token variation, sign source A_turn;
    - no oracle text in student prompt;
    - teacher targets == exact sampled student response token IDs.
21. If any arm is invalid/aliased:
    STOP `MONDAY_PILOT_METHOD_GATE_BLOCKED`.
22. If all pass, commit/push method-gate evidence and record:
    `MONDAY_PILOT_METHOD_GATE_PASS`.

### D. Immediately continue Monday N=36 pilot

23. Do not wait for another Supervisor round-trip after method-gate PASS.
24. Run seed17 quartet exactly per Protocol 133:
    - N=36
    - 9 updates/method
    - 144 trajectories/method
    - order GRPO -> PURE_RLSD -> HINDSIGHT -> HINDSIGHT_RLSD
25. Validate final exports.
26. Run frozen DEV6 pilot evaluation on BASE + four final checkpoints.
27. Generate Monday result pack.

## Hard rules

- No Batch-3 before seed17 Monday result pack.
- No blind.
- No Terminal-Bench.
- No ad hoc guideline summarization.
- No fallback to unrelated legacy guidelines.
- No coefficient tuning.
- No student prompt leakage.
- No silent context truncation.
- No seed17 training before all four method-gate arms PASS.

Storage guard remains 1.1 TB.
