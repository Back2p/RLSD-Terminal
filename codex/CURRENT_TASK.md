# CURRENT TASK — R3 Protocol196 selected19 SFT U15 + paired endpoint

**Research-line check before every phase:** the two-week question is still
whether the flat/credit training signal, supervision, or model-task interface
explains weak stable gains. This bounded task asks one narrower question:
does the already frozen selected19 text-reconstructed action-only dataset
produce a useful same-interface Qwen3-8B SFT checkpoint? Keep it single-seed,
N20, in-pool, preliminary; do not drift to credit/R4/TB or call this
generalization.

The user explicitly delivered the full R3 end-to-end taskbook for execution.
Follow [Protocol196](../docs/196_R3_SELECTED19_SFT_U15_PAIRED40_EXECUTION.md)
as the operative successor. This narrowly supersedes prior taskbook-era STOPs
only for a **new, independent Protocol196**. Protocol193 and Protocol194 stay
permanently closed; never edit, resume, retry, load from, or overwrite their
claims, outputs, or evidence. The old Protocol195 model-free candidate is not
itself authorization.

## Objective and allowed sequence

Complete: exact-source and model-free qualification → Gate E exact-model
load-only → one fresh selected19 U15 SFT → U15 export/compatibility validation
→ one frozen 40-key endpoint → same-key BASE pairing and result seal. Proceed
automatically when each gate passes. Ordinary engineering defects before a
production claim may be fixed narrowly and must be tested through the affected
real path, then resealed. No science-field changes.

1. Continue in the isolated branch `research/r3-protocol196-execution`; never
   use the dirty P193 checkout or the server's stale local `origin` as GitHub.
   Reverse-fetch the exact GitHub research-branch commit and every bound source
   byte before remote gates.
2. Finish Protocol196 adapters/tests and freeze Protocol196. Verify the frozen
   source-data commit `35cd6df836a0ded088a5f9dc01c8762868f8e60a` separately
   from the Protocol196 source HEAD. Do not compare those identities as if
   they were the same commit.
3. Gates A–D: complete pinned-Python compile/test suite with zero skipped
   tests; run `gate-b-gloo-rehearsal` and `gate-c-meta-audit` through the
   executor's exact pinned-runtime subprocess paths; run `gate-d-tests` for
   the exact-source suite and actual four-case tmux supervisor self-test;
   bind exact sources/config/inputs; fresh host/process/GPU/model-file/disk
   projection audit. Commit and reverse-verify all A–D evidence and its
   receipt. No target model activity in A–D.
4. Gate E exactly once: load exact Qwen3-8B weights and construct/wrap the
   frozen eight-rank FSDP tree only. No tokenizer/data, forward/backward,
   generation, optimizer, teacher/critic, or endpoint. Require all 8 ranks to
   exit and >=6 GiB free on each GPU after wrapping. Commit/reverse-verify its
   evidence and receipt. Gate E preflight must reject missing A–D receipt.
5. Only after Gate E closeout/reverse verification, seal and install the new
   Protocol196 single-use SFT+endpoint authorization. Commit and reverse-verify
   the exact authorization/binding and receipt; the model-free training
   preflight rejects any absent or mismatched receipt. Fresh host audit, READY
   attest, then one SFT claim/dispatch. No resume/retry/alternate output root.
6. Train exact fresh Qwen3-8B, seed17, selected19, 3 epochs, 15 updates, 57
   presentations, 48,087 action-label-token presentations. Final-only U15.
   Verify all ranks, finite ordered update ledger, exports, and tensor/config
   hashes. No training generation, teacher, critic, or endpoint calls.
7. Validate/compatibly copy the final U15 artifact without changing tensors.
   Seal the fixed endpoint preflight, then launch one 40-key endpoint claim.
   Endpoint optimizer/teacher/critic counters stay zero. Preserve raw rows;
   do not turn infrastructure failure into reward zero or retry a key.
8. Build the paired BASE/SFT result package from canonical rows; reverse-check
   GitHub and server bytes/hashes. Stop only after the result package is sealed,
   or report a terminal hard blocker with consumed-claim state and counters.

## Scientific contract — do not alter

- Exact Qwen3-8B fresh initialization; no old attempt weights.
- Frozen selected19 manifest/JSONL, text-reconstructed serializer, action-only
  targets, no resampling, packing, truncation, or reward-based selection.
- Seed17; 3 epochs; 19 examples; 57 presentations; 16,029 action-label tokens
  per epoch; 48,087 presentations total.
- Effective batch4; exactly 5 updates per epoch / 15 total.
- AdamW, constant LR `1e-6`, betas `(0.9,0.999)`, epsilon `1e-8`, weight decay
  0, max grad norm 1; FP32 parameters/optimizer state, BF16 compute/reduce.
- Eight-rank FULL_SHARD, CPU parameter offload, `use_orig_params`,
  non-reentrant gradient checkpointing, FlashAttention2,
  `expandable_segments:True`, compiled pinned RMSNorm; Qwen3Attention and
  Qwen3MLP FSDP units. Keep exact four real row slots and four zero-loss pads;
  preserve the final short-batch pads and global active-token mean.
- Do not change optimizer, learning rate, examples, epochs, updates, loss,
  precision, model, runtime, endpoint keys, seeds, verifier, or checkpoint
  selection. Protocol196 namespace aliases must call the same qualified P194
  loader/wrap implementation, not a new numerical implementation.
- Endpoint is the frozen 20-task × 2-slot = 40-key N20 manifest, same interface
  and same BASE 22/40 evidence. Two slots per task are paired observations,
  not 40 independent tasks.

## One-shot and safety boundaries

Production roots are unique and must be absent before their first use:

- `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol196_20261007`
- `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol196_selected19_seed17_3epoch`
- `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol196_u15_seed17_eval40`

No cleanup to satisfy space. Before each claim, finish every fallible path,
hash, import, command, environment, output-absence, host, GPU, and disk check;
fsync a READY record. Claim is exclusive and final: after it exists, reconcile
the claim/submission/child evidence; never blindly redispatch. Failure after a
production claim is terminal for that phase and does not authorize a new
attempt. Do not stop shared processes or infer ownership from PID alone.

Use only `lh4090-node031`, pinned Python
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, and model
`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`. Require a fresh
`free - reservation >= 1,100,000,000,000` byte guard using the frozen 50 GB
reservation; no cleanup or reduced estimate to pass. Preserve P193/P194 claims
and hashes, including P194 Gate E claim
`d77643955976664ffe7c290ac423113e12752af61cd0d842ffb143b27c3d3b32` and
attestation
`802713c774f8945f9bd62400cc209b32103ed7f6b13643fa99164e7e9a4b2f5a`.

If the endpoint or aggregation code fails after model activity, preserve the
raw evidence. Only a strictly offline repair from complete unchanged 40-key
rows is allowed; never infer missing outcomes. Report infrastructure failures
separately from verifier failures.

## Terminal status

Before execution, status is `Protocol196 qualification in progress`; all model
counters are expected zero. Do not claim a result until the canonical training,
export, endpoint, paired analysis, and reverse-verified result seal exist.

Normal completion is `R3_SELECTED19_U15_AND_PAIRED40_SEALED`, then STOP. Report
SFT `x/40`, BASE `22/40`, percentage-point difference, paired/task counts,
training diagnostics, all hashes, exact commits, costs, and limitations. State
single-seed/N20/in-pool/preliminary; no significance or generalization claim.
Do not start another seed, R4, credit experiments, blind, Terminal-Bench, or
cleanup.

## Latest addendum — Protocol197 delegated review authorization

Protocol196 Gate E consumed its claim and stopped before model loading. It is
retired, not eligible for retry. Follow `docs/197_R3_ENVIRONMENT_CONTRACT_RECOVERY.md`
for an independent narrowly scoped recovery approved under the user's delegated
review authority. The eight-worker diagnostic audit is complete, but Protocol197
implementation and production qualification are NOT yet PASS. Fix the environment
contract, execute the full real-launch-chain model-free qualification, reseal and
reverse-verify before issuing any executable authorization. Then advance through
the scoped one-shot gates automatically; do not request routine approval again.
Preserve all prior claims and scientific inputs. New post-claim failure is terminal.
