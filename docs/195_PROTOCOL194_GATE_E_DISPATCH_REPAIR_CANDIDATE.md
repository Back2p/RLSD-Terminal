# Protocol195 — Protocol194 Gate E dispatch repair candidate

Status: **model-free candidate qualification only**. Protocol194 remains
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
- no claim/auth/run-root is created in production paths, no model/runtime
  package is imported, and model loads, forwards, generations, optimizer
  updates, critic calls, teacher forwards, and evaluations all remain zero.

After candidate tests and source review, stop. A future attempt to load the
model requires a distinct protocol and separate authorization; a candidate PASS
does not silently revive Protocol194.
