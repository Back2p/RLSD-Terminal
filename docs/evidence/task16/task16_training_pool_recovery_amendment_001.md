# Task 16 training-pool recovery amendment 001

Status: `FROZEN_BEFORE_EXTENSION_GENERATION`

This is an append-only pre-training recovery amendment. It does not modify the
Task-15 preregistration, the six reserved blind identities, or any scientific
training/evaluation setting.

## Fixed extension recipe

| Field | Frozen value |
|---|---|
| Extension salt | `task16-training-extension-v1` |
| Extension size | exactly 24 accepted candidate definitions |
| Source project revision | `2fdd3f73665af28df9cef1e18c8b9bbb0e202c9b` |
| Endless source revision | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| Generator model | `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B` |
| Model config SHA256 | `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| Project generator recipe SHA256 | `fe3bfdbb836709a2ad0d49d64c2e0bdb268bf01667d0e26293571fce1846f33b` |
| Prompt/template input hashes | recorded below |
| Safe prompt wrapper | enabled |
| Task-description decoding | temperature `1.0`, max tokens `1536` |
| Initial/final/definition decoding | temperature `0.6`, max tokens `1536` |
| Batch/concurrency | batch `8`, concurrency `4` |
| Fixed retry bound | at most `8` generation attempts |
| Thinking | `enable_thinking=false` |
| Manual supplements | forbidden |

Prompt/template inputs from the pinned Endless revision:

```text
generator/task_template_gen.py      7bc3317c3f39453ac5baca76181c019e49b578b05cfcae968f3df0a90419e84f
generator/initial_state_test_gen.py 4758965f8beb33a0f21b059f12aa95f952eb7b63ec0f821f7310eedffcae0158
generator/completion_test_gen.py    36dba4c980ab06a81a17afd1d5503a2f825fd9114e81f59c51f4ecc52c6cabb3
generator/apptainer_def_gen.py      8d4348e68cd442d401e2fcbf6ad2dfc31df2a40b847c5dc0700b58fcb771ab25
generate_tasks.py                   335d065f5b5af9f6859f5178edc40b2f0822a7b0cb4955ed3eaa796e13e52b3c
```

The wrapper's bounded retries are generation-validity retries only. The loop
does not inspect verifier results or model rewards and must produce exactly 24
definitions or terminate the extension as failed.

## Candidate order and screening freeze

After the fixed extension is completely generated, candidates are ordered by:

```text
SHA256("task16-training-extension-v1::" + task_id)
```

The same deterministic order is used when combining eligible old candidates and
extension candidates. Every verifier-valid extension candidate receives exactly
4 base-Qwen3-8B rollouts. Every discovery-mixed candidate receives exactly 4
additional rollouts, for a total of 8. Confirmed mixed means 2/8 through 6/8
successes. The entire fixed extension is processed before selection; the first
four confirmed candidates in the frozen order are selected. A total below four
is a terminal `TRAINING_POOL_RECOVERY_FAILED_NO_TRAINING` result, with no second
extension.

## Safety and scientific boundary

All writes remain below `/mnt/data/ywj/task16_hierarchical_gate_v1`. The six
blind IDs are not screened or otherwise outcome-touched. `beb73e6a` remains
ineligible. This amendment permits no optimizer update and no primary
evaluation; both remain zero throughout recovery.
