# Protocol194 — R3 selected19 SFT 8-rank memory recovery

Status: **independent recovery qualification in progress; no Protocol194
authorization/claim or production run exists.** Protocol193 is closed after its
consumed one-shot claim and may not be retried, resumed, or evaluated. This is
a separate execution identity for the same bounded two-week R3 diagnostic.

## Research-line objective and fixed science

Ask whether the already frozen selected19 text-reconstructed action
demonstrations provide usable supervision to the exact Qwen3-8B under the
bounded N20 SFT path, paired against the already sealed BASE result on the
identical 40 endpoint keys. This is single-seed, in-pool, preliminary evidence;
it is not a credit-method comparison, held-out generalization, causal proof,
significance test, or model capability claim.

All scientific fields remain byte-identical to Protocol193: the selected19
manifest/JSONL and token IDs; exact fresh Qwen3-8B; seed17; 3 epochs, 19
examples, 57 presentations, 48,087 action-label presentations; effective
global batch4; 15 AdamW updates at constant LR `1e-6`; betas `(0.9, 0.999)`,
epsilon `1e-8`, zero weight decay, max grad norm1; FP32 parameter/optimizer
state; BF16 compute/reduce; FULL_SHARD and CPU parameter offload; non-reentrant
gradient checkpointing; FlashAttention2, `expandable_segments:True`, compiled
RMSNorm; action-only globally normalized causal loss; no packing/truncation;
final-only U15. The same frozen 40-key endpoint and BASE 22/40 remain fixed.

The Protocol193 source, claim, run root, and failure evidence are immutable.
Protocol194 gets disjoint source/status/training/endpoint roots, its own source
binding and one-shot training claim, and never imports or resumes Protocol193
state.

## Evidence-based runtime repair

Protocol193 failed when FSDP requested a 370 MiB allocation to unshard a whole
Qwen3 decoder layer while only 314.56 MiB was free. Exact pinned-runtime
meta-sizing measured one layer at 368.016 MiB BF16; attention and MLP children
are 80 and 288 MiB. The first rank-1 example is 3,903 tokens. See
[`R3_PROTOCOL193_FSDP_OOM_ATTRIBUTION_20261007.md`](R3_PROTOCOL193_FSDP_OOM_ATTRIBUTION_20261007.md)
and its machine-readable meta-sizing evidence.

Protocol194 changes only execution topology to provide memory margin:

1. Use all **8** available RTX4090s, while preserving effective global batch
   **4**. The existing deterministic four-slot batch remains unchanged and is
   mapped to ranks0–3 in the same order; ranks4–7 receive explicit zero-loss
   padding slots. Existing final-batch padding is preserved. The loss remains
   `local_sum * world_size / global_active_action_tokens`; under FSDP's
   world-size mean reduction, this equals the exact same global active-token
   mean. No extra real row, exposure, update, or gradient contribution is
   added.
2. Keep FULL_SHARD, CPU offload, `use_orig_params`, mixed precision, and all
   numerical settings unchanged. Wrap the natural `Qwen3Attention` and
   `Qwen3MLP` submodules as FSDP units instead of gathering each complete
   `Qwen3DecoderLayer` in one 370 MiB unit. The model graph, parameters, loss,
   and optimizer remain unchanged; this is a sharding/gather-boundary change.

These changes may affect floating-point reduction order and wall time. Record
the 8-rank runtime profile and do not call it byte-identical execution. Since
Protocol193 completed no optimizer step, there is no partially trained state
or prior learning outcome to combine with this run.

## Required gates before the one training claim

### Gate A — model-free row and gradient equivalence

- The frozen 19-example epoch plan still produces 5 updates/epoch, exactly 15
  total; each example is presented exactly 3 times, exactly 57 presentations.
- Every scheduled four-slot row tuple is preserved byte-for-byte in ranks0–3;
  ranks4–7 are `None` zero-loss pads. The final short batch retains its
  original `None` slots.
- Executable synthetic token-loss/gradient/update comparison proves the
  eight-rank padded reduction equals the original four-row global active-token
  mean within a fixed strict tolerance.
- No model weights, model forward, generation, endpoint, or production
  optimizer activity.

### Gate B — pinned eight-worker CPU/Gloo true-path rehearsal

Run the candidate batch-expansion and global-token scaling path with exactly
8 CPU/Gloo processes. Verify rank mappings, per-rank active-token counts,
reduced gradient and one synthetic optimizer update against a single-process
reference. Stop before tokenizer or Qwen weight loading. Require no CUDA
initialization and zero target-model/generation/update/endpoint counters.

### Gate C — exact Qwen meta-device FSDP wrap sizing

Using the pinned Python/Transformers version, construct the exact Qwen3-8B
architecture from the frozen config on the meta device only. Exercise the
candidate attention/MLP class-selection logic and record all wrapped unit
counts/sizes plus root-owned parameters. Confirm the largest attention/MLP
BF16 gather unit and residual root parameters are within the predeclared memory
budget. No checkpoint weight reads or CUDA initialization.

### Gate D — exact-source and configuration qualification

- Candidate source suite, compilation, and regression tests PASS.
- The pinned-runtime test attestation records the exact tested Git commit,
  complete source-path/hash inventory, test count, return code, and SHA256 of
  the captured verbose test output. The qualification verifier checks the
  tested commit is an ancestor and re-reads every bound Git blob.
- Only the allowlisted Protocol194 operational files differ from the frozen
  base; exact source hashes are sealed and reverse-verified on
  `research/r3-text-reconstructed-prep` (never update `main`).
- Scientific fields listed above compare exactly to Protocol193. Only the
  process count/visible-device set, padded rank mapping, FSDP wrap-unit classes,
  and their evidence/binding identity are operational changes.
- Runtime is the pinned Python3.12.14 / Torch2.7.0+cu128 /
  Transformers4.53.0 bundle. Model/data/BASE/endpoint hashes are unchanged.

### Gate E — exact-model load-only FSDP memory preflight

After Gates A–D and a fresh idle-host audit, execute the exact shared model
construction/FSDP-wrap helper once on 8 ranks. This preflight loads the exact
Qwen3-8B weights but performs no input forward, tokenizer/dataset iteration,
generation, optimizer construction/step, endpoint, critic, or teacher action.
After the one-shot claim is durably created and before any rank loads weights,
rank 0 re-hashes every file in the frozen model inventory and broadcasts the
canonical inventory digest to all ranks; every rank must attest that exact
digest. The Gate E output also records the hashes of the meta-audit script,
wrap helper, and all qualified execution sources.
Persist per-rank allocated/reserved/device-free bytes, FSDP unit inventory,
and model/config/source hashes; then exit and verify all eight GPUs return to
idle. Require at least **6 GiB device-free per GPU after wrapping**. This
conservative margin covers the 2.4 GiB-class outer embedding/head unit, the
largest decoder submodule gather, the frozen 5,269-token activation budget,
and additional allocator/runtime headroom. If any rank misses this threshold,
stop before training authorization; do not weaken the threshold or change the
science to make it pass.

Recheck exact disk reservation/1.1 TB guard, process state, GPU state, absent
Protocol194 output roots, immutable Protocol193 evidence, and all hashes after
the load-only preflight.

## One-shot execution boundary

Only after Gates A–E and reverse verification may this independent protocol
create one fresh Protocol194 training authorization/claim and launch one
15-update, four-real-row-per-update SFT. Require exactly 15 ordered finite
updates, 57 data-example presentations, 48,087 active action-label
presentations, final-only U15 export, matching 8-rank attestations, and
model-free loadability. After a valid U15 seal, evaluate once on the original
frozen 40 endpoint identities, then seal the paired result.

After the training claim, any failure is terminal: preserve all evidence and
do not retry, resume, reuse Protocol193 output, choose an intermediate
checkpoint, or create another Protocol194 claim. The endpoint remains NOT
AVAILABLE unless 40 canonical rows are sealed. Do not start R4, additional
seeds, blind, Terminal-Bench, another method, or cleanup.
