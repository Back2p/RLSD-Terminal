# Task84-R2a — independent Action-region evidence

Date: 2026-10-17  
Scope: the narrowly authorized repair of the R2 G1 Action-region false-positive.  
Disposition: candidate repair complete; **stop for Supervisor review**. No GPU or model authorization was created or used.

## Finding and repair

R2's G1 evidence was circular in two places. The candidate generator rewrote
`token_regions[i]` to `action` when `loss_mask[i]` was one, and it derived each
turn's `action_start/action_end` from contiguous spans in that same mask. The
downstream gate then used those labels/spans to certify the mask.

R2a removes both dependencies:

1. `qwen3_message_char_regions()` now labels message prefixes and template
delimiters as `template`, assistant generation spans from the frozen Qwen3
message template as `action`, and non-assistant body spans as `observation` or
`context` using the recorded observation-message indices. The pinned template's
assistant generation span includes `<|im_end|>`; the following newline remains
template text.
2. `SkyRLGymGenerator._task84_finalize_trace()` accepts those labels only after
the local template mirror exactly matches `tokenizer.apply_chat_template()`.
It then maps tokenizer offsets to the character regions. Missing offsets,
ambiguous/unmapped tokens, token-count mismatch, absent/non-contiguous action
regions, or sampled-action-ID mismatch remain explicit error/UNKNOWN/FAIL
evidence; they cannot produce a PASS span.
3. Each turn's action span is derived from mapped `action` tokens belonging to
that turn's assistant-message index, not from `loss_mask`. Sampled token IDs
are compared against that independently derived response slice.
4. `loss_mask` is used only downstream as the object being checked against the
independent action spans/regions.
5. G1 now requires all of the following: `turn_span_mapping_valid is True`,
`template_mirror_exact is True`,
`rendered_token_ids_equal_training_response is True`, no mapping error, and
`independent_region_mapping_status == "PASS"`. The worker passes these exact
attestations into the pre-optimizer token gate. Missing metadata is fail-closed.

## Files changed relative to R2

Candidate source (4):

- `candidate/skyrl_train/generators/skyrl_gym_generator.py`
- `candidate/skyrl_train/task84_diagnostics.py`
- `candidate/skyrl_train/trainer.py`
- `candidate/skyrl_train/workers/worker.py`

Tests (2):

- `tests/test_task84_diagnostics.py`
- `tests/test_task84_runtime_wiring.py`

No GRPO objective, optimizer, probability/logprob calculation, sampling,
distributed/FSDP collective, weight-sync, model, task, seed, or training-budget
logic changed. The only additional runtime consequence is fail-closed
diagnostic gating when the independent evidence is unavailable or inconsistent.

## Verification

- Full R2 + R2a CPU/model-free suite: **64/64 PASS**; all 61 R2 test cases remain,
  with three R2a tests added.
- Candidate syntax: **15/15 Python files compile**.
- The negative test calls the actual candidate
  `SkyRLGymGenerator._task84_finalize_trace` method. It supplies matching
  sampled/response IDs and an all-one loss mask while forcing a template
  mismatch; region labels remain unmapped, mapping status is `FAIL`, and the
  real G1 helper returns `pass == false`.
- A separate actual-method negative test makes tokenizer offsets unavailable;
  the trace remains `UNKNOWN`, has no action span, and G1 fails.
- A positive mapping test sets the loss mask to all zeros and still recovers
  the assistant action region/span from template offsets, demonstrating the
  mask does not define the region.

## SHA256 of changed candidate files

| File | SHA256 |
|---|---|
| `candidate/skyrl_train/generators/skyrl_gym_generator.py` | `d4cd961a25834a370db4ad10a95c7c7d5c30f8579d62f59c20e40c325d5ea829` |
| `candidate/skyrl_train/task84_diagnostics.py` | `0eefa90b1c6124346278fa15aed587beff864366a3c0754bacd69435462a665a` |
| `candidate/skyrl_train/trainer.py` | `f654a76e2fe92cd9fea6b87c71b5c0c2d5feda4af2a5ea093f1a4b7a222eefd3` |
| `candidate/skyrl_train/workers/worker.py` | `eba411c9f2039f622f3f7fa6927e5edc4f5db2c75826451ff948ebe6fb3b6b78` |
| `tests/test_task84_diagnostics.py` | `8122107599629ff1f78ee5e01bdcf1a225c403d112576f4b61fd8805f6453913` |
| `tests/test_task84_runtime_wiring.py` | `e268e43a0a49962bcf5c6b564c68589359a5517deb125236c66799e5c37a387c` |

## Evidence boundary / remaining UNKNOWN

All tests use CPU fixtures and character-level fake offsets; they establish the
candidate method's control/data flow only. The actual Qwen3 tokenizer's offset
behavior for special tokens, production template identity, completeness of
real response offsets, and whether real sampled action IDs align with the
independent assistant span remain **UNKNOWN until a separately authorized real
runtime check**. If offsets are zero-length, incomplete, ambiguous, or otherwise
unavailable in production, this implementation intentionally blocks G1 rather
than inferring regions from the loss mask.

Activity counts for R2a: model calls 0; generation/rollouts 0; optimizer
updates 0; critic calls 0; teacher forwards 0; evaluations 0. No server/GPU
command, training, cleanup, commit, or new authorization was performed.
