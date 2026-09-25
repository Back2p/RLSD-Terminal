# Monday N=36 Pilot — Method Gate Blocker

- Observed at: `2026-09-25T19:44:51Z`
- Status: `MONDAY_PILOT_METHOD_GATE_BLOCKED`
- Pilot label remains: `PRELIMINARY SINGLE-SEED DEADLINE PILOT`
- Batch-3: deferred; blind evaluation and Terminal-Bench: not run.

## Frozen inputs already verified

- Batch-2 seal and N=36/DEV split preflight are committed and reverse-fetched
  from GitHub in commit `2d323553bff7465a2d616aefafd48d63a3c3886e`.
- Train manifest file SHA256:
  `74a5f54d9bf1057e05ae67ded3be9cfcfc0edd2a24084f516b772f75a590d822`.
- DEV4/DEV6 split file SHA256:
  `519cd8958601fe093db5f4abc7296d9beeac559a13f0a46d7167d0b7e96e82f1`.
- Train pool: 36/36 source trees, metadata, SIF identities, and Qwen3-8B
  model files passed the model-free remote asset preflight.
- DEV10: 10/10 source trees and SIF identities passed. The frozen rule selected
  DEV4 `task_000000_015c9641`, `task_000000_0228cd64`,
  `task_000000_02943f57`, `task_000000_0319faa5`; the remaining six are in the
  committed DEV split manifest.
- Train/DEV/blind overlap: zero.

## Hard blocker

Protocol 123 requires the PURE_RLSD and HINDSIGHT_RLSD teacher to score the
exact sampled student response token IDs under privileged solution guidance.
The verified legacy `formal_oracle_guidelines.jsonl` has six rows, SHA256
`4c9cf7be3074f2c016891b61429f59a81c8f3a736e25151e29b8b23c47758985`; none
matches the frozen N=36 train tasks or the selected DEV4 tasks. Coverage is
therefore train `0/36` and DEV4 `0/4`. All current train and DEV4 source trees
contain `solution/solve.sh`, but no policy mapping that reference solution to a
teacher-only natural-language guideline was frozen in Protocol 123 or 133.

Creating ad hoc guidelines, reusing unrelated task guidelines, or silently
choosing a new solution-to-guideline conversion would change the teacher
context and therefore the method signal. The executor did not make that
scientific choice.

The active SkyRL checkout is pinned at
`fc591709e31e215c0147db748cb03208bb1c9e8b`; a read-only source scan found zero
`terminal_rlsd` / RLSD-advantage / hierarchical-credit hooks in the active
`skyrl_train` package. The project patch and pure-Python credit primitives
exist in the repository, but no active pilot adapter has yet passed the
required one-update mechanism gate.

## Counters and host state at the gate

- target model calls: `0`
- target-model reward rollouts: `0`
- optimizer updates: `0`
- Hindsight critic calls: `0`
- teacher forwards: `0`
- DEV/formal/blind evaluation trajectories: `0`
- Pilot runner / vLLM / training process: none observed.
- `/mnt/data` available: `1,498,110,935,040` bytes, above the `1.1 TB` guard.
- Eight GPUs reported 0 MiB allocated; unrelated AgentWorld process was left
  untouched.

## Required decision to resume

Before any optimizer update, freeze and hash a teacher-guideline manifest for
all 36 train tasks and the four DEV4 method-gate tasks, including each
guideline's source/derivation provenance and an explicit statement that it is
teacher-only and absent from the student prompt. Alternatively, the protocol
owner may provide an already frozen compatible manifest. Then implement the
SkyRL adapter and require all four method-specific one-update diagnostics to
pass. Do not start the seed17 pilot until that gate is sealed PASS.

This report records a blocked gate only; it does not change the frozen method
specification or authorize a guideline-generation policy.
