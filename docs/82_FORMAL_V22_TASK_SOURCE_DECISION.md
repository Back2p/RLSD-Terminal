# Formal v2.2 Task-Source Decision

Date: 2026-09-20  
Status: `NO_SOURCE_READY_FOR_FORMAL_TRAINING`  
Training / optimizer / critic / teacher / evaluation: `NOT_STARTED`

## Decision summary

No currently audited source is ready to become the Formal v2.2 training pool.
The blocking condition is data readiness, not the Hierarchical Credit
implementation.

The source decision is:

1. **Endless:** keep as historical mechanism evidence; do not reuse its 24
   screened identities and do not claim a fresh expansion is available.
2. **TermiGen:** technically the easiest source to run offline in this
   project, but it still requires a new G=4096 action-format-aware difficulty
   calibration before any training pool can be selected.
3. **TerminalWorld:** the strongest external candidate on paper because its
   public project describes reproduced environments, reference solutions,
   tests, and a verified subset; no immutable local/server snapshot has yet
   been staged or replayed here.
4. **CLI-Universe:** promising because its paper describes executable Docker
   environments, reference solutions, and fail-to-pass filtering; artifact
   access, licensing, snapshot identity, and local replay remain unverified.
5. **Terminal-World:** promising at the research level, but its training
   environments and data-release/replay contract are not yet verified in this
   workspace.

Therefore: **do not start Hindsight vs Hierarchical training.** The next
authorized step should be a source-specific staging and structural replay
gate, followed by the frozen Stage A/B calibration protocol only after a
fresh candidate universe and exclusion manifest are committed.

## Evidence ledger

| Source | Environment | Verifier/reference contract | Freshness/access | Current decision |
|---|---|---|---|---|
| Endless historical pool | `SERVER_VERIFIED` for 24 cached task dirs | `SERVER_VERIFIED` | No fresh task dirs in pinned upstream checkout; all 24 identities already used | Historical only |
| TermiGen / terminal-bench-env | `SERVER_VERIFIED` for the relayed offline Harbor source and DEV runtime families | Metadata/tests verified; no shipped reference witness in the audited Harbor tree | 3,566 task dirs locally audited; prior screen was not RL-friendly under its old scaffold | Candidate after calibration |
| TerminalWorld | `PUBLIC_SOURCE_ONLY` | Public project describes Docker environments, `solve.sh`, tests, no-op/reference/partial validation, and a 200-task verified subset | No immutable snapshot staged on this server | Best external candidate, pending staging |
| CLI-Universe | `PUBLIC_SOURCE_ONLY` | Paper describes executable Docker environments, reference solutions, and fail-to-pass filtering | No artifact/version/license replayed here | Candidate, pending access audit |
| Terminal-World | `PUBLIC_SOURCE_ONLY` | Paper describes generated training environments and teacher trajectories; replay contract not checked here | No local/server artifact audit | Research lead only |

`PUBLIC_SOURCE_ONLY` is not a pass. It means the claim is supported by the
source's public documentation/paper but has not crossed this project's local
artifact, offline build, verifier, and replay gates.

## Endless expansion audit

The pinned Endless source checkout is available at:

`/mnt/data/ywj/rlsd_terminal_runtime08/tmp/endless-terminals-upstream`

The checkout is pinned to source commit
`99f4c74b75faacf21e53d3dc01df170902e924cb` and contains zero `task_*`
directories. Historical project-owned task roots do exist, including the 24
Task 10 candidates, but those identities are already contaminated for a new
confirmatory experiment by prior screening and formal selection.

The historical calibration result was:

- 24 tasks with 4 coarse rollouts each;
- 6 coarse candidates received 4 additional rollouts;
- 5 tasks landed in `1/8--6/8`;
- 1 task landed at `7/8`;
- 16 tasks were `0/4` and 2 were `4/4`.

This demonstrates that the Endless contract can produce useful reward
variance. It does **not** provide a fresh training pool. Restoring a fresh
official dataset snapshot or generating a separately frozen, independently
verified task set is required before reuse.

## TermiGen audit

The project-owned offline source is:

`/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local`

It is pinned to TermiGen source commit
`03bddac74ada2fa344df0e93b4a3ace2034294d1`. The source-contract audit found
3,566 Harbor task directories with instruction, task metadata, Dockerfile, and
verifier/test entrypoint. The audited Harbor tree did not ship an executable
successful reference witness or successful trajectory, so structural validity
does not by itself establish semantic solvability.

The project has already validated offline SIF/runtime behavior across four
DEV runtime families and validated the Qwen/SkyRL adapter on permanently
excluded DEV tasks. However, the old Formal v2.1 target-model screen used a
short generation budget and produced only one qualifier among 48 candidates.
That result must not be treated as a source-level impossibility result. A
future TermiGen attempt must first freeze the current action-format scaffold
(including the validated 4096-token generation budget), then run the fixed
Stage A/B difficulty calibration on a fresh, structurally qualified window.

Public source reference: <https://github.com/ucsb-mlsec/terminal-bench-env>.

## External-source audit

### TerminalWorld

The public project describes a pipeline from terminal recordings to 1,530
validated environments and a 200-task manually verified subset. It documents
an instruction, Docker environment, reference solution, and generated tests,
with no-op/reference/partial replay checks. These properties align well with
the required task/environment/verifier contract and make it the strongest
external candidate for a controlled source-stage audit.

What is still missing here is not a literature claim but an engineering
proof: obtain a fixed snapshot, verify its license and task identities, build
an offline canary under the YWJ boundary, replay the reference, prove pristine
failure and reference success, and only then run model-free structural
qualification.

Public references: <https://github.com/EuniAI/TerminalWorld> and
<https://terminalworld.ai/>.

### CLI-Universe

The public paper reports a task-synthesis pipeline that realizes candidates as
executable Dockerized environments and filters them with reference solutions
and fail-to-pass validation. It reports a distilled 6,000-trajectory dataset.
This is attractive for a future RL data source because the construction
process explicitly targets executable verification rather than only text
trajectories.

The project has not yet verified a stable downloadable task snapshot,
identity/version contract, license, offline build path, or compatibility with
the current Apptainer/adapter stack. It therefore cannot be selected by size
or paper-level success claims alone.

Public reference: <https://arxiv.org/abs/2606.22883>.

### Terminal-World

The public paper describes a skill-based synthesis pipeline and reports 5,723
training environments. It is relevant to the research question, but this
audit did not verify a public task artifact with a reproducible environment,
verifier, reference replay, and stable revision available under the current
server restrictions. Keep it as a research lead, not an execution decision.

Public reference: <https://arxiv.org/abs/2605.20876>.

## Frozen calibration protocol for the next source

The following protocol is a reusable gate, not a permission to run it on an
unfrozen source:

### Stage A — coarse

- Freeze source revision, task identity ordering, exclusion manifest, runner,
  tokenizer/template, sampling parameters, horizon, and timeout before the
  first model call.
- Run exactly 4 rollouts per structurally qualified candidate.
- Record success/reward, failure reason, trajectory length, turn count, and
  runtime/lifecycle failures.
- Classify `0/4` as hard, `4/4` as easy/ceiling, and `1--3/4` as a candidate.

### Stage B — qualification

- Every Stage A candidate receives exactly 4 additional rollouts.
- No candidate is resampled because of an unattractive outcome or a failed
  reward.
- Prefer total success counts `1/8--6/8` inclusive.
- Commit the complete result ledger and analyzer before choosing a training
  pool.

This calibration is source/scaffold-specific. Results from historical Endless,
TermiGen G=256, and the later Stage 0A.1 G=4096 action-format audit must not be
pooled as if they were one distribution.

## Integrity and safety status

- Local repository synchronized to supervisor commit `6fb080eb0579b1e74ef86adfc22dbc2a2ba45cd7` before this audit.
- Server writes: none required by this audit.
- Server YWJ root: `/mnt/data/ywj`.
- Server free space observed: `491,268,096,000` bytes.
- GPUs used: none.
- Qwen inference: none.
- Training/optimizer/backward: none.
- Critic/teacher/guideline: none.
- Formal evaluation: none.
- Files deleted: none.
- Processes killed or modified: none; unrelated processes were left untouched.
- System-wide configuration: unchanged.

## Final recommendation

`BLOCKED_BY_FRESH_SOURCE_READINESS`, not `BLOCKED_BY_ALGORITHM`.

Preferred next action: stage and audit a fixed TerminalWorld snapshot if its
artifacts and license can be obtained without violating the server boundary.
In parallel, TermiGen remains the most immediately executable fallback, but
only with a new fresh task window and the current action-format-aware Stage
A/B calibration. Do not start formal Hindsight vs Hierarchical training until
one of these paths produces a committed fresh training pool and a separate
blind/evaluation split.
