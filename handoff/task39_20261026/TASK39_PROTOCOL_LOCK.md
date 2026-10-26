# Task39 matched A/C protocol lock

Status: protocol and local execution code prepared; remote materialization and production startup checks pending. No Task39 Claim, Ray session, model load, rollout, GPU training, or held-out task execution has occurred.

## Scientific question

From one byte-identified R0 initialization, under the same Task86 schedule, rebuilt environment, rollout budget, optimizer settings, and evaluation protocol, does C (Hindsight turn-credit plus RLSD action-token weighting) outperform A (ordinary episode-level GRPO)? The primary contrast is paired `success_C/64 - success_A/64`; a single seed is an initial matched experiment, not evidence of variance across seeds.

## Arms and common budget

| Field | A | C |
|---|---|---|
| Run ID | `task39-a-grpo-seed17-three-updates` | `task39-c-hindsight-rlsd-seed17-three-updates` |
| Initialization | Task36 preserved R0 | Same exact Task36 preserved R0 |
| Training rows | Same derived first-three-update Task86 schedule | Same derived first-three-update Task86 schedule |
| Updates / fresh rollouts | 3 / 48 | 3 / 48 |
| Rollouts per update | 16 | 16 |
| Task groups | Same four scheduled task IDs per update | Same four scheduled task IDs per update |
| Episode normalization / loss | GRPO / token-mean | Same GRPO / token-mean |
| Method difference | No Hindsight Critic or RLSD Teacher | Hindsight turn credit + RLSD Teacher weighting, frozen lambda/clip |

The arms run sequentially, A then C. No DEV64 result is inspected until both three-update checkpoints are frozen. Task36 R0 is the M0 + Task115 adapter post-hoc candidate; equivalence to the historical expanded-SFT model remains **UNPROVEN**.

## Initialization identity

- R0 tree SHA256: `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`
- R0 manifest SHA256: `d724c0daa2a843e4a17e5ef3a41c55a04fc218b9448c47e9ab45463522b86ecd`
- Persistent path: `/mnt/data/ywj/task36_r0_preservation_20261026/model`
- 14 files; 16,397,433,728 bytes.
- Historical expanded-SFT identity: `UNPROVEN`.

## Training data and environments

- Source schedule: Task86 seed17 recovery03, source schedule SHA256 `85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`.
- Source Task86 Parquet SHA256: `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`.
- A derived 12-row Parquet contains only the 4 prompts for each of the first 3 frozen update groups; each prompt produces 4 rollouts. The 8 exact Task86 TRAIN SIF byte identities are shared by A and C.
- The old Phase-A SIF byte recovery route is closed. The 16 evaluation SIFs were rebuilt from verified source trees and frozen under manifest SHA256 `aa4f19e4e54cbb8b804c23ddc0144ce564c9282f425859ea6b6705142d5f2e6e` (internal manifest SHA256 `9645504b857aba9cbbd69d8c75063ca35ca3ce684c8a6e2e488f5120fce60465`). They are not represented as byte-identical to the old SIFs.
- Comparison label: `NEW_REBUILT_ENV_OUTCOME_HELDOUT_NOT_STRICT_IDENTITY_BLIND`. Evaluation task IDs were disclosed in an earlier proposal; do not call the set strict identity-blind.
- Before both model checkpoints are frozen, do not open or execute held-out task contents, tests, solutions, or verifier sections. Hashing the frozen SIF files as identity checks is permitted; executing them is not.

## Frozen execution invariants

- Preserve exact sampled prompt/action token identity and the Task162 token-text binding contract.
- A and C may differ only in registered method switches and isolated run identities/paths.
- Zero-variance rewards are recorded as a real zero-signal batch; they do not shorten either arm's fixed three-update schedule or fabricate advantages/credit changes.
- Invalid Critic outputs, fallback, malformed target IDs, or Action-mask ownership failures remain hard failures for C; no threshold relaxation.
- Each arm has a separate non-reusable Claim. No resume/retry of a consumed Claim. A new identity is allowed only within the issue's bounded engineering-failure allowance and never to chase a score.
- GPU training requires a fresh, current resource authorization for the exact eight frozen GPU UUIDs plus successful live exclusivity, memory, and disk gates. Current authorization is not inferred from the historical weekly permit.

## Evaluation and decision metrics

After both models are frozen, evaluate each once on the same 16 rebuilt evaluation SIFs × 4 slots = 64 slots, with the same H8 protocol and 4096-token generation cap. Report per-task success, aggregate success/64, paired discordant outcomes (C-only and A-only successes), and the paired delta. Also report incomplete slots, parser/verifier/environment errors, and the new-environment/non-blind-identity limitations. Historical 70% expanded-SFT and Step3 28/40 are references only, not causal baselines for this R0.

