# Formal v2.2 External Verifier Dependency Recovery Policy

## Purpose

During Endless fresh pool runtime qualification, some failures are caused by external verifier dependency transport instability rather than task/environment defects.

Example:

- build PASS
- initialization PASS
- reset isolation PASS
- student isolation PASS
- final verifier command timeout
- no evidence of task-specific verifier contract failure

These cases must not be silently classified as task failures.

## Trigger

When a task reaches:

`BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

and all runtime identity checks pass:

- task identity unchanged;
- source hash unchanged;
- SIF hash unchanged;
- verifier implementation unchanged;
- runtime configuration unchanged;

then execute one bounded recovery automatically.

## Recovery Rule

Allowed:

- exactly one recovery attempt;
- rerun the final verifier stage only;
- preserve all original evidence;
- append recovery evidence.

Forbidden:

- modifying task files;
- patching verifier logic;
- changing dependencies;
- changing runtime configuration;
- infinite retry;
- classifying timeout as task failure without evidence.

## Outcomes

### Recovery PASS

Transition:

`BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY` → `RUNTIME_QUALIFIED`

Evidence must contain:

- original timeout log;
- recovery execution log;
- unchanged identity hashes;
- final successful verifier result.

### Recovery FAIL

Keep:

`BLOCKED_EXTERNAL_VERIFIER_DEPENDENCY`

Stop and request Supervisor review.

## Scope

This policy only applies to runtime materialization qualification.

It does not authorize:

- Qwen inference;
- reward screening;
- critic;
- teacher;
- training;
- formal evaluation.
