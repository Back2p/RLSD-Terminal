# Formal v2.1 Train-Pool Difficulty Diagnosis

## Scope

This is a post-hoc diagnosis of the completed, frozen 48-task × 8-rollout
screen. It does not reinterpret the v2.1 protocol, change its threshold, or
authorize new model calls. The source ledger is immutable and has SHA256
`234d77b90af395b107f8c7feca061b25f88774df3be5708e8883c8af1c2ac4fb`.

## Observed difficulty distribution

| Successes per task | Number of tasks |
|---:|---:|
| 0/8 | 45 |
| 1/8 | 2 |
| 2/8 | 0 |
| 3/8 | 1 |
| 4/8 | 0 |
| 5/8 | 0 |
| 6/8 | 0 |
| 7/8 | 0 |
| 8/8 | 0 |

The three tasks with any success were:

- `distributed_lock_redlock_medium`: 3/8;
- `ios_jailbreak_tweak_development_hard`: 1/8;
- `opengl_multisampled_texture_sampling_hard`: 1/8.

The aggregate rate was 5/384 = **1.3021%**. A Wilson 95% interval is
approximately **[0.557%, 3.011%]**. Only one task satisfied the preregistered
2–6/8 qualifier rule, while six were required.

## Trajectory-level observations

- All 384 rollouts contained at least one invalid parser/action turn.
- There were 1,207 invalid-action turns out of 1,527 recorded turns (79.04%).
- There were 319 command turns.
- There were 8 command-timeout events, all in
  `sqlmap_injection_exploit_hard`; this is 8/384 rollouts (2.08%) and cannot
  explain the global floor-heavy distribution by itself.
- 299 rollouts emitted an explicit `done` action according to the recorded
  terminal metadata.
- 375 rollouts used four recorded turns and 9 used three.
- 77 rollouts are consistent with four-turn terminal exhaustion: four turns,
  terminal verifier on the last recorded turn, and no explicit done. This is
  an inference from existing metadata, not a newly observed field.
- 8 rollouts required length finalization after a nonterminal last environment
  turn. The existing `termination_reason=length` field does not distinguish
  input-cap overflow from response-length overflow, so those subcauses are
  not claimed separately.
- 371 terminal verifier rows had reward 0; excluding the eight timeout
  rollouts leaves 363. Under a strict clean-completion definition requiring
  no invalid action and no timeout, there are zero rows, because every
  rollout had an invalid action.

The command return codes were: 0 (165), 1 (82), 2 (26), 7 (2), 100 (1),
123 (1), 124 (8), 127 (32), 128 (1), and 254 (1). Public metadata exposed
only one source family (`environments_harbor`) and task-id suffixes of 26
`medium` and 22 `hard`; no finer runtime-family label was present in the
frozen artifacts.

## Interpretation

The strongest evidence points to an action-format/parser or scaffold
mismatch: every rollout experienced at least one invalid action, and nearly
four-fifths of recorded turns were invalid. The four-turn boundary is a
secondary limitation, but it is not cleanly separable from the length-cap
behavior in the existing ledger. The timeout problem is genuine but localized
to one task and cannot explain the 45/48 all-zero task distribution.

Verifier harshness and semantic near-misses cannot be identified without
looking inside hidden verifier/test content, which this diagnosis does not do.
Accordingly, this evidence supports a **train-pool/scaffold feasibility
failure**, not an algorithm failure.

## Exploratory sanity calculation

Treating the observed task mix (45 tasks at 0/8, two at 1/8, one at 3/8) as a
stationary empirical mixture, the estimated chance that a new 8-rollout task
would qualify is about 2.889%. Under an exploratory independent 48-task
binomial approximation, the chance of at least six qualifiers is about 0.252%.
This is only a diagnostic sanity check; it is not a test and does not modify
the closed v2.1 result.

## Boundary

Formal v2.1 remains `BLOCKED_TRAIN_POOL`. No training task set was selected;
no guideline, critic, teacher, optimizer, or blind evaluation was started.
