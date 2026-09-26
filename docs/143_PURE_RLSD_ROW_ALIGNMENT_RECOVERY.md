# Monday N=36 Pilot — PURE_RLSD Row-Alignment Recovery

Date: 2026-09-26

Status: AUTHORIZED ENGINEERING REPAIR BEFORE A SINGLE FRESH PURE_RLSD RETRY

## 0. Failure classification

The latest fresh PURE_RLSD DEV4 gate:

- completed 16/16 rollouts;
- did not complete a valid teacher-forward attestation;
- did not complete an optimizer update;
- did not call the Hindsight critic;
- failed in the pre-optimizer common-worker identity guard with:

`teacher tensor batch does not align with target identity rows`

This is classified as:

`RLSD_BATCH_ROW_ALIGNMENT_BLOCKED`

It is NOT evidence of a token-value mismatch.

Do not claim:

- teacher target token values mismatched;
- teacher tensor target values mismatched;
- student response tensor values mismatched.

The guard failed before those comparisons.

The failed attempt remains engineering evidence only.

---

## 1. Likely transport boundary

Pinned SkyRL dispatch semantics are:

`TrainingInputBatch -> MeshDispatch -> TensorBatch.chunk -> worker -> BatchIterator -> TensorBatch.chunk -> Experience`

With the frozen Monday common-worker runtime:

- global gate batch = 16;
- policy world size = 4;
- sequence parallel size = 2;
- therefore DP size = 2;
- expected MeshDispatch shard rows = 8;
- micro train batch per GPU = 1;
- expected worker microbatch rows = 1.

For RLSD row-aligned fields, the required cardinality chain is therefore:

`16 -> 8 -> 1`

for at least:

- tensor batch dimension;
- `teacher_sequences`;
- `teacher_attention_mask`;
- `turn_metadata`;
- `teacher_target_response_ids`;
- when present, `turn_credit_records`;
- when present, `turn_credit_values`;
- any other explicitly per-sample metadata required by the method.

Pinned upstream SkyRL copies metadata unchanged in its native
`TensorBatch.chunk()`. The project Monday patch already contains a metadata
chunking amendment, but active-runtime application must now be proven rather
than assumed.

---

## 2. Authorized repair scope

Authorize ONLY row-aligned metadata propagation across existing batch/shard/
microbatch boundaries.

The repair may:

1. ensure the committed Monday `TensorBatch.chunk()` metadata-slicing patch is
   actually applied to the active pinned SkyRL runtime; or
2. implement an equivalent project-owned runtime overlay with identical
   semantics.

The repair MUST NOT:

- disable or weaken `_verify_worker_teacher_student_identity`;
- bypass row-count checks;
- fabricate/duplicate/drop target rows merely to satisfy shape checks;
- infer target token IDs from teacher tensors after dispatch;
- silently select the first N metadata rows;
- change sampled response IDs;
- change teacher construction/guidelines;
- change model, task set, H8, seed, optimizer, credit coefficients, rollout
  budget, SP2, TP4, or microbatch size;
- reuse the failed attempt's rollouts or weights.

---

## 3. Exact row-alignment semantics

At every `TensorBatch.chunk(start:end)` boundary:

- all tensor fields continue to slice exactly as pinned SkyRL already does;
- metadata that is explicitly row-aligned to the parent batch must slice using
  the exact same `start:end`;
- scalar/run-level metadata remains unchanged.

At minimum, explicitly test these row-aligned metadata fields:

- `uids`
- `turn_metadata`
- `teacher_target_response_ids`
- `turn_credit_records` when present
- `turn_credit_values` when present

Do not rely only on the heuristic "list length happens to equal batch size"
without tests proving the actual Monday keys and two-stage dispatch behavior.

If the implementation retains the existing generic
`len(list) == batch_size` slicing rule, add explicit tests covering every
Monday row-aligned key above and verify scalar/list run metadata not intended as
row data is not corrupted.

---

## 4. Mandatory model-free proof before GPU retry

Before any new PURE_RLSD model call, build a deterministic synthetic Monday
batch of 16 distinguishable rows.

Run the exact active-runtime chunk path and prove:

### Stage 1 — Mesh/DP-equivalent chunk

- input tensor rows = 16;
- input target metadata rows = 16;
- chunk size = 8;
- shard0 tensor row identities = rows 0..7;
- shard0 metadata identities = rows 0..7;
- shard1 tensor row identities = rows 8..15;
- shard1 metadata identities = rows 8..15.

### Stage 2 — worker microbatch chunk

For each 8-row shard, chunk at size 1 and prove for all eight microbatches:

- `teacher_sequences.shape[0] == 1`;
- student `sequences.shape[0] == 1`;
- `len(turn_metadata) == 1`;
- `len(teacher_target_response_ids) == 1`;
- task/rollout/sample identity is exactly the same row across tensor and
  metadata.

Repeat with `turn_credit_records` and `turn_credit_values` populated to
protect HINDSIGHT_RLSD before it is started.

Also test an intentional permutation/misalignment and require fail-closed
behavior.

Required preflight status:

`MONDAY_ROW_ALIGNMENT_16_TO_8_TO_1_PREFLIGHT_PASS`

---

## 5. Active-runtime identity proof

Before the GPU retry record:

- authoritative repo commit;
- active pinned SkyRL commit
  `fc591709e31e215c0147db748cb03208bb1c9e8b`;
- SHA256 of active runtime `training_batch.py`;
- SHA256 of active runtime `worker_utils.py`;
- SHA256 of authoritative Monday adapter;
- exact diff/overlay responsible for metadata slicing.

Reverse-verify committed evidence.

Do not merely verify the patch file in the project repo; verify the code the
Ray workers will actually import.

---

## 6. One authorized fresh PURE_RLSD retry

After Sections 4–5 PASS, authorize exactly ONE fresh PURE_RLSD DEV4 gate retry.

Requirements:

- exact Qwen3-8B reinitialization;
- same frozen DEV4;
- same frozen teacher guidelines;
- same SP2 / TP4 common-worker runtime profile;
- H8;
- 16 completely fresh rollouts;
- no reuse of prior rollout artifacts;
- no reuse of failed-attempt updated state;
- one optimizer update target.

The identity guard remains BEFORE parent training/teacher loss execution.

For every actual worker microbatch require:

- tensor row count == target metadata row count == turn metadata row count;
- metadata target IDs == sampled response IDs;
- actual teacher tensor target IDs == sampled response IDs;
- actual student tensor response IDs == sampled response IDs.

Persist the three identity attestations before continuing.

---

## 7. PURE_RLSD gate PASS conditions

The fresh retry passes only if ALL hold:

- 16/16 fresh rollout completion;
- row alignment proof occurs on every RLSD policy microbatch;
- metadata token identity PASS;
- teacher tensor target identity PASS;
- student tensor response identity PASS;
- no oracle leakage;
- teacher forward actually executes;
- critic calls = 0;
- finite teacher/student log-probs;
- nontrivial finite RLSD token reweighting > 0;
- observation/non-action actor-credit positions remain zero;
- finite policy loss;
- exactly one completed optimizer update;
- returned identity attestations are present and equal to 1.

`global_step=1` alone is never optimizer-update evidence.

If PASS:

`PURE_RLSD_METHOD_GATE_PASS`

then continue HINDSIGHT and HINDSIGHT_RLSD without Supervisor round-trip.

---

## 8. Stop conditions

If the fresh authorized retry fails again because row counts are misaligned:

`PURE_RLSD_ROW_ALIGNMENT_RETRY_EXHAUSTED`

STOP and preserve exact cardinalities at:

- global TrainingInputBatch;
- each DP shard;
- each worker microbatch;
- Experience.

If row counts align but token values genuinely differ:

`PURE_RLSD_TRUE_TOKEN_IDENTITY_BLOCKED`

STOP and preserve exact per-row token diffs.

Do not weaken the check in either case.

If the retry fails for unrelated infrastructure before a model request, treat
that separately under existing infra-retry rules; do not conflate it with this
scientific/mechanism retry authorization.

---

## 9. GRPO status after this repair

A row-metadata transport repair does not change GRPO policy loss math.

If the already-completed fresh GRPO common-worker gate is otherwise PASS, do
not spend deadline time rerunning GRPO solely because of this metadata-only
repair.

Instead require model-free GRPO regression proving:

- common-worker tensor shapes unchanged;
- no teacher fields consumed;
- no critic fields consumed;
- optimizer/scientific config unchanged.

If the repair touches tensors, ordering, response masks, advantages, or policy
loss rather than metadata transport only, GRPO must be rerun before continuing.

---

## 10. After PURE_RLSD PASS

Proceed immediately:

1. HINDSIGHT method gate;
2. HINDSIGHT_RLSD method gate with the same 16->8->1 row-alignment proof;
3. record `MONDAY_PILOT_METHOD_GATE_PASS`;
4. seed17 N=36 four-method controlled training;
5. DEV6 evaluation and Monday result pack.

No Batch-3, blind evaluation, or method-specific runtime divergence.
