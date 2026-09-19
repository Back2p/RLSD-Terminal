# Formal v2.1 Qwen Training Screen — Closed

## Final status

`BLOCKED_TRAIN_POOL`

Formal v2.1 is scientifically closed at the preregistered training-pool gate.
It must not enter guideline generation, teacher/critic inference, optimizer
training, or blind evaluation.

## Frozen screening result

- Candidate tasks screened: **48/48**.
- Valid trajectories: **384/384** (8 per candidate).
- Aggregate rewards: **5 successes / 379 failures**.
- Aggregate rollout success rate: **1.3021%**.
- Qualifier rule: **2–6 successes out of 8**.
- Qualifiers found: **1**.
- Qualifiers required: **6**.

The only qualifier was screen rank 46, ordered index 59,
`distributed_lock_redlock_medium`, with 3/8 successes. No six-task formal
training set was selected or created.

The immutable ledger is stored at
`docs/evidence/formal_v21/formal_v21_qwen_screening_rollouts.jsonl` and has
SHA256
`234d77b90af395b107f8c7feca061b25f88774df3be5708e8883c8af1c2ac4fb`.
The compact gate record is
`docs/evidence/formal_v21/formal_v21_train_pool_gate.json`.

## Integrity and recovery

The ledger contains exactly ranks 1–48 × slots 1–8, with no duplicate or
missing key; the effective seed formula is verified and all rewards are
binary. Rank30/slot1 is the single approved same-slot/same-seed infrastructure
replay with frozen seed 274. No extra ninth rollout or reward-conditioned
resampling occurred.

The timeout recovery was engineering-only: task-declared timeouts were used,
the pre-step journal was added, and the 232 completed pre-recovery rows were
not rewritten. See the timeout recovery evidence alongside this report.

## Scientific boundary

The following all remain zero:

- optimizer updates;
- critic calls;
- teacher calls;
- privileged guidelines generated or used;
- blind primary or alternate rollouts;
- formal evaluation trajectories.

This result is a train-pool feasibility/data-gate failure for the fixed
Qwen3-8B + TermiGen + 4-turn scaffold. It does **not** establish failure of
RLSD, Hindsight credit, or Hierarchical credit, because none was trained or
evaluated in this confirmatory phase.

## Next protocol boundary

The next document is a new Formal v2.2 calibration proposal. It is not an
amendment to v2.1 and cannot be executed without separate Supervisor review.
