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

## Corrected canonical action taxonomy

Every recorded `generated_action` was reparsed with the canonical
`extract_terminal_action` implementation. The 1,527 turns are:

| Canonical class | Count | Fraction |
|---|---:|---:|
| valid command | 319 | 20.89% |
| valid done | 1 | 0.07% |
| parser-invalid | 1,207 | 79.04% |

The counts sum exactly to 1,527. All 384 rollouts contain at least one
parser-invalid turn; one rollout ends with a canonical valid done action and
383 do not. Stored parser metadata agrees with the canonical reparse: there
are no command, done, or invalid-action mismatches.

### Metric correction

The previous diagnosis described 299 rows with
`terminal_verifier=true` and `environment_action=null` as explicit done
rollouts. That was not a valid action taxonomy. Their raw assistant outputs
are parser-invalid; the metadata records verifier/finalization state, not
that the model emitted `<action>done</action>`. The corrected explicit done
count is therefore **1**, not 299.

The invalid-turn count happens to remain 1,207 after canonical reparsing,
but its meaning is now precise: it is parser-invalid raw output, not a count
formed by treating every null environment action as invalid and then
subtracting an inferred done population. This correction does not change the
closed v2.1 outcome.

## Generation-format evidence

The existing raw outputs were tokenized offline with the frozen Qwen3-8B
tokenizer, `add_special_tokens=False`, without chat-template reconstruction
and without generation. These are reconstructed raw-output lengths, not a
claim about vLLM's internal token counter.

| Canonical class | n | median | p90 | p95 | max | ≥250 tokens | ≥256 tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| valid command | 319 | 65 | 217.4 | 242.3 | 256 | 7 | 1 |
| valid done | 1 | 256 | 256 | 256 | 256 | 1 | 1 |
| parser-invalid | 1,207 | 256 | 256 | 256 | 257 | 1,207 | 1,206 |

Across all turns, 1,215/1,527 are at least 250 reconstructed tokens and
1,208/1,527 are at least 256. Among parser-invalid outputs, 1,206/1,207
reach at least 256 tokens. Their observable syntax classes are:

- `unclosed_think`: 1,116;
- `partial_or_unclosed_command`: 88;
- `thought_only_no_action_tag`: 3;
- malformed action tag, plain text without action tag, or other: 0.

This is strong evidence for a generation-format/truncation problem under the
256-token per-turn budget. It does not by itself prove that increasing the
budget will improve task reward; that must be tested only in a future,
DEV-only calibration gate.

## Trajectory and timeout observations

- 375 rollouts have four recorded turns and 9 have three.
- 375 rollouts reach a four-turn boundary without a canonical done action;
  this is a boundary observation, not a claim that the `length` field proves
  max-turn termination.
- There are 8 command-timeout events, all in
  `sqlmap_injection_exploit_hard`; this is 8/384 rollouts (2.08%) and cannot
  explain the global floor-heavy distribution by itself.
- Command return codes were: 0 (165), 1 (82), 2 (26), 7 (2), 100 (1),
  123 (1), 124 (8), 127 (32), 128 (1), and 254 (1).

## Meaning of `termination_reason=length`

The frozen instrumentation initializes `stop_reason` to `stop`, replaces it
with the vLLM `stop_reasons[0]` for each turn, and can then overwrite it with
`length` when the conversation input exceeds `max_input_length` or when the
flattened response exceeds `max_response_tokens`. The runner serializes this
value as `termination_reason`.

Therefore 382/384 rows with `termination_reason=length` is not an
episode-level failure taxonomy. It cannot distinguish per-turn generation
max-token exhaustion, conversation input-cap overflow, max-turn exhaustion,
or environment terminal completion. The one canonical valid-done rollout
also carries `termination_reason=length`, which directly demonstrates that
the field cannot classify explicit done actions. A separate input-cap
finalization count is not recoverable from this field alone.

## Interpretation

The strongest observed signal is a scaffold/action-format failure: every
rollout has an invalid turn, and 1,206 of 1,207 invalid turns are at or above
the reconstructed 256-token cap. The interaction boundary and localized
command timeout are secondary engineering issues. Verifier harshness and
semantic near-misses cannot be identified without hidden verifier/test
inspection, which this diagnosis does not do.

Accordingly, the evidence supports a **train-pool/scaffold feasibility
failure**, not an algorithm failure.

## Exploratory sanity calculation

Treating the observed task mix (45 tasks at 0/8, two at 1/8, one at 3/8) as a
stationary empirical mixture, the estimated chance that a new 8-rollout task
would qualify is about 2.889%. Under an exploratory independent 48-task
binomial approximation, the chance of at least six qualifiers is about
0.252%. This is only a diagnostic sanity check; it is not a test and does
not modify the closed v2.1 result.

## Boundary

Formal v2.1 remains `BLOCKED_TRAIN_POOL`. No training task set was selected;
no guideline, critic, teacher, optimizer, or blind evaluation was started.

The corrected machine-readable action audit is
`docs/evidence/formal_v21/formal_v21_action_taxonomy_audit.json`.
