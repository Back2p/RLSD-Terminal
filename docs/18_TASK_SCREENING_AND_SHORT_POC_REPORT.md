# Task 09 — Mixed-Signal Endless Screening and Short Terminal-RLSD Pilot

Date: 2026-09-14

## Outcome

Overall: **PASS** for the bounded operating-point and engineering pilot gates.

The screening found real mixed-signal Endless tasks only after the prescribed
model-escalation gate from Qwen3-1.7B to the already available Qwen3-8B.
The selected batch produced nonzero GRPO advantages and gradients. The
same-batch audit proved teacher/student target alignment, mask constraints,
finite RLSD tensors, and nontrivial advantage reweighting. Baseline and
Terminal-RLSD both completed the bounded three-update pilot.

This is not evidence of a statistically significant learning improvement.
The one-seed pilot has equal mean rollout reward for the two conditions and is
only a readiness result for a later multi-seed experiment.

## Runtime and safety

The accepted runtime path was kept frozen:

| Component | Version / location |
|---|---|
| Python | 3.12.14 |
| Ray | 2.44.0 |
| PyTorch | 2.7.0+cu128 |
| vLLM | 0.9.2 |
| SkyRL | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| Endless | `99f4c74b75faacf21e53d3dc01df170902e924cb` |
| RLSD reference | `aca313b978de4fb3a509ddf1831bf61fe597a2eb` |
| Model | Qwen3-8B, `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B` |
| Container runtime | user-space Apptainer 1.5.3 with the accepted fakeroot helper |

All server-side mutable state, caches, Ray temporary directories, Apptainer
state, task SIFs, datasets, logs, checkpoints, exports, and audit evidence
were kept below `/mnt/data/ywj/rlsd_terminal_runtime09` or another existing
read-only model/runtime path in the user's `YWJ` tree. No sudo, system
configuration change, global cleanup, or other-user process/file mutation was
used. The unrelated process `1297595` was left untouched. GPU memory was free
after each completed run.

The short pilot used the measured 8-GPU separate topology: four GPUs for the
policy/FSDP side and four GPUs for the rollout/reference side, with one vLLM
TP=4 engine. Screening used only two GPUs. GRPO was explicit with
`n_samples_per_prompt=4`; reward stayed the unchanged binary Endless verifier
reward; rollout used real multi-turn Endless environments with
`use_conversation_multi_turn=true` and the shared `</command>` stop rule.

## Stage A — task screening

The initial Qwen3-1.7B screen used 12 real tasks and four independent rollouts
per task (48 rollouts total). It produced 0 successes and 0.00 success rate on
every task. Per the task's escalation rule, this was recorded before trying the
stronger already available checkpoint. No training was run during screening.

The Qwen3-8B screen used the same 12 tasks and four rollouts per task. All 12
task containers built successfully and all 48 rollout attempts completed
without container/runtime failure. `configured_max_turns=8` was fixed. The
harness records action-marker diagnostics rather than asserting that marker
count equals exact environment turns, so `avg_turns` is intentionally `N/R`.

| Task | Build | Reference verifier | Reference solution | Rollouts | Success | Rate | Avg response tokens | Failure summary |
|---|---|---|---|---:|---:|---:|---:|---|
| `task_000000_0033979a` | PASS | PASS | yes | 4 | 4 | 1.00 | 1946.00 | success 4 |
| `task_000000_003d339f` | PASS | FAIL* | yes | 4 | 0 | 0.00 | 1526.75 | incomplete 4 |
| `task_000000_0063591c` | PASS | PASS | yes | 4 | 1 | 0.25 | 2364.25 | length 1, incomplete 2 |
| `task_000000_0090c771` | PASS | PASS | yes | 4 | 0 | 0.00 | 2507.25 | length 3, incomplete 1 |
| `task_000000_009a1afa` | PASS | PASS | yes | 4 | 3 | 0.75 | 1796.75 | incomplete 1 |
| `task_000000_00ac916d` | PASS | PASS | yes | 4 | 0 | 0.00 | 2922.75 | length 2, incomplete 2 |
| `task_000000_00b7d96d` | PASS | PASS | yes | 4 | 3 | 0.75 | 3810.50 | length 1 |
| `task_000000_00e67104` | PASS | FAIL* | yes | 4 | 0 | 0.00 | 1649.00 | incomplete 4 |
| `task_000000_010b99da` | PASS | PASS | yes | 4 | 0 | 0.00 | 2127.00 | length 1, incomplete 3 |
| `task_000000_010d25ed` | PASS | FAIL* | yes | 4 | 0 | 0.00 | 1231.50 | length 2, incomplete 2 |
| `task_000000_010fa6d9` | PASS | PASS | yes | 4 | 0 | 0.00 | 2238.50 | incomplete 4 |
| `task_000000_0119f5d7` | PASS | PASS | yes | 4 | 0 | 0.00 | 2950.00 | length 2, incomplete 2 |

`*` The three reference-verifier failures were not agent failures: the
reference solution created the expected files, but the shared server umask
left directory/file modes at 775/664 instead of the verifier's exact 755/644
expectation. Verifier bytes were not changed. These three tasks were excluded
from oracle-eligible pilot selection.

The resulting buckets were:

- `TOO_EASY`: `task_000000_0033979a` (4/4).
- `MIXED_SIGNAL`: `task_000000_0063591c` (1/4),
  `task_000000_009a1afa` (3/4), and `task_000000_00b7d96d` (3/4).
- `TOO_HARD`: the remaining non-excluded tasks with 0/4; the three reference
  verifier failures remain non-eligible and are not pilot candidates.

The 1.7B all-zero screen and the 8B compatibility check were both recorded
before the full 8B screen. The 8B tokenizer was the real Qwen2 tokenizer with
the model's chat template; compatibility and generation-prompt checks passed.

## Oracle sidecars and leakage check

The selected task set was staged from the official task files byte-for-byte,
with source solution and verifier SHA256 provenance recorded. The teacher-only
abstract guidelines were:

| Task | Teacher-only guideline purpose |
|---|---|
| `task_000000_0063591c` | Convert the existing ISO-8859-1 configuration to a UTF-8 sibling with identical decoded text/newlines and append one UTC audit line with the six required fields. |
| `task_000000_009a1afa` | Read the solver CSV without modifying it, find the minimum objective, and write only the required one-line `best_objective` summary. |
| `task_000000_00b7d96d` | Create the isolated `api-test` virtual environment, install exact `httpx`/`requests` versions, and write the two ordered requirement/installation records. |

The guidelines were stored in `data/task09_oracle_specs.jsonl` and joined
only into `extra_info`. The dataset generator asserted that no public student
prompt contains its guideline; the check passed for all four generated rows
(three selected tasks plus one extra copy to keep the 4-way data-parallel batch
non-empty). The sidecar records `teacher_only=true`, source-solution SHA256,
and verifier SHA256.

## Stage B — real nonzero GRPO and RLSD gates

The initial 8-GPU one-step run used `max_input_length=2048`, `max_turns=4`,
and `max_generate_length=256` after the longer 4096/8/512 configuration
hit a policy-memory limit. The bounded successful baseline one-step produced
16 trajectories, raw reward 0.3125, raw advantage absolute mean 0.5361,
`raw_grad_norm=1.3523`, and `policy_update_steps=1`.

The matching RLSD one-step produced 16 trajectories, raw reward 0.1875,
raw advantage absolute mean 0.3820, `delta_abs_mean=0.1033`, reweighted
advantage absolute mean 0.4042, `raw_grad_norm=0.9669`, one teacher forward
(`teacher_forward_time` about 1.64 s), and `missing_oracle_ratio=0`. Both
conditions had finite losses and completed one optimizer update.

Thus the runtime mixed-signal gate passed: real groups contained both binary
reward 0 and reward 1, GRPO was the configured advantage estimator, raw
advantages were finite and nonzero, and the baseline gradient was nonzero.

For the same-batch mechanistic audit, the serialized real RLSD batch and its
per-rank compact action-token evidence passed
`scripts/verify_task09_same_batch.py`:

| Check | Result |
|---|---:|
| Evidence files | 16 |
| Evidence action tokens | 1024 |
| Nonzero raw-advantage tokens | 512 |
| Tokens with `A != 0` and `A_hat != A` | 210 |
| Maximum `abs(A_hat-A)` | 0.1499997377 |
| Teacher target IDs equal student response IDs | PASS |
| `loss_mask` binary and subset of `response_mask` | PASS |
| Response positions with `loss_mask=0` | 2184 |
| Formula and all evidence tensors finite | PASS |

The audit patch in `patches/skyrl_task09_evidence_audit.patch` is optional
instrumentation applied after the validated Terminal-RLSD patch. It dumps only
a bounded 64-token sample per local policy step and does not alter the RLSD
formula or actor loss. The checker recomputes the fixed formula
`A_hat = A * ((1-lambda) + lambda * clip(exp(sign(A)*(teacher_logp-student_logp)), 1-clip, 1+clip))`
with `lambda=0.5` and `clip=0.2`.

The separate baseline and RLSD rollout dumps were not expected to contain the
same sampled response IDs because each condition is an independent stochastic
run. A direct cross-run response-multiset comparison therefore failed and was
not used as a gate. The same-batch audit above is the valid mechanistic check:
it compares raw GRPO `A` and RLSD `A_hat` on one serialized batch with the
same sequences, masks, binary rewards, and aligned teacher targets.

## Stage C — paired short pilot

The cost-bounded pilot ran three optimizer updates per condition, below the
20-update task limit, from the same Qwen3-8B checkpoint and with identical
data/configuration. The conditions differed only by the Terminal-RLSD flag.

| Condition | Updates | Raw reward by update | Mean rollout success/reward | Mean pass@4 | Raw grad norm by update | RLSD reweighted abs advantage |
|---|---:|---|---:|---:|---|---|
| Baseline GRPO | 3/3 | 0.125, 0.1875, 0.3125 | 0.2083 | 0.4167 | 1.7692, 1.1369, 1.3183 | n/a |
| GRPO + Terminal-RLSD | 3/3 | 0.125, 0.2500, 0.2500 | 0.2083 | 0.5000 | 1.4660, 2.2326, 0.0000 | 0.3748, 0.5915, 0.0000 |

The RLSD condition had nonzero reweighting and gradients on its first two
updates. Its third group had equal reward across the group, so centered GRPO
advantage and the resulting gradient were naturally zero; this was a valid
zero-signal batch, not a runtime failure. Both conditions logged
`policy_update_steps=1` per update, reached `Training done`, and had no OOM,
traceback, or rollout/container failure.

The mean rollout success/reward is identical in this one-seed, three-update
pilot. The higher RLSD mean pass@4 is descriptive only and is not an efficacy
claim.

## Systems profile

The short successful runs used the 8-GPU separate topology. The observed peak
memory in MiB was:

| Condition | Per-GPU peak MiB (GPU 0..7) | Maximum |
|---|---|---:|
| Baseline | 13027, 12427, 11851, 11851, 22433, 22137, 22455, 22431 | 22455 |
| Terminal-RLSD | 11839, 11239, 10663, 10663, 22491, 22153, 22503, 22485 | 22503 |

The successful three-update pilot took about 6.4 minutes per condition. The
short successful one-step runs took about 214 seconds for baseline and about
128 seconds for the later RLSD run, with small differences from initialization
and sampling. The longer 4096/8/512 configuration was not treated as a pass:
it OOMed during policy training, so the pilot was reduced before comparison.

## Risks and recommendation

1. The Qwen3-1.7B operating point was all-zero on this 12-task sample; the
   result depends on the already available Qwen3-8B checkpoint and must not be
   generalized to 1.7B.
2. Only three mixed tasks, one seed, and three updates per condition were used.
   This is insufficient for a scientific improvement claim; formal work needs
   multiple seeds, a larger fixed task set, and a predeclared evaluation.
3. Three tasks have reference-solution verifier permission failures caused by
   server umask. They were excluded from pilot selection rather than repaired
   by changing verifier semantics.
4. Baseline/RLSD pilot rollouts are independent stochastic runs, not paired
   identical sampled trajectories. The same-batch audit establishes the
   mechanistic RLSD transformation, not paired task-level causality.
5. The logs show very large unclipped `weight_mean` values on some RLSD
   updates, while the clipped weight is used in `A_hat`. Weight/log stability
   should be monitored explicitly in the formal multi-seed run.
6. The screen harness reports action-marker diagnostics, not exact turn counts;
   exact per-turn accounting should be added before a publication-scale run.

Recommendation: **GO_FORMAL_MULTI_SEED** — the engineering and nonzero-signal
operating point is ready for the next controlled experiment, with no claim
that Terminal-RLSD improved reward in this pilot.

## Reproducibility artifacts

Committed small artifacts are:

- `data/task09_oracle_specs.jsonl`
- `scripts/stage_endless_task_pool.py`
- `scripts/verify_endless_task_pool.py`
- `scripts/screen_endless_rollouts.py`
- `scripts/make_poc_endless_dataset.py`
- `scripts/run_task09_poc_training.sh`
- `scripts/verify_task09_same_batch.py`
- `patches/skyrl_task09_evidence_audit.patch`

Raw rollout conversations, model files, SIFs, caches, full tensor dumps, and
server logs remain outside Git under the user's server directory.
