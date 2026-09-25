# Formal v2.3 Batch-2 Runner Compatibility Note

Date: 2026-09-25

## Scope

This is an engineering compatibility note for the already-frozen Batch-2
protocol in `docs/130_FORMAL_V23_BATCH1_SEAL_AND_BATCH2_EXPANSION.md`. It adds
explicit batch-2 support to the deterministic model-free qualification and H8
screening runners. It does not alter task eligibility, ordering, runtime
qualification gates, family classification, horizon, rollout count, seed
formula, model configuration, difficulty bands, or Protocol-109 thresholds.

## Qualification runner

The qualification runner accepts explicit `--batch-number`,
`--start-after-ordered-index`, and `--first-screen-rank` arguments. Batch-1
defaults remain unchanged (`1`, `256`, `97`). Batch-2 is accepted only with
the frozen tuple (`2`, `290`, `129`). It traverses the existing frozen clean
candidate stream in ascending order, retains only already-frozen eligible
rows strictly after the batch boundary, and stops after 32 newly
`RUNTIME_QUALIFIED` candidates. It does not select by family, reward, or
expected difficulty.

Batch-specific evidence names, schema/status labels, implementation identity,
screen ranks, and seed ranges are generated from the explicit batch number.
Batch-2 therefore freezes ranks 129–160 and the global seed range 71024–71279.
The same bounded model-free runtime qualification and fail-closed integrity
behavior are used.

## Screening runner

The screening runner recognizes the Batch-2 pre-Qwen manifest status only as
an explicit 32-task profile at ranks 129–160. Because this new manifest hash
is not known when this code is committed, Batch-2 invocation must provide
`--expected-manifest-canonical-sha256` from the independently committed and
reverse-verified pre-Qwen freeze. The runner recomputes the manifest canonical
hash and requires an exact match; it does not accept a self-declared hash as
the sole trust anchor.

Before model initialization, the runner cross-checks all 256 rank/slot keys,
the global seed formula, ordered candidate identities after index 290, zero
pre-screen scientific counters, raw hashes for the source/type/qualification
manifests, their schema/status/runtime/implementation cross-links, every
task's family and qualification-row identity, live task-tree and metadata
hashes, and SIF bytes/hash. Batch-1's existing fixed-hash validation remains
in place, as does Batch-0 validation.

Any lifecycle/infrastructure-failed screening key remains fail-closed: a
subsequent attempt requires an explicit exact-key authorization event linked
to the failure and the verified repair identity. No completed canonical
outcome is resumed as a new attempt and no task or seed is substituted.

## Verification

The focused regression suite covers Batch-0 and Batch-1 preservation,
Batch-2 rank/seed/hash gates, Batch-2 source/type/qualification cross-links,
and exact retry authorization. No target model is called by these tests.

The first Batch-2 target-model call remains forbidden until the pre-Qwen
manifests are committed to GitHub main and their hashes are independently
verified from the remote commit, as required by Protocol 130.
