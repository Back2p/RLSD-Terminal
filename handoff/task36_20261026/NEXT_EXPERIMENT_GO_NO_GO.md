# Task36 — Next experiment decision

## Decision

`GO_FOR_NEW_MATCHED_A_C_PILOT` — **as a research design recommendation only**. Task36 did not authorize or start GPU training or evaluation. A separate execution authorization is required.

`NO_GO_FOR_A3_ONLY_VS_OLD_STEP3` — the old v12 R0 startup bytes are unproven, so a new GRPO run cannot be causally paired with the historical Step3 checkpoint.

## One recommended experiment

Run a new, matched two-arm pilot:

- **A:** ordinary GRPO.
- **C:** Hindsight Turn Credit + RLSD Token Reweighting.
- **Common initialization:** the preserved R0 snapshot, tree SHA `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`. Label it `Task117 M2_POSTHOC_CANDIDATE`; do not call it proven standard SFT.
- **Common training:** Task86 TRAIN10, seed17, the same first three frozen update groups, 3 optimizer updates, 16 online rollouts/update (48 per arm), identical Student generation, action-mask, loss, optimizer, environment and verifier settings. Initialize A and C independently from the same read-only R0; do not train A→C or reuse C3 trajectories.
- **Only method difference:** A uses episode GRPO advantage on Action tokens; C adds the already implemented Hindsight turn allocation and RLSD token weighting. This comparison estimates the combined Hindsight+RLSD package, not either component separately.
- **Evaluation:** freeze both resulting checkpoints and all configs before any evaluation call; use the 16-task Phase-A primary cohort with 4 fixed slots/task (64 paired slots/model), identical seeds/decoding/runtime/Verifier. Report success counts, paired gains/losses, parser/length/runtime failures, and per-task outcomes. Treat tasks—not the 64 slots—as the independent clusters when reporting uncertainty.
- **Pool label:** `PROSPECTIVE_OUTCOME_HELDOUT_NOT_STRICTLY_IDENTITY_BLIND`. Do not tune prompts, budgets, or checkpoints on these task contents. If a strict blind benchmark is required for an external claim, obtain a new evaluator-custodied pool instead.

This is a one-seed, three-update pilot, useful to decide whether the combined method merits a second seed or a Hindsight-only ablation. It is not sufficient by itself for a broad generalization claim. Do not add the 96 training-screen candidates to evaluation; they overlap Task86 TRAIN10 and DEV40.

## Interpretation guardrails

- Do not compare a fresh A arm to old Step3 as if initialization were matched.
- Do not use historical DEV40 `28/40` or expanded-SFT `28/40` as a causal baseline; their exact identity relation to this R0 is unproven, and DEV40 is already repeatedly observed.
- A positive A-vs-C difference would support the combined package under this pilot protocol; it would not identify Hindsight versus RLSD contributions. A later B arm (Hindsight only) is justified only after this comparison.
- Track reward-group variance and zero-advantage updates. Hindsight/RLSD cannot manufacture outcome-GRPO signal when all group advantages are zero.
