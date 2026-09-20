# Formal v2.2 Index 59 External Verifier Dependency Recovery

Status: `AUTHORIZED_PENDING`

This is an append-only engineering recovery under the frozen Formal v2.2
Endless scale protocol. It does not change the task universe, ordering,
qualification contract, screening protocol, or any scientific parameter.

## Scope

- Parent protocol: `b30797ce0e369ee9ae3403bae2140da76e6bf2d3`
- Target: ordered index `59`, task `task_000000_25668679`
- Previous status: `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`
- Previous failure: final verifier command timed out while the task's build,
  pristine state, reset isolation, persistent episode, student isolation, and
  teardown checks passed.
- Model calls, reward screening, optimizer updates, critic, teacher, and
  formal evaluation remain `0`.

## Bounded recovery rule

Exactly one recovery attempt is authorized for this same task identity. The
retry must reuse the existing frozen task tree, source commit, SIF, Apptainer
binary, dependency relay, verifier, command timeout, and verifier timeout.
No task file, verifier, dependency version, runtime code, or timeout may be
modified. The original attempt and its evidence must remain unchanged.

The retry must use a separate runtime/evidence output path and must be
recorded as `recovery_attempt=1`; it must not resample, regenerate, or replace
the original attempt.

## Outcomes

- If the unchanged retry passes the full qualification contract, append a
  recovery row and promote index 59 to `RUNTIME_QUALIFIED`.
- If the unchanged retry reproduces the external verifier dependency timeout,
  append `EXCLUDED_EXTERNAL_VERIFIER_DEPENDENCY` and preserve both attempts;
  only then may the frozen ordered scan continue at index 60.
- If the retry encounters a generic infrastructure/build/lifecycle failure,
  stop with `BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY_RECOVERY` and request review.

No Qwen inference, screening, training, resampling, or evaluation is allowed
under this recovery.
