# Formal v2.1 TermiGen Source and Runtime Audit

Status: `BLOCKED_TERMIGEN_RUNTIME`

## Scope

This audit uses the immutable relayed TermiGen source at `/mnt/data/ywj/formal_v21_source/termigen_terminal_bench_env_from_local` pinned to
`03bddac74ada2fa344df0e93b4a3ace2034294d1`. It does not run Qwen3-8B, inspect target-model reward, run a
critic or teacher, train, evaluate, select confirmatory identities, or modify
prior scientific assets.

The source-contract audit found 3,566 actual Harbor task directories plus one
auxiliary top-level `data/` directory. All 3,566 tasks are metadata-complete:
instruction, task metadata, a Dockerfile, and a verifier/test entrypoint exist.
The audited Harbor tree contains no `solution/solve.sh` or equivalent shipped
executable witness and no shipped successful trajectory. The 44 ZIP entries
whose names look trajectory/reference/oracle-like are data or test assets, not
official executable witnesses.

## DEV freeze and runtime result

The first 12 metadata-complete tasks in deterministic directory/hash order were
frozen and pushed before any environment execution. They are permanently
DEV-only excluded from future confirmatory pools.

The first uniform runtime canary reached the user-space Apptainer build layer,
but the pinned Dockerfile base image could not be fetched from the server
registry. A local Ubuntu SIF fallback reached `apt-get` package acquisition but
stalled on the shared-network/package retrieval path. The canary was terminated
normally; no other user's process was touched. Because the first sequential
canary did not produce a runnable image, the remaining 11 tasks were not
attempted and no task-specific workaround was introduced.

Consequently:

- environment build/start success: `0/12`;
- verifier runnable: `0/12`;
- pristine leakage/already-solved: not observed because runtime was blocked;
- witness replay: not available because no witness is shipped;
- target-model reward rollouts and optimizer updates: `0`.

The small runtime probe artifacts remain under `/mnt/data/ywj/formal_v21_runtime`. No prior
experiment files were deleted.

## SkyRL / Terminal-RLSD compatibility

At the code/interface level, one generic Harbor adapter can map instruction to
the student prompt, container startup to environment initialization, shell
commands to action turns, terminal output/state to observations, and the
verifier exit outcome to the binary terminal reward. Existing provenance already
represents action spans and observation gaps.

The Hindsight input remains `(task, ordered actions, observations, terminal
outcome)`. Hierarchical RLSD can continue to score exactly the sampled action
tokens, keep observation/template positions out of the actor loss, detach the
teacher delta, and use `sign(A_turn)`. No credit formula or actor-loss change is
required. The required work is environment plumbing and a user-space container
lifecycle, not a scientific-method change. This interface audit is not runtime
validation and does not establish cross-source generalization.

## Source capacity and scientific implication

After excluding the 12 DEV identities, 3,554 metadata-complete tasks remain
untouched. The raw source capacity is therefore ample, but the engineering gate
is `NOT_READY` because the required DEV lifecycle did not succeed on at least
6/12 tasks. The next gate should fix or provision a safe uniform runtime path,
then rerun only a newly defined DEV set; it must not use target-model outcomes to
repair or filter tasks.

Task16 remains Endless-style pilot/gating evidence. A future TermiGen experiment
would be an internally paired source-specific test of Hindsight versus
Hierarchical, not pooled evidence with Task16 and not yet a cross-source
generalization claim. Because the source switch happened before any Formal-v2.1
target outcome and was caused by the inaccessible Endless/HF payload, a fresh
GRPO arm may be scientifically useful to re-establish a source-local baseline,
but this audit does not decide that arm.

## Safety and reproducibility

- source payload was not committed;
- source was not re-downloaded;
- all project writes were under `/mnt/data/ywj`;
- prior Task16/Formal-v1/Formal-v2/fourway/historical assets were untouched;
- no files from prior experiments were deleted;
- the only terminated processes were the audit's own Apptainer build process
  group after the shared runtime stall.

See the compact JSON evidence beside this report for source hashes, freeze
identities, runtime logs, and compatibility invariants.
