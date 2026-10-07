# Protocol195 — Protocol194 Gate E dispatch repair candidate

Status: **MODEL-FREE CANDIDATE TESTS PASS; STOP**. Protocol194 remains
permanently **CLOSED / HARD STOP** after its single Gate E claim was consumed.
This candidate does not authorize another Gate E invocation, a model load, or
training. Preserve the Protocol194 claim and hard-stop evidence unchanged.

## Research-line boundary

The two-week R3 line remains the bounded learnability diagnostic:

> frozen selected19 text-reconstructed demonstrations → one fixed seed17
> Qwen3-8B SFT → paired comparison against the same-interface BASE on the
> frozen 40-key endpoint.

No model run has occurred under this candidate. The P194 hard stop is an
engineering event, not evidence that supervision helps or fails. Any future
result remains single-seed, in-pool, preliminary and does not establish held-out
generalization, causality, or statistical significance.

## P194 failure boundary

The single authorized P194 Gate E invocation created its immutable claim and
then stopped before the durable tmux submission marker, tmux submission, child
process, or model activity. The shared supervisor accepted only
`R3_JOB_DISPATCH_CLAIMED`, while the exact P194 Gate E claim used
`R3_PROTOCOL194_GATE_E_LOAD_ONLY_CLAIMED`. Separately, the executor and child
validator used the command alias `load-only-child`, but the real argparse
contract accepts `gate-e-load-only-child`. The P194 attempt remains consumed;
do not repair it in place or replay it.

## Narrow candidate changes

1. Preserve the generic supervisor claim contract. Add a narrowly exact
   exception for the P194 Gate E claim: matching protocol, stage, job id,
   session, and `retry_permitted == resume_permitted == false`.
2. Centralize the Gate E child argv and mode constant in the executor, and use
   that same helper when creating the claim and validating it in the child.
   The final argv item must be exactly `gate-e-load-only-child`, the parser's
   accepted spelling.
3. Keep the supervisor's self-test tmux session names within the already
   approved `r3_sft_protocol194_` namespace so the self-test exercises the real
   namespace guard.
4. Add executable model-free regressions. They must validate the special claim
   allowlist and rejection of altered fields; execute the real executor entry
   path through claim validation and stop at the first attempted `import
   torch`; and exercise the real supervisor dispatch plus `run-claimed-job`
   CLI using an isolated fake `tmux` executable and a harmless temporary child.
   The duplicate submission must be rejected before another fake-tmux
   `new-session` call.

These changes do not alter frozen scientific inputs, model/runtime config,
trainer, optimizer, data, or P194's one-shot state. They do not create or
consume a model authorization.

## Model-free qualification

Run the pinned-server model-free test suite and compile the changed Python
files. The real supervisor-chain test requires Linux `/proc` because the
existing supervisor verifies process identity using the kernel boot id and
process argv; on other platforms that one test is explicitly skipped and must
be executed on the pinned Linux server. The executor test intercepts the first
Torch import in a fresh subprocess; it must prove the exact Gate E claim/argv
was validated before reaching that boundary. Do not invoke the production
`gate-e-preflight` mode.

Acceptance requires all of the following:

- the special claim is accepted only with its exact immutable, nonretryable
  identity; generic claim behavior is unchanged;
- claim producer and child verifier share one exact argv helper;
- the actual CLI parser/claim-validation path reaches, but cannot cross, the
  first Torch import;
- the actual supervisor CLI and one-shot marker path dispatch a harmless child
  once through fake tmux, with a duplicate rejected before a second submit;
- no claim/auth/run-root is created in production paths, the isolated Gate E
  CLI check stops at its first Torch import without loading Torch, and model
  loads, forwards, generations, optimizer updates, critic calls, teacher
  forwards, and evaluations all remain zero.

After candidate tests and source review, stop. A future attempt to load the
model requires a distinct protocol and separate authorization; a candidate PASS
does not silently revive Protocol194.

## Candidate closeout — 2026-10-07

Candidate commit `84e33271cfc2c7fe694251ba2c9699c830877fbe` was pushed to
`research/r3-text-reconstructed-prep` and fetched back from GitHub; local HEAD
and fetched branch HEAD matched. The current `main` was not changed. The exact
commit was transferred as a Git bundle because the server checkout's configured
`origin` points to a separate local source repository, whose branch tip is not
the GitHub branch. Tests ran in a new detached worktree at that exact commit;
the original Protocol194 checkout remained clean and untouched.

On `lh4090-node031`, pinned Python 3.12.14 compiled all three changed Python
files and the complete `test_r3_protocol194*.py` selection passed **37/37**
(0 failures, 0 skips). This includes the actual executor CLI validation through
the first attempted Torch import, with the import intercepted before it could
load, and the real supervisor submit/`run-claimed-job` CLI path using a temporary
fake-tmux executable and a harmless child. The child ran exactly once; a second
submission was rejected before another `new-session` call. The real tmux
supervisor self-test also passed its four CPU-only cases, including accepted-
then-acknowledgement-lost and duplicate rejection. Its reported
`training_or_model_activity` was 0.

The server candidate worktree was clean after tests. All eight GPUs showed 0 MiB
VRAM used at the post-test snapshot. The original consumed Protocol194 claim
and attestation remained byte-identical (SHA256
`d77643955976664ffe7c290ac423113e12752af61cd0d842ffb143b27c3d3b32` and
`802713c774f8945f9bd62400cc209b32103ed7f6b13643fa99164e7e9a4b2f5a`). Its
production Gate E directory still contains only the original failure record,
claim, and claim attestation; no submission marker, dispatch receipt, child,
training root, or endpoint root was created by this candidate.

The machine-readable result and exact source SHA256s are in
[`docs/evidence/r3_text_reconstructed_20261002/status/protocol195_candidate_20261007/model_free_test_attestation.json`](evidence/r3_text_reconstructed_20261002/status/protocol195_candidate_20261007/model_free_test_attestation.json).
Candidate counters are all zero: model weight loads, model forwards, generation,
optimizer constructions/updates, critic calls, teacher forwards, and endpoint
trajectories. **Stop here. No Gate E preflight, claim, authorization, training,
or evaluation is authorized by this closeout.**
