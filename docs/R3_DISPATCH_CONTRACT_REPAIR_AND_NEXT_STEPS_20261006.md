# R3 dispatch contract repair and next steps — 2026-10-06

Status: candidate implemented; local regression passed; pinned-server verification pending.

## Research decision

The September 28–October 11 question remains whether unstable gains reflect
optimization, insufficient usable supervision, or model/tool capability. The
current priority is the bounded selected19 SFT diagnostic and its paired
40-key N20 endpoint. Protocol190 produced no model result. Its consumed claim
and all historical evidence remain immutable; its authorization is not resealed.

The user's request to review, plan, and execute is applied here to the immediate
engineering dependency: repair the marker producer and verify the real producer
and consumers together. This repair package does not authorize another model
dispatch or reopen Protocol190.

## Confirmed defect and narrow repair

The supervisor wrote a durable marker without `resume_permitted`. The trainer
required that field to be explicitly `False`. The claim hash and other tested
fields matched. The source repair adds exactly one field to the producer;
trainer guards, optimizer, data, masks, model, budgets, runtime profile, output
paths, and historical authorization bytes are unchanged.

The original test suite exercised binding validation and isolated mocked child
entry. It did not pass the actual supervisor-produced marker to the trainer
guard. The new regression calls the real executor dispatch, real supervisor
marker writer, real executor child validator, and real trainer dispatch guard.
Only external tmux creation and live host audit are replaced in the fixture.
No child process, checkpoint, GPU workload, or scientific claim is created.

Before the source repair, the two positive integration cases reproduced the
same RuntimeError. After repair, all six tests pass, including absent/invalid
resume values, claim-hash tampering, duplicate transport rejection, and entry
into the real `train()` function up to its next runtime check. This boundary
test is not a complete pre-model or distributed training rehearsal.

The consumed binding regression now checks every source against executed
revision `2d1ec91a6582a3bdf1fd969f475325e598ace7f7`. It no longer confuses
immutable historical bindings with repaired candidate bytes. Separate live
fixture tests still exercise current-source binding validation.

## Execution sequence and acceptance

1. Complete the 94-test R3 suite under the pinned server interpreter in an
   isolated candidate checkout. Local results are 91 passed, 3 skipped because
   this Mac lacks Torch/Gloo; only a server pass closes that gap. Preserve test
   output, candidate source hashes, and original Protocol190 evidence hashes.
2. Before any future authorization, build a separate recovery execution identity
   with disjoint roots. Carry forward exact scientific inputs and perform an
   integrated pre-model rehearsal covering both real marker production and the
   four-rank trainer path up to the first tokenizer/model load. Current marker
   tests and the earlier Protocol189 rehearsal are supporting checks, not a
   substitute for this combined gate on the eventual execution bundle.
3. Seal and reverse-verify the new bundle, authorization and fresh resource audit
   only after that gate passes. Keep the 1.1 TB guard and 50 GB reserve; preserve
   all historical roots. Protocol190's consumed claim is never reused.
4. The research target remains one fresh Qwen3-8B seed17 selected19 SFT: three
   epochs, 57 example presentations, 48,087 action-label presentations, 15
   optimizer updates, final U15 export. Validate the export before the same
   frozen 40-key endpoint and report paired outcomes against the sealed R3 BASE.
5. Interpret the result as single-seed, in-pool, preliminary. Positive change
   supports learnability under this recipe. Null/negative change requires fit
   and runtime diagnostics before any model-capability conclusion. Choose the
   stronger-model reference/R4 preparation only after this bounded result.

No automatic extra seed, LR sweep, credit-method arm, endpoint-driven checkpoint
selection, blind evaluation, Terminal-Bench, or historical asset deletion is
part of this repair. Ordinary model-free repairs proceed autonomously; a consumed
experimental claim remains terminal for its own execution identity.

## Reusable lesson

Test a persisted record by feeding the producer's actual bytes into its next
consumer. Independent fixtures can each look valid while encoding incompatible
schemas. Counts of passing tests do not establish execution-chain coverage.
