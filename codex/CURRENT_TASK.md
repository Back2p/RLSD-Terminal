# CURRENT TASK — Close Protocol195 dispatch candidate; STOP before any model load

**Research-line check:** continue the bounded R3 selected19 text-reconstructed
supervision diagnostic only. The question remains whether the frozen
demonstrations support one fixed Qwen3-8B seed17 SFT against the same-interface
BASE. Any eventual finding is single-seed, in-pool, preliminary; the current
engineering stop is not a learning result.

## Protocol195 candidate closeout — PASS / STOP

Protocol194 remains permanently **CLOSED / HARD STOP at Gate E**. Preserve its
consumed claim and all evidence exactly; do not edit or retry that claim, resume,
load model weights, create a training authorization, or start SFT. The separate
Protocol195 candidate repair and model-free qualification are complete below.

The source audit identified two independent Gate E dispatch defects: the shared
supervisor rejected the exact non-retryable Protocol194 Gate E claim status
before writing the submission marker, and both the executor and its child
validator used `load-only-child` although the executor parser accepts only
`gate-e-load-only-child`. The candidate repair must keep generic one-shot claim
semantics unchanged, admit only the exact Gate E claim shape, and derive the
producer and validator argv from one helper. Self-test sessions must remain in
the approved Protocol194 namespace.

The model-free candidate in
[`docs/195_PROTOCOL194_GATE_E_DISPATCH_REPAIR_CANDIDATE.md`](../docs/195_PROTOCOL194_GATE_E_DISPATCH_REPAIR_CANDIDATE.md)
passed on `lh4090-node031`: pinned-Python compile PASS; the complete selected
Protocol194 model-free suite **37/37 PASS**; executor CLI validated the exact
Gate E claim before an intercepted first Torch import; the real supervisor
dispatch/`run-claimed-job` CLI chain passed with fake tmux and a harmless child;
the four-case real tmux supervisor self-test passed. Exact source hashes,
Protocol194 preservation hashes, and zero model-activity counters are recorded
in
[`model_free_test_attestation.json`](../docs/evidence/r3_text_reconstructed_20261002/status/protocol195_candidate_20261007/model_free_test_attestation.json).

**STOP.** A candidate PASS is not Gate E authorization and does not reopen
Protocol194. Do not run `gate-e-preflight`, create any Gate E claim or training
authorization, load weights, train, or evaluate. Any future model load requires
a distinct reviewed protocol and separate scoped authorization.

**This candidate task is complete.** No follow-on model/runtime action is
authorized. Do not run `gate-e-preflight`, create any Gate E claim or
authorization, load weights, train, or evaluate. Any future model load needs a
distinct reviewed protocol and separate scoped authorization.

## Protocol194 terminal closeout (historical, immutable)

**Protocol194 is CLOSED / HARD STOP at Gate E.** The single authorized
`gate-e-preflight` invocation created its immutable load-only claim, then
stopped in `submit_tmux_supervisor()` before writing a submission marker or
calling tmux. The claim status was
`R3_PROTOCOL194_GATE_E_LOAD_ONLY_CLAIMED`, while the shared supervisor accepts
only `R3_JOB_DISPATCH_CLAIMED`; it raised `job dispatch claim status is not the
required one-shot state`. The claim is consumed for Protocol194: do not edit it,
retry, resume, dispatch again, create a training authorization, or start SFT.

Read-only adjudication found no tmux session, submission marker, dispatch
record, child log, rank attestations, training root, or endpoint root. All eight
RTX4090s were at 0 MiB; the protocol-specific process scan was empty. Model
weight loads, forwards, generation, optimizer updates, critic calls, teacher
forwards, and evaluations all remain **0**. This is an engineering hard stop,
not a training result; the research question remains unresolved and the
endpoint is **NOT AVAILABLE**, never 0/40. Gate E evidence and exact hashes are
recorded in
[`docs/R3_PROTOCOL194_GATE_E_DISPATCH_HARD_STOP_20261007.md`](../docs/R3_PROTOCOL194_GATE_E_DISPATCH_HARD_STOP_20261007.md)
and `docs/evidence/r3_text_reconstructed_20261002/status/protocol194_20261007/gate_e_model_load_only/`.

At P194 closeout the original isolated server checkout was at
`0ccc87993e65fa12819bad1d3196eaaf4ef40d73` on
`research/r3-text-reconstructed-prep`; it remains clean and unmodified by the
Protocol195 candidate. The separate Protocol195 detached worktree is at
`84e33271cfc2c7fe694251ba2c9699c830877fbe`. Protocol193 and its exact evidence
remain unchanged. Any further Gate E/load attempt requires a distinct protocol
and a separate narrowly scoped authorization. Do not update `main`, do not
touch the dirty Protocol193 checkout, and do not clean up unrelated assets.

## Historical checkpoint — Protocol193 closeout and Protocol194 pre-Gate-E state

The text below records the state before the Gate E invocation and is superseded
by the hard-stop status above.

## Protocol193 closeout

**Protocol193 is CLOSED / HARD STOP.** Its one-shot training claim was consumed.
The four-rank run loaded Qwen3-8B and then hit CUDA OOM during the first training
batch's FSDP parameter unshard, before a completed model forward, loss,
backward, or optimizer step. Preserve the claim, `RUN_STARTED`, logs, rank
attestations, and run root. No retry, resume, alternate root, or endpoint under
Protocol193. The endpoint is **NOT AVAILABLE**, never 0/40. Exact details are in
[`docs/R3_PROTOCOL193_TRAINING_DISPATCH_CLOSEOUT_20261007.md`](../docs/R3_PROTOCOL193_TRAINING_DISPATCH_CLOSEOUT_20261007.md).

Protocol193 failure evidence and closeout are committed and GitHub-reverse-
verified at `4a8ef3a27fcf54709fe3ff5e46d18b811ddf6e18`. The 14 copied server
status files and separate `RUN_STARTED.json` matched their remote SHA256 values.
The CPU-only OOM attribution is recorded in
[`docs/R3_PROTOCOL193_FSDP_OOM_ATTRIBUTION_20261007.md`](../docs/R3_PROTOCOL193_FSDP_OOM_ATTRIBUTION_20261007.md): the 370 MiB request closely matches
the exact 368.016 MiB BF16 Qwen3 decoder-layer FSDP unit; the 3,903-token first
batch may be a pressure cofactor. This is engineering attribution, not an SFT
result or proof of a sole cause.

## Historical Protocol194 pre-Gate-E qualification status (2026-10-07)

The exact-source candidate is committed and GitHub reverse-verified on
`research/r3-text-reconstructed-prep`. The original V1 Gates A-D record at
`24eff571...` is preserved but lacks `base_commit`; V2 fixed that identity and
its pinned Gate D suite passed 32/32, but a read-only qualification-verifier
probe then found a second contract mismatch: V2 serializes the five frozen
input hashes under `frozen_input_sha256`, while the verifier incorrectly reads
them as top-level fields. Preserve V1 and V2 unchanged; neither qualifies for
Gate E. The V2 record SHA256 is
`7a7db0f656cb1157b42bf3036c6a3551773b370460d0d32910951782256f34cd`, committed
with its Gate D attestation and log at `810ef78c5e4ad8cad351e792bb5c93f35f0db1b2`.
The append-only V3 repair aligns verifier and serializer to the nested frozen
input schema and adds an executable schema regression. Pinned Gate D V3 passed
33/33 tests and compiled all 17 frozen paths. The source qualification V3 SHA256
is `c5ed027da68f0134067b6a17d09dd7d83c15ba3deb1fdf6120059e660ddc60bc`; the
Gate D attestation SHA256 is
`3d03346ea4a2154aa3d0e8d7e5abf6e4da6a328af71b4c82980eee099525af3d` and raw
test-output SHA256 is
`92bb511ed3e0094cf5b2f29b152d0b5191b45bff1876571e3f6305ce7cb34402`. V3
records 12/12 model files hashed and all model/runtime activity counters zero.
The exact verifier passed on the server with no Torch/Ray/Transformers/vLLM
imports; its fresh host audit reported 8 GPUs idle and projected disk
`1,263,123,389,440` bytes versus the `1,100,000,000,000` guard, no related R3
processes, and the training root absent. The three V3 evidence blobs were
committed and GitHub-reverse-verified at
`f577da38feea8e31a3e32cfcd2f47f95541f3ff6`. The P193 checkout and all P193
evidence remain immutable.

There is still no Protocol194 Gate E claim, training authorization, training
claim, run root, or endpoint root. No model weights have been loaded. V3 is
sealed and reverse-verified. Fast-forward the exact closeout to the isolated
server checkout, then run a fresh read-only host/process/GPU/disk and
absent-output audit, including P193 preservation checks. Only if those gates
remain clear, invoke `gate-e-preflight` once. Gate E alone may load exact Qwen3-8B weights on
eight ranks; rank 0 must re-hash the full model inventory after the one-shot
claim and broadcast the matching digest before any rank loads. Require at least
6 GiB free on every GPU after wrapping. A failed Gate E is terminal for this
protocol and must not produce a training claim. After a successful Gate E,
seal and GitHub-reverse-verify its evidence before the single 15-update
Protocol194 run; no retry after its claim.

### Protocol194 pre-claim qualification correction

The first `gate-e-preflight` invocation on 2026-10-07 exited before creating
`status_protocol194_20261007/`, a Gate E claim, or dispatch. The verifier
required `base_commit` in the source-qualification record, but the serializer
had omitted that field. No weights, CUDA model load, forward, generation,
optimizer, critic, teacher, or evaluation ran; the Gate E claim/root and all
training/endpoint roots remain absent. Preserve the original source-qualification
record and both pre-claim failure records. The second read-only probe failed
before host/GPU checks or claim creation because the V2 nested-input schema did
not match the verifier's flat-key lookup. V3 keeps the qualification record
versioned, aligns the checker with the existing nested schema, and tests both
the valid nested structure and rejection of flattened/incomplete values. V3
passes these checks and is reverse-verified; preserve both earlier V1/V2
fail-closed records. Repeat the fresh host audit immediately before the single
actual Gate E load-and-wrap dispatch. No training authorization is permitted
before Gate E succeeds and its evidence is sealed/reverse-verified.

Use only the isolated server checkout
`/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/protocol194_candidate_20261007/checkout`;
never modify the dirty Protocol193 checkout or shared source repository. The
committed V1/V2 source qualification records are present in that checkout and
must remain unchanged. Use only the exact V3 record. Complete the fresh live
audit before the one-shot Gate E; do not create
training authorization before Gate E and its evidence are successfully sealed
and reverse-verified. Only Gates A-E plus reverse verification permit the
single 15-update Protocol194 run; no retry after its claim.

## Protocol194 design

The execution-only memory recovery is specified in
[`docs/194_R3_SELECTED19_SFT_8RANK_MEMORY_RECOVERY.md`](../docs/194_R3_SELECTED19_SFT_8RANK_MEMORY_RECOVERY.md).
Its candidate keeps all scientific fields fixed, uses all eight GPUs with
effective global batch4 via four real rows plus four zero-loss ranks, and splits
Qwen3 attention/MLP FSDP units. The exact protocol and all hard-stop boundaries
remain in force. Protocol193 source, claim, and run root remain immutable and
must not be reused.

Two-week research-line constraint: finish only the bounded text-reconstructed
supervision learnability diagnostic. Any eventual result is single-seed,
in-pool, preliminary—not held-out generalization, a credit-method comparison,
causal proof, or significance. Do not drift into R4, extra seeds, blind,
Terminal-Bench, or cleanup.

---

# Protocol192 model-free qualification complete

2026-10-07 closeout: pinned-server full R3 suite 112/112 PASS; actual loaded
callback/meta integration 4/4 PASS within 8/8 candidate tests; four-worker
CPU/Gloo rehearsal 4/4 PASS. Exact 12-source map matches the archived attestation.
See `docs/R3_PROTOCOL192_QUALIFICATION_CLOSEOUT_20261007.md`.
No production authorization, training claim, model weight load, forward,
optimizer or endpoint was created by this qualification. Protocol191 stays closed.

Next execution stage requires a distinct production authorization and exact-source
qualification of its enabled path. Protocol192 currently prohibits authorization
creation and must not be silently enabled. Preserve all scientific inputs.
The two-week R3 question is still unresolved until U15 and the same 40-key
BASE/SFT paired endpoint exist. Do not start R4 or additional research arms.

---

# Historical Protocol191 and structural recovery notes

## Latest model-free follow-up (2026-10-06)

The user requested the next bounded structural regression. Completed on the
pinned server: actual Qwen3 meta construction has 145 named RMSNorm modules;
old 73 predicate rejects it. New unwired candidate verifies every name/shape,
with 6/6 unit tests and two real-meta mutation negatives PASS. No weights,
forward, CUDA initialization, optimizer or endpoint. See
`docs/R3_QWEN3_STRUCTURE_CANDIDATE_20261006.md` and its probe evidence.
Protocol191 source/claims remain untouched. No new authorization exists.
Next: qualify the candidate in a separate recovery execution path, including
exact marker/rank checks and pre-forward dtype/FSDP assertions; only then seal
an independently reviewed execution identity. Do not rerun Protocol191.

**CLOSED / HARD STOP (2026-10-06):** the sole Protocol191 training dispatch
loaded weights on four ranks, then exited before forward/backward/optimizer at
the model-load structural guard. The guard hardcodes 73 RMSNorm modules, but
the pinned Qwen3 implementation includes q_norm and k_norm as well as two
decoder norms per layer (36*4+1 = 145 by source inspection). No successful
runtime count attestation was written. Preserve the consumed claim and run
root; no retry/resume/endpoint. See the Protocol191 dispatch closeout.
The R3 supervision question remains unresolved; this is not a learning result.

The user explicitly resumed continuous Goal Mode on 2026-10-06 after requesting
review, planning and execution. Follow [Protocol191](../docs/191_R3_SELECTED19_SFT_AND_PAIRED_ENDPOINT.md).
The existing research goal is unchanged: selected19 direct supervision, one
15-update seed17 SFT, then the same frozen 40-key endpoint and paired BASE
analysis. Protocol190 remains closed and immutable.

Current stage: pinned-server expanded suite passed 98/98; exact-source four-worker
CPU/Gloo rehearsal passed 4/4 through the pre-tokenizer boundary with zero model
loads or updates. Qualification and separate canonical authorization are sealed
under `docs/evidence/r3_text_reconstructed_20261002/status/protocol191_20261006/`.
Commit/reverse-verify, deploy exact bindings, and run fresh production preflight before
exact-source qualification may the separate Protocol191 authorization be
sealed/reverse-verified and used. Preserve scientific inputs and historical
claims. Ordinary pre-claim engineering repairs proceed autonomously. Report
hard scientific/resource gates or a terminal failure after a new production
claim; no silent retry or expansion.

---

# HISTORICAL CLOSEOUT — Protocol190 R3 Selected-19 SFT + Paired Endpoint

Status: **COMPLETE — Protocol190 training claim consumed and hard-stopped before model loading; fail-closed evidence sealed; STOP.** This closeout supersedes the earlier in-progress Protocol190 execution text below. Protocol189 remains complete and immutable; do not alter its checkout/evidence. See [`docs/190_R3_SELECTED19_SFT_AND_PAIRED_ENDPOINT.md`](../docs/190_R3_SELECTED19_SFT_AND_PAIRED_ENDPOINT.md) and the [Protocol190 training dispatch closeout](../docs/evidence/r3_text_reconstructed_20261002/status/protocol190_20261005/training_dispatch_attempt01/closeout.json).

## Protocol190 training dispatch — HARD STOP

The single authorized training claim was created and submitted once on `lh4090-node031`, then the child exited with code 1 after 19.27 seconds. The failure was in `r3_train_sft.require_protocol190_training_dispatch()`: the exact claim hash, job ID, status, and `retry_permitted=false` matched, but the supervisor's durable `tmux_submission_attempted.json` omitted `resume_permitted`; the trainer requires that marker field to be explicitly `false`. This is an engineering evidence-contract mismatch, not a training result.

The guard failed before training data or model/tokenizer weights were loaded. Counters: **0** training examples consumed, model/tokenizer weight loads, generation requests, optimizer updates, critic calls, teacher forwards, endpoint claims, endpoint trajectories, evaluations, checkpoints, or exports. Both Protocol190 training and endpoint run roots are absent. Endpoint status is **NOT AVAILABLE**, never 0/40. The training claim is consumed: **no retry, resume, alternate root, replacement authorization, or endpoint dispatch** under Protocol190. The exact claim, attestation, submission marker, dispatch receipt, child records, supervisor lock, and raw log are preserved alongside the closeout JSON in the evidence directory linked above.

Two-week research-line check: this leaves the selected-19 text-reconstructed supervision diagnostic unresolved. No learning or capability claim follows from this engineering hard stop. After committing this evidence and reverse-verifying the exact GitHub bytes, stop. Any further run requires a separately scoped protocol and authorization; do not drift into TASK04, R4, extra seeds, blind, Terminal-Bench, or cleanup.

Two-week research-line check: finish the bounded R3 supervision diagnostic—frozen selected-19 text demonstrations → one fixed Qwen3-8B seed17 SFT → paired BASE/SFT results on the identical frozen 40-key N20 endpoint. This is single-seed, in-pool, preliminary evidence, not a credit-method comparison, held-out generalization, causal proof, or significance test. Do not drift into TASK04, R4, more data/seeds, blind, Terminal-Bench, or cleanup.

Protocol190 is authorized for exactly one fresh 15-update SFT and, only after its U15 export is validated, one 40-key endpoint. The first preflight failed before a claim because its binding had a malformed training-manifest digest and inconsistent source-map cardinality; preserve that attempt in `preflight_gate_failure_attempt01.json`. The user has authorized a narrow pre-claim engineering repair: use the actual 64-character manifest SHA, make executor and trainer share the canonical ten-entry source map, and add a regression that exercises both real validators. This does not consume either one-shot claim or change scientific inputs. Before creating either claim: finish model-free tests; commit and GitHub-reverse-verify source/protocol/binding/auth bytes on the research branch; deploy exact bytes into the existing isolated server checkout detached at `35cd6df836a0ded088a5f9dc01c8762868f8e60a`; verify frozen data/model/runtime/BASE evidence and prior Protocol187/189 hashes; pass fresh GPU/process/disk checks and one pinned-Python preflight. Never touch the dirty Protocol189 checkout. No cleanup to make space.

Frozen identity: exact Qwen3-8B `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`; selected19 manifest SHA `e3bd0a7db32c46d2454a76b2db9ac5c632efc18edaae4e63e03f52934d3b4336`; training JSONL SHA `ad0f284b5ec5c6a72d49c492a589af3a594bc807701cee81e330f6cc6f707507`; 40-key endpoint manifest SHA `4493012d807081dfb1bcce7d7a8a714634a22739487dcbf0cd37a45a630840d4`; config SHA `45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5`; seed17, 3 epochs, global batch4, 15 updates, LR1e-6, 48,087 action-label presentations, final-only U15. BASE is 22/40 on this same manifest. Preserve consumed Protocol187 attempt05 and all earlier roots/evidence.

Run Protocol190's disjoint paths only. If any preflight, hash, runtime, GPU, disk, or test gate fails, stop before claims. Once the training claim is created, no retry/resume or alternate output root; accept only 15/15 ordered updates and a valid U15 export. Then run the model-free endpoint preflight and consume the endpoint claim once. Seal only 40 unique exact manifest identities; otherwise report endpoint **NOT AVAILABLE**, never 0/40. Preserve failure artifacts. Commit result evidence and reverse-verify GitHub bytes, then STOP. All forbidden branches remain forbidden.

---

# HISTORICAL CLOSEOUT — Protocol189 true-path pre-model rehearsal

Status: **COMPLETE — Protocol189 true-path CPU/Gloo pre-model rehearsal PASS; STOP.** No training or endpoint authorization was created. Protocol187 attempt05 remains permanently closed after its consumed pre-model failure; preserve its run root, single historical `RUN_STARTED.json`, and all failure evidence. Its endpoint remains **NOT AVAILABLE**, not 0/40. Never resume, retry, or relabel that attempt.

Two-week research-line check: the bounded question is whether frozen text-reconstructed N20 demonstrations are learnable under the fixed Qwen3-8B SFT path relative to the same-interface BASE. Any future result is single-seed, in-pool, preliminary—not a credit-method comparison, held-out generalization result, or significance test. Stay on this task; do not drift into TASK04, R4, extra seeds, blind, Terminal-Bench, or cleanup. Do not update or merge `main`.

Protocol188 source repair and its 37/37 pinned-Python suite plus 3/3 four-process CPU/Gloo root-claim regression are preserved in [`docs/188_R3_SHARED_RUN_ROOT_RACE_REPAIR_CANDIDATE.md`](../docs/188_R3_SHARED_RUN_ROOT_RACE_REPAIR_CANDIDATE.md). Protocol189 adds a distinct true-path rehearsal: execute the exact frozen trainer's `train()` function through distributed root claim, then stop immediately before the first `AutoTokenizer.from_pretrained` call. It uses four CPU/Gloo workers, an isolated scratch root under a new status namespace, and no Qwen load or CUDA initialization. See [`docs/189_R3_N20_SFT_PREMODEL_TRUE_PATH_REHEARSAL.md`](../docs/189_R3_N20_SFT_PREMODEL_TRUE_PATH_REHEARSAL.md).

The first Protocol189 live preflight stopped before status-root creation because the immutable Protocol187 sidecar predates the Protocol188 `run_root_claim` source binding. Its bytes/hash remain intact. Protocol189 then created a distinct exact operational binding and process-local adapter with strict equality validation; the four-rank rehearsal passed through the original trainer path to immediately before `AutoTokenizer.from_pretrained`.

Protocol189 source/tests and closeout are on `research/r3-text-reconstructed-prep`, latest commit `93d42a783d7f3c0c5da16ece069dd440802b289e`; exact GitHub reverse-fetch verified all changed source/document/test hashes. Server detached base is `35cd6df836a0ded088a5f9dc01c8762868f8e60a`. Pinned Python compilation passed and the combined model-free suite passed **46/46**; the four-rank pre-model rehearsal passed once. Evidence is under [`docs/evidence/r3_text_reconstructed_20261002/status/protocol189_premodel_20261005/`](../docs/evidence/r3_text_reconstructed_20261002/status/protocol189_premodel_20261005/). Current GitHub `main` remains `ff0b7d9c29677f00e2ee6d634c2b17c5460ed285`; it was not merged or changed.

Protocol189 roots are distinct from the consumed Protocol187 paths: intended training root `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/sft_protocol189_selective_logits_seed17_3epoch` and endpoint root `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/runs/endpoint_sft_protocol189_u15_seed17_eval40` remain absent. The model-free evidence root `/mnt/data/ywj/experiments/r3_text_reconstructed_n20_20261002/status_protocol189_premodel_20261005` now contains the sealed rehearsal only. Nothing was cleaned or overwritten.

**STOP after Protocol189 evidence commit and reverse verification.** This task does not authorize a training claim, a `RUN_STARTED` in a real run root, a model load, generation, optimizer update, endpoint, resume, or retry. Any subsequent SFT run requires a distinct reviewed protocol and separate explicit model-call authorization.

Protocol189 is complete; no further execution is authorized by this task.

Initial read-only `lh4090-node031` snapshot at `2026-10-05T07:05:21Z`: 8×RTX4090 at 0 MiB (one device briefly 2% utilization); `/mnt/data` available `1,313,904,852,992` bytes; no related trainer/evaluator process. A second read-only inspection at `2026-10-05T07:06Z` corrected the old-root inventory: Protocol187 attempt05 contains `RUN_STARTED.json` plus empty `metrics/` and `exports/`; the marker SHA256 remains `3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677`. Its endpoint root is absent, and the Protocol187 data sidecar/preflight remain present. This snapshot is contextual, not a live model-run gate.

Protocol186/attempt04 and attempts01–04 remain preserved. The Protocol187 execution-binding sidecar is not to be rewritten. Protocol178 and all TASK04 historical adjudications below remain closed/historical.

---

# HISTORICAL COMPLETE TASK — Protocol178 Offline Endpoint Adjudication

Status: **COMPLETE — offline adjudication PASS; STOP.** This closeout supersedes the stale Protocol175 “in progress” header below. It does not rewrite the historical Protocol175 status.

Authoritative starting GitHub `main`: `1b70f63df4b4023e146373f9494677371fcbe51c`. Protocol: [`docs/178_TASK04_V5_LR_LOW_ENDPOINT_OFFLINE_ADJUDICATION.md`](../docs/178_TASK04_V5_LR_LOW_ENDPOINT_OFFLINE_ADJUDICATION.md).

Protocol175 remains `TASK04_V5_U10_ENDPOINT_FAIL_CLOSED_PROTOCOL175` because its online verifier counted the evaluator-defined `file_created` header as a trajectory row. Protocol176 did not reach adjudication and left no durable result. No Protocol175/176 artifacts were changed, and no hash erratum was created.

Protocol178 verified all Git-tracked Protocol175 artifact SHA256s against the committed Protocol175 audit, the frozen evaluator SHA256 `f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476`, and the frozen 40-key manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`. The evaluator's source writes the exact `{"event":"file_created"}` marker to `trajectories.jsonl` before canonical rows.

The standard-library-only offline adjudicator and regression suite passed **20/20**. Independent verification: 41 raw trajectory rows = one exact metadata marker + 40 canonical rows; 40/40 unique manifest identities in order; no duplicate/missing/unexpected keys. Independently recomputed aggregates match the immutable summary and event ledger: **18/40 = 45.0%**, 260 model calls in the historical endpoint, 18 parser failures across turns, 0 runtime failures, 0 timeouts, mean 6.5 turns. Assistant output ledger is complete: 261 rows including marker and 260 responses. Protocol175 audit consistency passed.

Accepted scope: **single seed17, N20, in-pool, preliminary**—not held-out/generalization evidence, statistical significance, or proof that LR `5e-7` caused a decline. The 18 parser failures are not paired to the 18 successful trajectories.

New immutable result: [`OFFLINE_ADJUDICATION_PROTOCOL178.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/terminal_closeout_d117fdca487ed2e2/OFFLINE_ADJUDICATION_PROTOCOL178.json), SHA256 `3861e78a2714ae7bdb650574de072dc4a6a55ff1628723cb9f8ea23abaea70eb`. Protocol doc SHA256 `c4b1d67ef4e0a83806175e9a329a252292190f6e0980f81dac65c8c088d98ce1`; adjudicator SHA256 `30a65169a82045285064fe3dd774f8567f7aff4284c05a96690f0be0961832f8`; tests SHA256 `e5a2a49706294ff7de163f72a54cdd507b67017588178d5255b5666089b8e109`.

Protocol178 new model calls, generation, endpoint evaluations, optimizer updates, critic calls, and teacher forwards: **0**. Do not run another evaluation, create a claim, or resume training. After commit/push and exact GitHub reverse verification of these files, stop.

---

# CURRENT TASK — Protocol175 TASK04 V5 LR-LOW U10 Endpoint-Only Final Recovery

Status: IN PROGRESS — pre-claim implementation and model-free qualification.

Authoritative starting GitHub main: `733e1f8908eeb344107e740c2a469f1ec929494a`.
Protocol: [`docs/175_TASK04_V5_LR_LOW_U10_ENDPOINT_ONLY_FINAL_RECOVERY.md`](../docs/175_TASK04_V5_LR_LOW_U10_ENDPOINT_ONLY_FINAL_RECOVERY.md).

The sole objective is one frozen 40-trajectory H8 endpoint evaluation using the existing immutable V5 LR-LOW U10 export. Protocol174 is permanently closed; preserve its claim and fail-closed evidence. Do not retrain, resume, retry, create V6, run LR-HIGH, blind, Terminal-Bench, or cleanup.

Pre-claim Goal Mode permits only engineering/runtime repairs that preserve all frozen scientific inputs. Required order: implement/seal Protocol175 source and tests → GitHub reverse verification → deploy exact bytes → pinned-Python model-free tests → verify existing U10/compatibility/evaluator/manifest/parquet bindings → seal a private exact execution descriptor and redacted public digest → real-command armed-child rehearsal with READY then ABORT and no claim/GO/evaluator/model/CUDA/output → seal and reverse-verify one Protocol175 endpoint-only authorization → install exact auth bytes → fresh GPU/process/disk/output audit → launch armed child with exact descriptor → persist READY_TO_EVALUATE → final audit → exclusive Protocol175 claim followed immediately by one GO byte and `os.execve`.

After claim: any error is FAIL-CLOSED; no repair, retry, resume, second claim, or alternate endpoint root. Seal either SUCCESS (40/40 exact manifest identities and complete verifier/summary) or FAIL-CLOSED evidence to GitHub and stop. Report endpoint score only if canonical evaluation completes; otherwise report NOT AVAILABLE, never 0/40.

Frozen identity: `TASK04_GRPO_LR_LOW_U10`, existing Qwen3-8B U10 compatibility policy, 20 tasks × 2 slots = 40 keys, H8, evaluator SHA256 `f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476`, manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`, and training parquet SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`.

## Protocol175 implementation source seal

Implementation commits: `99411b19ee1fc4016a250990359a5b3560b793fc` (Protocol175 source/tests) and `b47814c370ffc8e504c3b42c5c5f645aad7287ca` (test runner supports both repo and deployed server-runtime layouts). The model-free suite passed **15/15** locally after that path correction, `py_compile` passed for both runtime sources, and `git diff --check` passed. Refreshed source-seal record: [`task04_v5_endpoint_protocol175_source_seal.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/task04_v5_endpoint_protocol175_source_seal.json), raw SHA256 `f76f5fc777dffea615e64af18784fd5c1a30d0572155f003f7aeccc6e9c611a4`; it binds Protocol175 source commit `b47814c370ffc8e504c3b42c5c5f645aad7287ca` and the exact P174 r5 helper/wrapper bytes. The armed child checks descriptor SHA before READY; a post-claim exception drains only the same child and is forced to FAIL-CLOSED.

Fresh remote audit at `lh4090-node031`, `2026-10-01T09:21:18Z`: `/mnt/data` free `1,314,327,568,384` bytes (margin `214,327,568,384` above the `1,100,000,000,000` guard); all 8 RTX4090 GPUs at 0 MiB; no conflicting TASK03/TASK04 process found; Protocol174 endpoint output root and Protocol175 status root were absent. No model, generation, optimizer, critic, teacher, or evaluation activity occurred.

## Server model-free qualification

At `lh4090-node031`, the exact reverse-verified P175 bytes are deployed at the new runtime/status paths. Pinned Python model-free suite: **15/15 PASS**; both runtime files compile. Preserved remote test log raw SHA256 `7dcb1f5cecda2415ecba2a9c65bfb2aea6888d3ce999b9699c59915a4dbe9aa2`.

The launcher sealed the private execution descriptor with SHA256 `a83e8240377118e580bab45d97a0084c94ef1703b15c100015c3dcd6bfb4ba98`; its public redacted metadata record SHA256 is `0af70b7f5642c3d9b87a21f7b19a94d1348623ae01c4edbfa525495db9680404`. The private descriptor remains server-only and is not present in this repository. The real-command READY→ABORT rehearsal passed with child exit 0, no evaluator/GO/claim, endpoint root absent, and zero model/generation/optimizer/critic/teacher/evaluation counters; rehearsal record raw SHA256 `0a6662a667c7fdd019853bb4eeb6817b409988e3595d7b5412283d8a72c54d2d`.

Fresh rehearsal host audit at `lh4090-node031`, `2026-10-01T09:32:56Z`: all 8 RTX4090 at 0 MiB; no conflicting process; `/mnt/data` free `1,314,327,285,760` bytes, guard `1,100,000,000,000`, margin `214,327,285,760`; endpoint root absent.

## Prior-source Protocol175 authorization — preserved, superseded for repaired source

The exact candidate and digest sidecar from source commit `b47814c370ffc8e504c3b42c5c5f645aad7287ca` remain preserved in GitHub and on the server. Candidate raw SHA256 `eb78d4e66ce23e20e2bfa06e35a52f09d56487dbc5a3281998dedbefd625383c`; canonical SHA256 `618f9f2f2b397a4b062d54eab62bac4d80caa58a823f22706274165fc6d5a149`; sidecar raw SHA256 `4696c0369b4fcd37ff842c57e9a18cad8a47041f46a6ef1da1a995e003f5b967`. Exact candidate bytes were installed under the b478 source prefix. This authorization is superseded for the repaired source because source bindings changed; do not overwrite, uninstall, or use it for dispatch. Its descriptor and rehearsal are also preserved.

The repaired source commit is `7f6cf6df0b4c939cb48d50da10f2027b4ce09e6d`, reverse-fetched from GitHub main with exact local/remote file SHA matches. Its versioned source seal is [`task04_v5_endpoint_protocol175_source_seal_7f6cf6df0b4c.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/task04_v5_endpoint_protocol175_source_seal_7f6cf6df0b4c.json), raw SHA256 `09c1e2781ba240785b512161c0bdbb3c245e59d25325d0c4b8779567027802f6`. Local and pinned-remote suites passed **18/18**; both runtime sources compile and the protocol copy matches its canonical document. Remote test log SHA256 is `a8fc859244be1f8314688141e14b21896a55cc1ec678b27649aa52de8163fd86`.

The preclaim block is recorded at [`task04_v5_endpoint_preclaim_auth_canonical_mismatch_20261001T0942Z.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/task04_v5_endpoint_preclaim_auth_canonical_mismatch_20261001T0942Z.json), raw SHA256 `0fdc81aa9b0b06c7954d5d9ab9428c70eeceb215120267dda6f385aaf5b0ef94`. Its fresh read-only host snapshot at `2026-10-01T09:59:06Z` recorded disk free `1,314,327,236,608` bytes, margin `214,327,236,608` above guard, 8/8 GPUs at 0 MiB, no P175 READY/claim/result/endpoint root, and an unrelated `aw_tb_20260901` tmux session left untouched.

The exact repaired source bytes were deployed to the fresh server runtime `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime/v5_endpoint_recovery_protocol175_7f6cf6df0b4c/`; protocol, launcher, armed executor, and test hashes matched the source seal. A second read-only audit at `2026-10-01T10:04:33Z` confirmed the versioned descriptor/public descriptor/rehearsal/new auth/claim namespace/endpoint root were absent, the prior b478 auth installation remained present, disk free was `1,314,327,035,904` bytes (margin `214,327,035,904`), 8/8 GPUs at 0 MiB, and only the same unrelated tmux session was visible.

The new private descriptor is sealed with SHA256 `1c7a7c86852477a55182f91d6cbbb88c544aa200849b2e85833fbb586c82c897`; its public redacted record is [`TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_PUBLIC_7f6cf6df0b4c.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/TASK04_V5_ENDPOINT_EXECUTION_DESCRIPTOR_PROTOCOL175_PUBLIC_7f6cf6df0b4c.json), raw SHA256 `b671e36199350d889110f84b590ac7254537ab4ed01556b518decb6add4fc984`. The exact-command READY→ABORT rehearsal passed; its public attestation is [`REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175_7f6cf6df0b4c.json`](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/v5_endpoint_recovery_protocol175/REAL_COMMAND_ARMED_REHEARSAL_PROTOCOL175_7f6cf6df0b4c.json), SHA256 `52726cfc9ab5ba450fa789899b9543f9954a07649a652d4e09ef7ffdf14d55ba`; claim/GO/evaluator false, all model/evaluation counters zero, endpoint root absent. Its host snapshot at `2026-10-01T10:10:21Z` recorded free disk `1,314,327,007,232` bytes, margin `214,327,007,232`, 8/8 GPUs at 0 MiB, and no conflicting process. Next: commit/reverse-verify descriptor/rehearsal records; then seal and reverse-verify a fresh authorization bound to source `7f6cf6df`, install its exact bytes, and repeat the live pre-dispatch audit. The prior b478 auth is not reusable. No new claim exists.

A fresh Protocol175 auth candidate was sealed from the revised launcher and new descriptor/rehearsal. Candidate raw SHA256 `6d8e8c8fa09f90b5ab1fc8cf1ef0705303feb040c71d2ea33f2a16940f491c98`, canonical SHA256 `d117fdca487ed2e29aa6d3bc0bd2a176c890da83d8fd08cfe401bc4153d45a19`, and digest-sidecar raw SHA256 `36bee6e71e94b08811b042c7bc28b61b73f585ec4cda490e21cdec936af4523b`. It is bound to source commit `7f6cf6df0b4c939cb48d50da10f2027b4ce09e6d`, one endpoint evaluation / 40 canonical trajectories / H8; training, resume, retry, LR-HIGH, blind, Terminal-Bench false; authorization counters all zero. The candidate and sidecar are copied locally but not yet committed/reverse-verified or installed. Next: commit/reverse-verify exact candidate/sidecar and status; install only those exact bytes using `--install-auth` (which exercises the repaired canonical-vs-raw validation path); then perform a fresh dispatch audit. No claim has been created.

## Pre-claim dispatch attempt — blocked, claim not consumed

The first Protocol175 `--dispatch` invocation at approximately `2026-10-01T09:42Z` stopped before writing READY, opening the unique dispatch log, creating a claim, or starting the evaluator: `RuntimeError: Protocol175 authorization canonical SHA mismatch`. Read-only follow-up found READY, claim, result, summary, and trajectory paths all absent; GPUs remained 0 MiB. This was an internal return-value contract bug: `validate_auth()` returned the raw digest where its caller expected the canonical digest. No model, generation, optimizer, critic, teacher, or evaluation activity occurred; the one endpoint claim remains unconsumed.

Authorized pre-claim engineering repair is in progress: return the canonical SHA in the canonical field; version source-seal and public-descriptor paths by source commit so the repair preserves the old descriptor/rehearsal/auth; add executable regressions for canonical-vs-raw digest and versioned artifact selection. Preserve the existing b47814c descriptor, rehearsal, authorization candidate, and installed auth unchanged. A new source commit requires a new descriptor, rehearsal, and authorization candidate, all reverse-verified before any subsequent dispatch. No claim exists.

The repair also co-locates `Protocol175.md` beside each versioned launcher runtime and tests that copy byte-for-byte against the canonical repository document. `P175_RUNTIME` resolves from the launcher file, so the fresh server deployment is isolated by source commit. Versioned source-seal selection requires exactly one record matching deployed bytes. Local Protocol175 model-free suite now passes **18/18**; both runtime files compile, protocol copy `cmp` passes, and `git diff --check` passes. These checks remain preclaim-only; remote reseal/requalification is required before the revised source can authorize anything.

All model/training/evaluation counters must remain zero through authorization and preclaim gates. Stop after GitHub reverse verification of terminal evidence.

---

# Protocol174 endpoint attempt fail-closed — 2026-10-01 08:30 UTC

The single exclusive endpoint claim was consumed at `2026-10-01T08:30:09Z`; the launcher then exited 2 before opening the dispatch log or invoking TASK03 evaluator. At source line 855, after `create_endpoint_claim(...)`, it references local name `claim_root` that is undefined in `dispatch()`.

- Claim raw SHA256: `27104af32e43b5d37cb82db02c8feb8d8bdd78a1cc6cc593afbd8ac41e208a30`; authorization raw/canonical SHA256: `9c13f4e6344744c488e8bcf30ebc1767f425a8c02693bf2871e01d98b78adb22` / `5bac94731bc8a73b1b74eacc5c149cb569faeb15a700eb9ab222e81eefd25058`.
- Exact launcher stdout is preserved in the erratum: `TASK04_V5_U10_ENDPOINT_RECOVERY_PROTOCOL174_BLOCKED: NameError: name 'claim_root' is not defined`.
- Pinned r5 launcher SHA256: `33e587708169a95b45145126ee139a83ea0a607eed64c4ee14538b1a463a6679`; failing source line: 855.
- Evaluator subprocess invoked: **false**. Dispatch log, endpoint root, summary, trajectories, and canonical endpoint result are absent. Therefore there is **no x/40 endpoint score**.
- Fail-closed record SHA256: `c6aaafd8d2136bcc72cf467ee1dc49d6c3007fec9347b0ce2e5644512921a9de`; exact-error erratum SHA256: `5fad1cd5683053b1fefcfbd313dffd849b1691f1ba908e94dfbdd8d080e0f941`.
- Counters: model calls 0; generation 0; training rollouts/optimizer updates/critic/teacher 0; evaluation trajectories 0; blind/formal/Terminal-Bench 0.
- Post-claim host audit at `2026-10-01T08:33:16Z`: all 8 RTX4090 GPUs at 0 MiB; no conflicting TASK03/TASK04 process; disk free `1314327576576` bytes versus `1100000000000` guard; endpoint root absent.

Protocol174 stop is binding: this claim is consumed. **No retry, resume, second claim, source repair followed by dispatch, or V6.** Preserve this evidence and stop.

---

# Protocol174 fresh pre-dispatch audit PASS — 2026-10-01 08:28 UTC

The authorization candidate was reverse-verified at `93500494ca4907f2f38a307bd7a16f6d93918d46`, then its exact bytes and digest sidecar were installed exclusively at the official server paths; the candidate copy remains preserved. A fresh audit using the pinned launcher helpers passed on `lh4090-node031` at `2026-10-01T08:28:03Z`.

- Audit record raw SHA256: `200fdf847defb6675437e406c94ff54a10d1927c393d1c27171a7ffcb7a70180`.
- Installed auth raw/canonical SHA256: `9c13f4e6344744c488e8bcf30ebc1767f425a8c02693bf2871e01d98b78adb22` / `5bac94731bc8a73b1b74eacc5c149cb569faeb15a700eb9ab222e81eefd25058`; installed auth exactly equals the sealed candidate.
- Endpoint manifest: 20 tasks × 2 slots = 40 trajectories, H8; manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`.
- Host: disk free `1314327592960` bytes, guard `1100000000000`, margin `214327592960`; all 8 RTX4090 GPUs at 0 MiB; no conflicting TASK03/TASK04 process.
- Claim root and endpoint root absent; all heavy imports absent; all model/generation/optimizer/critic/teacher/evaluation counters zero.

This audit record is being committed and reverse-verified. Next is the single authorized Protocol174 dispatch; the launcher performs its own final checks before writing the exclusive claim. No retry or second claim is permitted.

---

# Protocol174 endpoint-only authorization candidate sealed — 2026-10-01 08:19 UTC

After the r5 model-free preflight passed and its records were committed/reverse-verified at `e0a979f0a77a41296f45bce6952602ae48316a04`, the exact r5 launcher sealed a LOW-only endpoint authorization candidate on `lh4090-node031` at `2026-10-01T08:19:21Z`. This is an authorization candidate, not yet installed; no endpoint claim or evaluator run exists.

- Candidate status: `TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174`; scope: `one_frozen_endpoint_evaluation_only`; condition: `TASK04_GRPO_LR_LOW_U10`.
- Frozen budget: 40 canonical trajectories, H8, one endpoint evaluation; training, training rollouts, optimizer, critic, teacher, HIGH, retry, blind, and Terminal-Bench are all forbidden.
- Candidate raw SHA256: `9c13f4e6344744c488e8bcf30ebc1767f425a8c02693bf2871e01d98b78adb22`; canonical SHA256: `5bac94731bc8a73b1b74eacc5c149cb569faeb15a700eb9ab222e81eefd25058`.
- Candidate digest sidecar raw SHA256: `be5ced070e5ab0ac8ea05324f9197e430efe2e10f81f6b0358d857329e8e83f8`.
- Host snapshot: disk free `1314327621632` bytes, guard `1100000000000`, margin `214327621632`; eight RTX4090 GPUs at 0 MiB; no conflicting TASK03/TASK04 process.
- Claim root and endpoint root were absent at candidate sealing. Model/generation/optimizer/critic/teacher/evaluation counters remain zero.

The candidate, digest sidecar, and this status are being committed and reverse-verified before installation. After that, install only the exact verified authorization bytes, perform the final fresh pre-dispatch audit, then use the single authorized dispatch. No second dispatch or retry.

---

# Protocol174 r5 model-free evaluator preflight PASS — 2026-10-01 08:11 UTC

The r5 sealed-input manifest/digest and CURRENT_TASK were committed and reverse-verified at `dc36ef8e59faf95c0943d75641ff8d0dd5084d7b`. The exact r5 launcher `--preflight` completed on `lh4090-node031` at `2026-10-01T08:11:49Z`.

- Pinned TASK03 evaluator preflight: `TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS`; raw SHA256 `edea635221fc8e221a078ab8546acdc6aa29623c7566c821af287edd8dd31e2a`.
- Protocol174 preflight: `TASK04_V5_U10_ENDPOINT_RECOVERY_PREFLIGHT_PROTOCOL174_PASS`; raw SHA256 `60d7edc9009f740e09a05e9069fb8ec38879f1ec09461b29240913704616134e`.
- Frozen endpoint: 20 tasks × 2 slots = 40 trajectories, H8; frozen manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`.
- Compatibility model identity is the frozen Qwen3-8B U10 copy; 17/17 files verified. All 20 task source-tree/SIF hashes verified.
- Fresh host audit: disk free `1314327695360` bytes; guard `1100000000000`; margin `214327695360`; eight RTX4090 GPUs each at 0 MiB; no conflicting TASK03/TASK04 processes.
- Claim root and endpoint root were absent. No authorization candidate or installed endpoint authorization existed before preflight.
- Counters remain zero: model calls, generation trajectories, optimizer updates, critic calls, teacher forwards, evaluation trajectories.

The two exact model-free records are committed below. Next, after reverse verification, the r5 launcher may seal the one-shot endpoint authorization candidate. No endpoint claim or model evaluation has occurred.

---

# Protocol174 r5 sealed inputs — 2026-10-01 08:07 UTC

The r5 launcher and bundle paths passed the 24/24 pinned remote model-free suite, including explicit builder/wrapper/input-root binding checks. GitHub main r5 source commit is `0944687626ab76c907ca88a0c390adf121c7e201`, reverse-verified 6/6; deployed builder/launcher/wrapper/test bytes match their recorded SHA256s.

The r5 launcher `--seal-inputs` now succeeds and has created the separate immutable `sealed_inputs_r5/` pair:
- manifest raw SHA256: `ea6c60a04b08da4c2d0d31ac64e79fc5f981d4a56ce80657ab2e0c707a6d29aa`
- manifest canonical SHA256: `975a9a0707083e0170976ae39fae124444ad28865c9625fc051c79235af0c2d6`
- digest raw SHA256: `e5b715605676aebb2926a36376731e293439fd1d718b6865736da6494b870fdb`
- recovery launcher binding: `33e587708169a95b45145126ee139a83ea0a607eed64c4ee14538b1a463a6679`

Seal-time host snapshot: `lh4090-node031`; disk free **1,314,327,711,744 bytes**, guard **1,100,000,000,000**, margin **214,327,711,744**; all 8 RTX 4090 GPUs at 0 MiB; no conflicting TASK03/TASK04 process; claim root and endpoint root absent.

This commit adds the exact r5 manifest/digest and task status. After reverse verification, the next step is the r5 pinned TASK03 `--preflight-only` call; it must emit only model-free evidence with zero counters. No authorization candidate or endpoint claim exists. No endpoint/model/runtime evaluation has occurred; all model/generation/optimizer/critic/teacher/evaluation counters remain **0**.

---

---

---

---

---

---

---

---

# Protocol174 metadata-only compatibility size-check repair — 2026-10-01

This is the latest execution state and supersedes the earlier status below that said the compatibility builder had not yet been run.

The first Protocol174 compatibility-builder invocation failed before publishing `compat/lr_low_recovery169_v5_update10`, before any model/runtime/evaluator import, and before any authorization or claim. The error was purely an overly strict size assertion on the one explicitly allowlisted metadata file:

- source `config.json`: 1,574 bytes, architecture `FSDPQwen3ForCausalLM`
- generated compatibility `config.json`: 1,570 bytes, architecture `Qwen3ForCausalLM`
- all non-architecture config fields are equal.

The builder correctly preserved its unique partial staging directory and did not delete or overwrite anything:
`/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/compat/.lr_low_recovery169_v5_update10.stage.ey47zkel`.
It contains only `added_tokens.json` (707 bytes), `chat_template.jinja` (4,168 bytes), and the transformed `config.json` (1,570 bytes); the first two match the source byte-for-byte. It contains no model weight shards. The final compatibility root is still absent. The attempt did not create an endpoint root, auth, claim, or evaluator invocation.

Protocol174 explicitly permits preclaim operational/plumbing corrections when the evaluator, model, manifest, tasks, seeds, and semantics remain unchanged. Accordingly, the source correction is limited to exempting `config.json` from source-size equality while continuing to:
- compare the source config against the corrected inventory's exact size/SHA;
- require the target config SHA to match the sealed compatibility provenance;
- prove the parsed JSON differs only in the exact allowlisted `architectures` field;
- enforce exact source-size and byte identity for every other file.

The builder and launcher corrections plus two synthetic 17-file regressions were tested on the pinned server Python: **20/20 PASS**. The tests demonstrate that the allowlisted config size delta is accepted and any non-config byte mutation is rejected. No model/runtime import was performed.

New candidate raw SHA256s:
- builder `2ebc4c75de4655127c8707e784398f2350f661de53d27dc5701b29239b9b9fc2`
- wrapper unchanged `6d65404312f97e327b644d94801cf95c01af895a5d6956f8d9aee54ff858d835`
- launcher `006f5ebba48c0ed1ef18317b8220c5a7bdac92ae2fa575b279095dcc072fd323`
- tests `cdfc7bfbe6ff12a512394c5395f60a24d1a44aff97c2c3a5459f8cfe65ece897`

The preserved partial staging directory remains evidence; it is not an endpoint root and does not consume an endpoint claim. Continue only after this code update reaches main and is reverse-verified. Because the final compatibility root is absent, the corrected builder may run once to a fresh unique staging directory; never reuse or delete the prior partial stage. All preclaim/one-shot boundaries remain unchanged.

---

# Protocol174 source seal and reverse-verification — 2026-10-01

This supersedes the prior candidate-package status immediately below it.

- Source/test commit: `25c7d92904f79f71280d2bac500ad2255308e687`; this was current `main` after the update.
- Reverse-fetched all four new source/test files and the updated `codex/CURRENT_TASK.md` from that exact commit. Content comparisons were exact: **5/5**. New Git blob IDs: builder `45901226d90e4af00e5ed09c3ecd8212c6b9ada1`; wrapper `cbe911bba3ef4334276590b81174d0e43620eb53`; launcher `eb160125a9d2afe942c637328283eb23be494fcb`; tests `8baf5df6fece73f82595532698a1a8752da1744e`; CURRENT_TASK `238b48767e9cfaf28a441e79b995555012d3643a`.
- Exact raw SHA256s: builder `721cffadb460c8136e76570e69cbbc463c7daae385aba8bbbc74912b9337a950`; wrapper `6d65404312f97e327b644d94801cf95c01af895a5d6956f8d9aee54ff858d835`; launcher `dbe90f4ec6e95857f6c6e2b9f35420a7ebb4f52153da856efa3d029465acfbb6`; tests `c78eb1ed6ddc5ea5f6ba4c0624efcac0d7bb23466ede269694e0b20ae7f7b24c`.
- Pinned Python model-free suite: **18/18 PASS**. All model/generation/training/optimizer/critic/teacher/evaluation counters are zero.
- This commit does not create/install endpoint authorization and does not create a claim. It only seals Protocol174 operational source/tests and the verified status.
- Next: stage those exact committed bytes plus immutable Protocol172/173/174 documents and corrected forensic files in the new Protocol174 paths with exclusive-create/fsync; rerun tests there; qualify the inventory; only then build the metadata-only compatibility copy and proceed through claim-free checks.

---

# LATEST TASK04 Protocol174 EXECUTION UPDATE — 2026-10-01

This supersedes the earlier Protocol174 "Next: create and reverse-verify forensic artifacts" status below; those forensic artifacts are now already committed on main. Protocol172 training remains closed and immutable. This update is still **pre-claim** and does not consume endpoint evaluation.

## Model-free Protocol174 runtime package candidate

Against parent main `4d364815aae842d1c76238b57fbec8253a4d9e5d`, the following new LOW-only recovery sources and regression suite are being sealed:

- `scripts/formal_v23/task04_v5_build_compatibility_copy_protocol174.py`
- `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime/task04_v5_endpoint_recovery_dispatch_protocol174.py`
- `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runtime/task04_v5_endpoint_recovery_launcher_protocol174.py`
- `tests/test_task04_v5_endpoint_protocol174.py`

A disposable candidate copy under `/tmp/task04_protocol174_candidate_20261001_0705` passed **18/18** Python standard-library tests using the pinned remote Python. The suite checks no model-runtime imports/instantiation, LOW-only authorization, exact frozen 20-task × 2-slot manifest and seed formula, canonical row identity and summary aggregation, zero forbidden activity counters, authorization rejection when scope widens, exact metadata-only architecture transformation, evaluator path binding, symlink policy, exclusive claim creation with parent-directory fsync, and CLI rejection of training/HIGH/resume modes. No model, generation, optimizer, critic, teacher, or evaluation was invoked; no execution authorization or claim was created.

Candidate source SHA256 values (also checked on the server):
- builder: `721cffadb460c8136e76570e69cbbc463c7daae385aba8bbbc74912b9337a950`
- wrapper: `6d65404312f97e327b644d94801cf95c01af895a5d6956f8d9aee54ff858d835`
- launcher: `dbe90f4ec6e95857f6c6e2b9f35420a7ebb4f52153da856efa3d029465acfbb6`
- tests: `c78eb1ed6ddc5ea5f6ba4c0624efcac0d7bb23466ede269694e0b20ae7f7b24c`

The only one-shot boundary remains the exclusive `ENDPOINT_EVAL_CLAIM`; the launcher has no training, resume, retry, HIGH, blind, or Terminal-Bench execution mode. The launcher revalidates the Protocol172/173/174 identities, corrected inventory, compatibility provenance, exact endpoint manifest, installed-vs-candidate authorization bytes, fresh disk/GPU/process state, and 40-row result identities. Claim creation now fsyncs the new claim-parent hierarchy before and after the exclusive marker.

## Fresh server state before any compatibility copy

At 2026-10-01 06:59:28 UTC on `lh4090-node031`: disk available `1,412,665,675,776` bytes (312,665,675,776 above the 1.1 TB guard); all 8 RTX 4090s at 0 MiB. The original U10 export exists. Compatibility policy/root, Protocol174 status root, endpoint root, Protocol174 authorization, and claim are absent. No TASK03/TASK04/evaluator process was found. Existing AgentWorld and docker registry-proxy processes remain untouched.

## Next gates

After this source/test commit is pushed and all files are reverse-fetched and hash-verified from GitHub main:
1. Materialize only the exact Protocol174 code and already committed immutable Protocol172/173/174 records into the new Protocol174 status/runtime paths using exclusive create and fsync.
2. Re-run the full model-free suite against those exact committed/deployed bytes.
3. Requalify corrected U10 inventory 17/17, then create the metadata-only compatibility copy (only `config.json.architectures` changes); verify all weights/tokenizer/index files byte-identical and seal provenance.
4. Seal inputs; run pinned evaluator `--preflight-only`; require zero model/generation/training/critic/teacher/evaluation counters and endpoint root/claim absent.
5. Build and reverse-verify one LOW-only endpoint authorization, install the exact bytes, and make a fresh host/disk/GPU/process audit.
6. Only if every preclaim gate passes, execute the single frozen 40-trajectory endpoint once. After claim, any failure is fail-closed: no retry, resume, source changes, HIGH, or V6.

Batch-3/blind/Terminal-Bench/cleanup remain forbidden. Preserve every prior Protocol172/173 artifact and all unrelated processes.

---

## Protocol174 forensic artifacts — PASS

Fresh server-side forensic correction evidence was created with exclusive-create and fsync, then the corrected U10 inventory was independently requalified against the original export: **17/17 size/SHA/file-set PASS**, no symlinks, total 32,778,904,174 bytes. The only historical record defect is the invalid 62-character `special_tokens_map.json` value; the independently corroborated actual value and omission are documented in the Protocol174 erratum.

- Erratum raw SHA256: `e565c509152df29294902a4fbdfecbd3e93679e6d56c3570b63213fa9c48b932`
- Corrected inventory raw SHA256: `9e9832dcf6bfd590b2f97bb903801f093673aed3f5e1fa3ea01444c85b252bf8`
- Corrected inventory canonical SHA256: `cd49e536afa81382ea97202a06ab8122804436d6f89ef70cdf6d20d1de157b3c`
- Inventory digest sidecar raw SHA256: `d400628913f5991aaad78ae21a35a9393d785e928f2efcf5a6283b30cad6e9e8`

No compatibility copy, endpoint authorization, Protocol174 claim, endpoint root, or evaluator invocation exists. All model-related counters remain zero. Next: commit these new records, reverse-fetch and verify them, then proceed with metadata-only compatibility preparation and fresh claim-free checks. The original Protocol172/173 evidence and U10 bytes remain untouched.
---

# CURRENT TASK — TASK04 V5 U10 endpoint recovery under Protocol174

This active addendum supersedes Protocol173's terminal stop only for the independently authorized evidence-correction and one-shot endpoint-only path described in [Protocol174](/docs/174_TASK04_V5_U10_EVIDENCE_CORRECTION_AND_ENDPOINT_ONLY_RECOVERY.md). Protocol172 training remains closed and immutable; Protocol173 fail-closed evidence remains unchanged.

Protocol174 source attachment SHA256: `b0bf744f88506c6a3ba5200272cd0d5428f875d2ea62ddcc26e6461a04ca84e9`.
Starting GitHub main: `103770b35f5d4966ed844eeba9dc7d2f308c4851`.

## Protocol174 forensic gate status

Read-only forensic checks passed before any compatibility copy or endpoint authorization:

- Rehashed all 17 U10 export files: exact file set, no symlinks, all sizes match, 16/16 other file SHA256 values match the old frozen inventory; the only discrepancy is its 62-character `special_tokens_map.json` record.
- Actual U10 `special_tokens_map.json`: 613 bytes; SHA256 `76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd`. The historical 62-character string is exactly this value with `a0` removed at zero-based offset 40.
- A pre-existing sealed TASK03 U10 original export inventory records this exact 613-byte SHA. Its corresponding server file is regular, different inode, link count 1, and byte-identical to U10. A separate TASK02 final export is also byte-identical. The pristine base model has no `special_tokens_map.json`; that absence is recorded and is not itself a failure.
- U10 file mtime and ctime both match the original export write time `2026-09-30T22:57:50.636136513Z`, about 14.8 seconds before the recorded V5 runner end; Protocol173 also recorded the same mtime. No post-export modification evidence was found.

The detailed erratum, freshly recomputed corrected inventory, digest, and source-byte hashes must be created as **new** evidence and reverse-verified. Do not alter Protocol172 closeout, Protocol173 inventory/digest/fail-closed record, U10 export, or training dispatch evidence.

## Current boundary

No compatibility copy, Protocol174 endpoint authorization, Protocol174 claim, endpoint root, or evaluator invocation exists. Model/generation/training/optimizer/critic/teacher/evaluation counters remain zero. Preserve the unrelated AgentWorld loopback proxy and docker registry-proxy tmux session; do not stop them.

Next: create and GitHub-reverse-verify the Protocol174 erratum and corrected inventory; independently qualify corrected inventory 17/17; make the metadata-only compatibility copy; build and reverse-verify the one-shot endpoint authorization; run all claim-free checks. Only after every Protocol174 preclaim gate passes may the single `ENDPOINT_EVAL_CLAIM` be created and the frozen 40-key LR-LOW endpoint be evaluated once. After claim, any error is fail-closed; no retry. No training, resume, HIGH/V6, extra seeds, blind, Terminal-Bench, or cleanup.

---

# CURRENT TASK — TASK04 V5 U10 endpoint recovery closeout

## Terminal state: FAIL-CLOSED before endpoint claim

The single Protocol173 recovery attempt stopped at the immutable U10 export inventory check. The frozen inventory and Protocol172 fail-closed record both contain a 62-character expected value for `special_tokens_map.json`; the current 613-byte U10 source file hashes to a different 64-character SHA256. This is an unresolved integrity-binding mismatch.

- Closeout evidence: `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_v5_u10_endpoint_recovery_fail_closed.json`
- Evidence commit: `6d5035212b6347b8c59192dbca334ea722fe1bf4`
- Launcher bundle-path repair: `0c00f69ee2d500920024f3aa278c9e286ff1da01`; 10/10 model-free tests passed.
- Compatibility-copy builder exited before creating a staging directory. No compatibility copy, endpoint root, preflight, recovery authorization, or `ENDPOINT_EVAL_CLAIM` exists.
- No endpoint evaluator or model inference was invoked. Recovery counters remain zero.

**Do not repair or rewrite the frozen inventory, replace the U10 file, create endpoint authorization/claim, or retry under Protocol173.** Any further evaluation requires a separately reviewed evidence-correction protocol and fresh authorization. The prior V5 training artifacts and claims remain unchanged.

---

# CURRENT TASK — Report-First N20 with Untrained BASE

## TASK02_PROFILE_RUN_COMPLETE — single authorized profile closed (2026-09-28 07:03 UTC)

The one authorized GRPO full-FT engineering profile has completed; no retry or follow-on experiment was started.

- Host `lh4090-node031`; run root `/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928/runs/task02_grpo_fullft_4task_seed17_update10001`; start `06:46:51 UTC`, end `07:03:49 UTC`; runner exit code 0.
- 16/16 frozen-task fresh reward rollouts; 95 target-model generation-request attempts; mean raw training reward 0.625 and pass@4 1.0 (engineering-only batch observations, not efficacy).
- Trainer log: 8/8 policy microbatches, `trainer/global_step=1`, `policy_update_steps=1`, finite raw grad norm 104434.4141. The frozen optimizer control flow and finite norm support exactly one successful `optimizer.step()`, but `accounting.jsonl` lacks an independent worker-level successful-step event. Preserve this accounting gap; do not relaunch to fill it.
- Critic calls=0; teacher forwards=0; endpoint/formal/blind evaluation=0. No method/effect/generalization claim.
- Final semantic export was written at `exports/global_step_2/policy`; runner exited 0. CPU-only check: safetensors index/shard headers matched for all 399 tensors; all 7 shards SHA256-recorded; offline Qwen3 AutoConfig and tokenizer load passed. No AutoModel instantiation or forward was run.
- Disk ended at 2,035,831,271,424 bytes free (>1.1 TB guard); all eight GPUs were 0 MiB after exit.
- Runner retention_count=1 verified `global_step_2` before automatically deleting this run's superseded `global_step_1` checkpoint (14 files, 98,291,733,616 bytes; inventory SHA256 `e11a24daa32a472c6b64389b40ee72ad809306bf2f029838b51c2538f31e1cf6`). This is disclosed; final step-2 checkpoint/export remain.
- Full run report and shard hashes: `docs/158_TASK02_GRPO_PROFILE_RESULT.md`.

TASK02 is closed as an engineering profile with an optimizer-step event-accounting limitation. Do not start LoRA, TASK03, endpoint evaluation, extra seeds, blind/Terminal-Bench, cleanup, or any additional experiment under this authorization.


## TASK02_PROFILE_FROZEN_PRE_MODEL_CALL — final prelaunch gate (2026-09-28 06:43 UTC)

The pre-model freeze is complete:
- Package commit `46fe71e42b0bd4ac15870d1f8bf12f49b40d96f0`: all 16 profile/runtime artifacts were reverse-fetched from GitHub main and SHA256-verified 16/16.
- Reverse-verification record and protocol commit `cc27554e334d3df28e9466d4a76944c219b1c40c` were fetched and verified.
- Final server-side model-free `--verify-only` returned `TASK02_MODEL_FREE_PRELAUNCH_PREFLIGHT_PASS`: current free disk 2,166,904,262,656 bytes (>1.1 TB), eight RTX 4090 memory allocations 0 MiB, hashes/config/data/output-path checks pass. No profile runner/log/checkpoint/export existed then.
- Counters immediately before launch: model calls=0, target reward rollouts=0, optimizer updates=0, critic calls=0, teacher forwards=0, blind/formal evaluation=0.

Proceed now with exactly one frozen GRPO full-FT engineering profile from pristine Qwen3-8B: 4 frozen N20 tasks, seed17, 16 fresh H8 reward trajectories, one successful optimizer update, no critic/teacher/evaluation, no retry on any failure. Use only the committed `runner/launch.sh`; preserve all attempt evidence. This is a timing/capacity profile, not an efficacy result. Do not start LoRA, TASK03, cleanup, or any additional experiment.


## TASK02 pre-model artifact seal reverse-verification record (2026-09-28)

- Pre-model evidence commit: `46fe71e42b0bd4ac15870d1f8bf12f49b40d96f0`.
- All 16 server-derived profile/runtime files under `docs/evidence/formal_v23_weekly_task02_profile_20260928/` were reverse-fetched from GitHub main and their decoded bytes re-hashed against the local copies and the frozen profile manifest: **16/16 SHA256 PASS**. This includes the parquet/config/runtime copies, candidate pre-model attestation, generation builder, and seven effective SkyRL files.
- Profile manifest SHA256 remains `a2429656217836b6021248e2a64949bc8b01900c763ea68886e30aa3921b7de5`; pre-model attestation SHA256 remains `be0a9875a6b07bc7a117da90214a598952f82b4a5f000eda6367089aaf7e9ef9`. The attestation records the fresh prelaunch snapshot and zero counters.
- At this checkpoint, TASK02 model calls, reward rollouts, optimizer updates, critic calls, teacher forwards, and blind/formal evaluations remain zero. The profile is not launched yet.
- Next gate: one final remote `--verify-only` against the now-committed package, rechecking current disk >=1.1 TB, exact external/runtime/data hashes, output directories empty, and all 8 GPUs idle. Only after that pass may the single authorized profile launch.


## TASK02 pre-model artifact package candidate (2026-09-28 06:38 UTC)

- The corrected committed read-only verifier at `67eacf7823c092373fe59e6ad9fe8af17e671275` passed on the GPU host. The model-free seal helper reran it successfully and wrote candidate attestation SHA256 `be0a9875a6b07bc7a117da90214a598952f82b4a5f000eda6367089aaf7e9ef9`, binding profile manifest SHA256 `a2429656217836b6021248e2a64949bc8b01900c763ea68886e30aa3921b7de5`.
- The exact remote-derived profile artifacts and eight generation/effective runtime source files were copied locally and compared against every SHA recorded in the profile manifest; all matched. The evidence package is being committed under `docs/evidence/formal_v23_weekly_task02_profile_20260928/` together with the updated protocol/status. It includes no Qwen model weights or SIF binaries; their frozen absolute paths and SHA256 values remain in the manifest.
- At attestation time: host `lh4090-node031`; free disk `2,166,904,266,752` bytes (>1.1 TB guard); all eight RTX 4090 memory allocations 0 MiB. Runner is NOT_STARTED; model calls, reward rollouts, optimizer updates, critic calls, teacher forwards, blind/formal eval all zero.
- This commit is a pre-model evidence candidate only. After it reaches main, reverse-fetch and verify every file, then record the verified pre-model seal in a follow-up status commit and reverse-verify that record. Only then rerun the read-only prelaunch verifier and start the single authorized 16-rollout/one-update GRPO profile.


## TASK02 follow-up — second verifier defect, still pre-model (2026-09-28 06:35 UTC)

The exact artifact reverse-fetch at `803cad643d990848bf577ab6f6411aa5bd465bf6` passed. The subsequent remote read-only `--verify-only` re-hashed all frozen external inputs and derived artifacts, then stopped on one verifier type assumption: `derived_artifacts.builder_script_sha256` is a string, while the loop treated every entry as a path-bearing object. No content/hash mismatch occurred and no model/runtime process was started. This is a verifier-only failure, not a scientific/data blocker.

The verifier is corrected to require the exact generating-builder SHA `06a859255207b026631c9e3683270d23b075ff683f658b0948c43378e2901496`, branch string records separately, and continue path/hash verification for file records. Local Python syntax checks pass. Updated builder SHA256 is `183b3e9010a0148c4c21ff0bfcee58e0a7e0908e049a8e3d68c3215a84b4a938`.

Current state remains: staged profile, no attestation/freeze commit, no model calls, rollouts, optimizer updates, critic calls, teacher forwards, or evaluations. Next: commit this verifier/doc/status update, reverse-fetch it, sync the exact builder to a new remote staging path, and rerun model-free verification. Do not launch until profile files and attestation are committed and reverse-verified.


## 2026-09-28 TASK02 staged-profile execution addendum

- Authoritative preparation base at start: `c0fba2527990dab1cd5dbf54b521300f3673fa3c`; no stale local repository checkout was used.
- The corrected model-free builder successfully created the isolated profile root `/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928`. Staged hashes: parquet `4add858f42f15a7c03ee36b4afafdf19b5c1a441b8705bbfc4dd96f060920446`; resolved config `3a7d9ab4d0365b096b9b40dd075c913cf37c8ab18683328f342e1d580e59d1df`; training script `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`; adapter `f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051`; launcher `22e251579af3523112903b63bd876a71058daeed34622ca20d53ac578eef6c4f`; rollout seed map `b427c25ea20b0ce1cf9e349488e5d780fac69ca118b14f244e339c0000ed758b`.
- The first read-only `--verify-only` found no derived-artifact hash mismatch; it exposed a verifier bug that compared volatile build-time free-space/GPU snapshots as immutable identity. The builder now compares stable frozen hashes/runtime identity, while rechecking the live 1.1 TB disk guard and eight idle GPUs on every verify.
- Added a model-free seal helper that re-runs the committed verifier, checks zero counters/empty run outputs and writes a new attestation using exclusive create + fsync. It does not load a model or launch anything.
- Current state: profile artifacts staged; updated builder/seal helper and artifact set are not yet committed and reverse-fetched. **No TASK02 model calls, reward rollouts, optimizer updates, critic calls, teacher forwards, or evaluations.** Do not start the profile until the exact artifact freeze is committed on main, reverse-fetch hash checks pass, and a final model-free prelaunch verification passes.
- Next action: commit the corrected verifier + seal helper and this status; sync the exact verifier to a unique remote staging path; run read-only verification; create/commit the pre-model attestation and all derived profile inputs; reverse-fetch exact hashes; then launch only the previously authorized single 16-rollout/one-update GRPO engineering profile. No retry on failure, no endpoint evaluation, no TASK03/LoRA, no cleanup.


## 2026-09-28 TASK02 execution addendum

- TASK01 five-condition N20 endpoint seal remains canonical and unchanged.
- TASK02 CPU-only optimizer/scheduler/runtime audit is complete. Pinned native LoRA is NO-GO; no library edits or LoRA GPU run.
- One full-FT GRPO engineering profile is planned: frozen N20 first four tasks, fresh 16 H8 rollouts, trainer seed 17, profile-only rollout schedule_update 10001, exactly one successful optimizer step, no endpoint evaluation, critic, or teacher.
- Effective SkyRL overlay and Qwen3-8B file fingerprints are recorded in the TASK02 audit document. The profile builder refuses an existing root and preserves the historical N20 root, including its relay logs.
- Current status: no TASK02 model calls, rollouts, optimizer updates, critic calls, or teacher forwards. Two model-free build attempts stopped before creating the profile root: first caught a one-character typo in the expected first-prompt hash (Parquet and frozen source-only provenance match 4/4); second caught a wrong source path for the file whose correct name is `skyrl_train/models.py` (overlay and clean-pin bytes match). Both builder/doc corrections are committed and reverse-verified. The builder/audit commit is preparation only; it does not authorize launch. The exact remote-derived Parquet, resolved config, runtime copy, launcher, hashes, disk/GPU checks, and GitHub reverse-fetch must be completed in a separate pre-model freeze commit before the single profile can start.
- No TASK03/04, LoRA, cleanup, extra seed, or optional experiment before TASK02 result sealing and budget review.


## 2026-09-28 authoritative state update

**This addendum supersedes all older progress/status claims below.** It does not erase historical protocols or failed attempts.

- TASK01 N20 endpoint result accounting and evidence seal are complete in the commit that adds this update and `docs/156_WEEKLY_N20_FIVE_CONDITION_RESULT_SEAL.md`.
- Canonical endpoints: BASE 22/40; GRPO 25/40; HINDSIGHT 24/40; HINDSIGHT_RLSD 12/40; PURE_RLSD 24/40. Each trained arm records 5 optimizer updates / 80 reward rollouts; total endpoints 200/200.
- Scope: single seed17, N20, in-pool preliminary only. Runtime/output-cap deltas across historic training arms are disclosed in doc 156. No generalization/significance claims.
- No blind or Terminal-Bench trajectories; Batch-3 remains deferred. No training/eval is started by this status update.
- Evidence: `docs/evidence/formal_v23_monday_n36_pilot/post_incident_n20/n20_endpoint_result_index.json`, `n20_endpoint_canonical_ledger.json`, `n20_hash_manifest.json`.
- Next: finish deterministic TASK02 profile input construction and model-free preflight, commit and reverse-fetch the exact profile manifest, then execute only the authorized single full-FT 4-task timing profile. Native LoRA is NO-GO on the pinned path. No asset cleanup.


> Report-first execution:
> docs/153_EMERGENCY_REPORT_FIRST_N20_EXECUTION.md
>
> BASE + endpoint evaluation:
> docs/154_N20_BASE_AND_ENDPOINT_EVALUATION.md
>
> BASE protocol commit:
> 21bfe9bffdbfb29bb4c968cca4adbbadf5e257fa

## Current authoritative state

The N20 common-survivor environment is frozen and 20/20 model-free qualified.

At the time this task was frozen, GitHub evidence showed no N20 model call or optimizer update yet.

## Execution-state addendum (2026-09-28)

The freeze-time sentence above is historical, not the current run state.
Frozen manifests are unchanged. Current server evidence is summarized in
docs/155_N20_HIRLSD_GATE_METRIC_CONTRACT_RECOVERY.md.

- BASE is complete: 40/40 report-evaluation trajectories, 22/40 success
  (0.55), 270 generation-request attempts, and 0 optimizer/critic/teacher.
- GRPO seed17 is complete: 5/5 optimizer updates and 80/80 training rollouts;
  its same-manifest final endpoint evaluation is 40/40 with 25/40 success
  (0.625). Training had 528 generation-request attempts; endpoint evaluation
  had 243 and 0 optimizer/critic/teacher.
- HINDSIGHT_RLSD attempt04 is preserved as a failed engineering gate attempt,
  not a method result: 16/16 rollouts, 119 generation-request attempts,
  16/16 valid critic outputs, 8/8 policy microbatches, and exactly 1
  optimizer update before a post-update diagnostic-key gate failure. The
  actual worker metric and the driver A_turn diagnostic used different keys
  from those queried by the gate. Attempt04 weights are not reusable.
- Earlier HINDSIGHT_RLSD attempts remain preserved and excluded from canonical
  endpoints. No HINDSIGHT_RLSD final checkpoint or endpoint evaluation exists.

The narrow metric-key repair and model-free preflight are now complete.
Code repair commit: 820fc71b9f02585a18edf029f630717bca3b826a. The stdlib-only
test follow-up is commit e52a0bb3d12f2a09e956681def3a4a526ab8d212. Exact server
overlay path and SHA256 values are recorded in doc 155; four regression tests
passed directly under the frozen server Python environment. This is not a
HINDSIGHT_RLSD method-gate pass.

The next action is the full prescribed HINDSIGHT_RLSD N20 seed17 run from
pristine Qwen3-8B (5 updates / 80 rollouts), with the verified overlay; never
resume or reuse any failed gate attempt. After its final 40-trajectory
endpoint evaluation, continue HINDSIGHT then PURE_RLSD as in this task.

Current N20 report-evaluation totals are 80/200 trajectories (BASE and GRPO
only); HINDSIGHT_RLSD/HINDSIGHT/PURE_RLSD final evaluations are not complete.
Blind and Terminal-Bench remain NOT_RUN; Batch3 remains DEFERRED. Results
remain preliminary and in-pool.

Do NOT spend report-critical time on N36 SIF recovery, DEV6, blind, Terminal-Bench, Batch3, extra seeds, or storage cleanup.

## A. Freeze the N20 report-evaluation schedule

Create an exact task/seed manifest for:

- 20 N20 tasks
- 2 eval rollout slots/task
- 40 trajectories/checkpoint

Seed formula:

eval_seed(task_order, slot) = 170000 + task_order * 10 + slot

where task_order=1..20 and slot in {0,1}.

Use the same H8, student prompt/chat template, sampling settings, SIF/source/verifier identity for every condition.

Commit/hash the exact eval manifest BEFORE model calls.

## B. Run untrained BASE first

Condition:
BASE_QWEN3_8B_ZERO_UPDATE

Use exact model:
/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B

Run the frozen 40-trajectory N20 eval.

Require:

- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- no training checkpoint loaded

Persist:

- success count / 40
- success rate
- per-task success / 2
- turns
- timeout/parser/runtime failures

This is the report baseline for original-model ability.

## C. Minimum report path

Then execute in this exact priority:

1. GRPO train
   - 5 updates
   - 80 trajectories
   - same N20
   - seed17
2. GRPO FINAL checkpoint on the same frozen 40-eval trajectories
3. HINDSIGHT_RLSD train
   - 5 updates
   - 80 trajectories
4. HINDSIGHT_RLSD FINAL checkpoint on the same frozen 40-eval trajectories

As soon as these finish, emit the minimum report table:

- BASE
- GRPO
- HINDSIGHT_RLSD

This is the highest-priority deliverable.

## D. Continue ablations after minimum report table exists

5. HINDSIGHT train 5 updates / 80 trajectories
6. HINDSIGHT final 40-trajectory endpoint eval
7. PURE_RLSD train 5 updates / 80 trajectories
8. PURE_RLSD final 40-trajectory endpoint eval

If all finish, emit five-condition capability table:

- BASE
- GRPO
- PURE_RLSD
- HINDSIGHT
- HINDSIGHT_RLSD

## E. Interpretation

Use endpoint eval for capability comparison.

Do NOT substitute training rollout reward for BASE-vs-trained endpoint ability.

Training rollout reward can be shown separately as learning dynamics.

The frozen 40-trajectory evaluation is IN-POOL because it uses the same N20 task identities as training.

Allowed wording:

- preliminary in-pool endpoint result
- original-model baseline vs trained endpoint
- controlled same-environment comparison

Forbidden wording:

- held-out generalization
- blind result
- Terminal-Bench transfer
- significance claim

## F. Report questions answered

BASE -> GRPO:
Does ordinary RL improve over untrained Qwen3-8B?

BASE -> HINDSIGHT_RLSD:
Does the full method improve over untrained Qwen3-8B?

GRPO -> HINDSIGHT_RLSD:
Does hierarchical credit improve beyond ordinary RL?

HINDSIGHT -> HINDSIGHT_RLSD:
Does RLSD token refinement add value beyond turn credit?

GRPO -> PURE_RLSD:
What does token-only refinement contribute without Hindsight?

## G. Hard deadline rules

- do not wait for Supervisor between BASE/train/eval stages
- exact Qwen3-8B only
- no outcome-based checkpoint selection
- no changing eval seeds after seeing results
- no mixing pre-incident N36 endpoints into N20 capability table
- no DEV6/blind/Terminal-Bench before minimum BASE+GRPO+HINDSIGHT_RLSD table


## 2026-09-28 — explicit continuation authorization for TASK03

This addendum is a new user-authorized task scope and supersedes only the prior TASK02 sentence “Do NOT start TASK03 ... under this authorization.” TASK02 result/evidence and its no-rerun decision remain unchanged. The authoritative TASK03 protocol is `docs/159_TASK03_GRPO_LENGTH_CURVE_PROTOCOL.md` (commit `7dea48dbfc51309c00e0d00dc90190303bf57c94`).

**Current phase: TASK03_PRE_MODEL_PREPARATION.** Continue the mainline without waiting for another supervisor response. Prepare the new 20-update GRPO length-curve artifacts in a unique root; re-audit dependencies, build the 20×4-task/4-rollout schedule and disjoint rollout seed namespace, freeze the same 40-key evaluation manifest/config, add/test only the optimizer-step fsync attestation and exact {5,10,20} checkpoint/export schedule, and calculate the complete TASK03+worst-case TASK04 disk/time forecast. No model calls are authorized in this phase.

After exact files and hashes are committed and reverse-fetched, all model-free tests pass, the unified evaluation contract is reconstructed exactly, and a fresh remote host/GPU/disk preflight passes, append a separate status record **TASK03_MODEL_CALL_AUTHORIZED** before launch. That status record may authorize exactly one new 40-trajectory runtime-matched BASE reference endpoint plus one fresh 20-update GRPO run (320 training trajectories) and 40-trajectory evaluations at actual optimizer updates 5, 10, and 20. Require 20 independently fsynced optimizer-step events; preserve the TASK02 event-accounting limitation as historical. No resume, retry, early outcome-based stop, tuning, extra checkpoint/evaluation, optional experiment, cleanup, Batch-3, blind, or Terminal-Bench. If a hard STOP in doc159 occurs, preserve evidence and report; do not launch around it. After Task03 sealing, freeze U* by doc159 and continue to TASK04 only after a separate main status update and budget gate.


## 2026-09-28 TASK03 model-free builder recovery

The first model-free build stopped on the config-diff guard before any model
activity. It left a partial deterministic 80-row Parquet under the first
output root; preserve it unchanged and do not resume or delete it. Full cause,
file hash, and no-model accounting are in
`docs/160_TASK03_PREMODEL_BUILDER_RECOVERY.md`.

The exact config equality guard remains enabled. The whitelist now lists only
actual changed fields, and all resolved-config/runtime-source checks run
before a fresh root is created. The repaired attempt uses the new unique root
`/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build02`.
Updated tool commits are `ee3b839`, `bf16866`, and `9d8cb00`; recovery
record commit is `67124af`. GitHub-main sources have been reverse-compared
byte-for-byte. Local model-free tests pass 17/17; rerun them remotely under the
pinned Python 3.12.14 after syncing these exact commits.

**Current gate remains TASK03_PRE_MODEL_PREPARATION.** No TASK03 model calls,
rollouts, optimizer updates, critic calls, teacher forwards, or evaluations
have occurred. Next: exact remote stage/hash verification, pinned-runtime
tests, fresh build02, verify-only and eval-contract/prelaunch checks, evidence
package commit/reverse-fetch, then a separate explicit
`TASK03_MODEL_CALL_AUTHORIZED` status record before any model request.


## 2026-09-28 TASK03 premodel package and attestation verified

The builder recovery in `docs/160_TASK03_PREMODEL_BUILDER_RECOVERY.md` is complete. Build02 package manifest SHA256 is `bc5d5f1acb1343454d25235cc5d159eeabc89f049966989d73477c6f12198737`; its package reverse-verification record is committed and exact. All 31 runtime/artifact files and the reversible Parquet sidecar were fetched back from GitHub main and exact-compared; decoding the sidecar recovers the original 96,411-byte Parquet SHA256 `99041292f6e9bf0ad17396114847a38e73f39341fd227076ef6d1f151aff5635`. The two model-free preflight JSON files and `TASK03_PREMODEL_ATTESTATION.json` were separately committed and reverse-fetched exact.

Pinned Python 3.12.14 model-free suite: **17/17 PASS**. Remote build and `--verify-only`: **PASS**. Runtime import and BASE eval preflights: **PASS**; no model instantiated. Attestation SHA256 is `3e2bee1c1f3f3d45061e3d1f62e806e3d83d217ece5f658340336309d10a34bc`. Latest attested free disk was 2,035,828,563,968 bytes; after the frozen TASK03+TASK04 reservation, projected free disk is 1,216,528,563,968 bytes (>1.1 TB guard). Eight RTX 4090s were idle. Model calls, reward rollouts, optimizer updates, critic calls, teacher forwards, blind/formal evaluation remain **0**.

**Do not treat this as launch authorization.** Current gate remains model-free prelaunch. Next: one final post-commit read-only remote verification of the package plus fresh host/disk/GPU state. If it passes, commit and reverse-fetch the distinct `TASK03_MODEL_CALL_AUTHORIZED` status file and corresponding CURRENT_TASK authorization, then execute only the one runtime-matched BASE endpoint allowed by Protocol 159. No training has started.


## 2026-09-28 TASK03 build04 premodel gates sealed

The build02 premodel attestation is superseded as launch evidence: a later
read-only verifier found runtime `__pycache__` files inside its static root.
Build02 is preserved unchanged and is not a launch input. Build03 is likewise
preserved; its package was not accepted because the reverse-record validator
omitted the separately declared training Parquet.

The narrow model-free fixes and regression test are recorded in
`docs/161_TASK03_BUILD04_BYTECODE_AND_REVERSE_INVENTORY_RECOVERY.md`. Build04
uses `PYTHONDONTWRITEBYTECODE=1`, includes the training Parquet in the exact
reverse inventory, and has a new unique root. Main source fix commit:
`d082f881ae277a1df8363e87e63d3e97d2078411`. Build04 package commit:
`c2c5a7f5912166acd1b93906db19978a2a0d31ec`. Package reverse-record commit:
`483b321030b2496859c865bb7181ac95c5077af3`. The three preflight/attestation
files plus their hash index were committed in `8f4c580e0b2eb3fe19f5b7e77a554b3fb50f4a7f`.

Build04 manifest SHA256 is
`924665ae364442cbfef457b6d62763aa7368df900a93a66953f6c07d0e561a11`;
training Parquet SHA256 is
`7d7a2ecc1f86b893f4615656745dda47e6dcc13af10bc6c12e78caea173fe993`.
Pinned Python 3.12.14 tests pass **19/19** locally and remotely. GitHub main
reverse-fetch verified the 31 static files (including the binary Parquet),
the reverse record, and all preflight/attestation evidence. Sealer status is
`TASK03_PREMODEL_ATTESTATION_PASS`, SHA256
`6d4020a582b26373819c4f0293be549186e9169e96a9e94ad4a03e0634667e2c`. A
post-sealer read-only verifier reports `TASK03_MODEL_FREE_VERIFY_PASS`; no
`__pycache__` appeared. Disk free at attestation was 2,035,824,943,104 bytes;
projected after the frozen TASK03+TASK04 reservation is 1,216,524,943,104
bytes (>1.1 TB); all eight RTX 4090s were idle.

**Counters remain zero:** model calls, target reward rollouts, optimizer
updates, critic calls, teacher forwards, blind/formal evaluation trajectories.
No training has started and no authorization exists yet. After this commit
is pushed and reverse-verified, do one fresh remote `--verify-only` plus
process/GPU/disk check. Only if it passes, create/commit/reverse-verify the
separate `TASK03_MODEL_CALL_AUTHORIZED` record and the corresponding CURRENT_TASK
status; then run only the one runtime-matched 40-trajectory BASE endpoint
allowed by Protocol 159. Do not authorize or launch before that distinct
record is reverse-verified.


## 2026-09-28 TASK03 model-call authorization issued

Fresh remote `--verify-only` passed after the build04 evidence commit:
`TASK03_MODEL_FREE_VERIFY_PASS`, manifest SHA256
`924665ae364442cbfef457b6d62763aa7368df900a93a66953f6c07d0e561a11`.
The remote host is `lh4090-node031`; `/mnt/data` free space was
2,035,824,930,816 bytes, and projected free space after the frozen TASK03 plus
TASK04 reservation is 1,216,524,930,816 bytes, above the 1.1 TB guard. All
eight RTX 4090s had 0 MiB allocated. Counters remained zero. A legacy
`docker_registry_proxy_20260901` loopback proxy and its old launcher were
identified without GPU use; it is unrelated to TASK03 and was left intact.

The distinct authorization is recorded in
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/status/TASK03_MODEL_CALL_AUTHORIZED.json`.
Its scope is exactly one fresh 40-trajectory runtime-matched BASE endpoint,
one fresh 20-update seed17 GRPO run (320 trajectories), and 40-trajectory
evaluations at actual updates 5, 10, and 20. No resume, retry, tuning, extra
evaluation, TASK04, Batch-3, blind, Terminal-Bench, cleanup, or deletion is
authorized. Model execution remains gated until this record and this status
are committed to GitHub `main`, reverse-fetched, and SHA256-verified. Once
verified, immediately execute the single BASE endpoint, then the frozen
training/evaluation sequence if every result gate passes.


## 2026-09-29 TASK03 update-5 endpoint runtime-loadability hard stop

The authorized seed17 GRPO training completed 20/20 finite optimizer updates,
320 canonical training reward rollouts, and 2,063 generation-request attempts.
Checkpoint/export pairs for updates 5, 10, and 20 exist. BASE endpoint is
sealed at 22/40 successes (40/40 canonical trajectories; 270 generation
request events).

The single authorized update-5 endpoint evaluation attempt exited with code 1
during vLLM worker initialization before generation. It produced 0/40
canonical endpoint trajectories; do not treat this as a zero-reward result.
The exported checkpoint config declares `FSDPQwen3ForCausalLM`, which is not
registered by the pinned Transformers 4.53.0 / vLLM 0.9.2 runtime and is absent
from the TASK03 runtime overlay. The pinned registry maps `qwen3` to
`Qwen3ForCausalLM`. This is a runtime/checkpoint architecture loadability
mismatch and triggers Protocol 159's hard stop.

Status and incident evidence are in
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/status/`;
the 12 transferred evidence files matched their remote SHA256 values, with a
separate post-run hash list. The frozen original `SHA256SUMS` remains
unchanged. No runner/evaluation process remained at inspection, all eight
GPUs were idle, and `/mnt/data` had 1,642,552,393,728 bytes free.

**Do not retry update-5, run update-10/20 endpoint evaluations, change model,
export, config, or runtime, or start TASK04/other model work under the current
authorization.** Preserve all evidence. Any repair or new model-call attempt
requires a separate explicit authorization/status on GitHub `main`, followed
by model-free compatibility preflight and reverse hash verification.


## 2026-09-29 TASK03 export-architecture static trace

Read-only source tracing localized the observed config mismatch to the export
serialization path. The frozen effective SkyRL `fsdp_strategy.py` SHA256 is
`339cd12de3a8ff09df7f7dc189a2f891d3126eec86af1c95aa21288a06e8c568`; its
`save_hf_model` calls `model_to_save.save_pretrained(...)` and then saves that
model object's config without restoring the pristine base-model class name. The
pinned server Transformers `modeling_utils.py` SHA256 is
`43927b6ac17f8ef4d916a15f4eefe1e0347a8f5fb6add52d64749152ca8a6090`; lines
3671–3672 set `config.architectures` to the saving object's Python class name.
This explains how `FSDPQwen3ForCausalLM` reached the exported config and why
vLLM's pinned architecture resolver rejected it before generation.

This does not certify the checkpoint weights as otherwise loadable or prove
that changing the architecture string alone is sufficient. The static trace
is recorded in
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/status/TASK03_EXPORT_ARCHITECTURE_STATIC_TRACE.md`.
No protocol/runtime/config/model change or model call is authorized by this
diagnostic. The current hard stop remains in force; further compatibility
work requires a separate explicit authorization/status on `main`.


## 2026-09-28 TASK03 partial training and BASE evidence consolidation

Copied the non-raw TASK03 training accounting, optimizer-step ledger, GPU
telemetry, run timestamps/exit code, and runtime-matched BASE canonical
summary/events/trajectory ledger into the evidence package. Every copied
artifact's local SHA256 matches the value computed on `lh4090-node031`; see
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/status/TASK03_PARTIAL_COPY_SHA256SUMS`.
The append-only interpretation and per-update training rollout diagnostics
are in `status/TASK03_PARTIAL_TRAINING_AND_BASE_EVIDENCE.md`.

This is a **partial evidence seal only**, not TASK03 completion. The training
run is 20/20 finite optimizer events, 320/320 canonical training reward
rollouts, 2,063 target-model generation-request attempts, 3 checkpoint/export
pairs (updates 5/10/20), critic=0, teacher=0, exit code 0. Runtime-matched
BASE is 40/40 canonical, 22/40 (55.0%), 270 requests, optimizer=critic=teacher=0.
Update-5 checkpoint evaluation remains the Protocol 159 hard stop: 0/40
canonical endpoint trajectories because vLLM rejected exported architecture
`FSDPQwen3ForCausalLM` before generation. It is not a zero-reward result.

The 27,174,766-byte training provenance ledger, training runner log, and BASE
assistant-output text were not copied; their hashes and server-retention
boundary are documented in the partial evidence report. Originals remain
untouched on the server. No frozen file was edited; no checkpoint/runtime was
repaired; no model/evaluation call was made. The latest read-only server
snapshot had 1,642,552,393,728 free bytes, eight GPUs with 0 MiB allocated,
and no active TASK03 process. An unrelated legacy AgentWorld process remains
untouched.

**Current gate remains TASK03 hard-stopped and TASK04 unauthorized.** No
update-5 retry, update-10/20 evaluation, `U*` calculation, LR run, or other
model work may occur without a distinct main-branch authorization and the
Protocol 159-required compatibility preflight. Blind and Terminal-Bench are
unrun. Do not report this partial package as a completed length curve.


## 2026-09-29 TASK03 compatibility-recovery authorization — Protocol 162

The Protocol 159 hard stop remains scientifically valid; the observed update-5 failure is an export/runtime metadata loadability defect, not a zero-reward endpoint.

A narrow engineering recovery is now explicitly authorized by `docs/162_TASK03_EXPORT_ARCHITECTURE_COMPAT_RECOVERY_PROTOCOL.md`.

Authorized scope:
1. Preserve all original update-5/10/20 checkpoints and exports unchanged.
2. For update 5 first, create a unique evaluation compatibility copy that is byte-identical except for restoring `config.json.architectures` from `FSDPQwen3ForCausalLM` to canonical `Qwen3ForCausalLM`.
3. Prove all weight shards/index/tokenizer/model hyperparameters are unchanged.
4. Commit/reverse-verify the metadata-only diff and model-free loadability evidence.
5. Run exactly one pinned-runtime vLLM **load-only** smoke with no generation.
6. If and only if that passes, run one fresh frozen 40-trajectory update-5 endpoint eval.
7. If update-5 completes, apply the same independently verified metadata-only compatibility copy to update 10 and 20, then run exactly one frozen 40-trajectory endpoint eval for each.
8. Seal BASE/U5/U10/U20 length-curve evidence and apply only Protocol 159's prospective U* rule.

No TASK03 training rerun/resume, runtime-version change, weight edit, custom model registration, retry loop, tuning, TASK04, LoRA, SFT, flagship model, extra seed, Batch3, blind, Terminal-Bench, or cleanup is authorized.

Any repair requiring more than the single architecture metadata correction is a new hard stop.

Protocol commit: `a695a5042659baf7d36214e791a3b73f6bca0afc`.


## 2026-09-29 TASK03 U5 compatibility Gate A/B status — Protocol 162

The Protocol 162 verifier was committed as `2eaa2d849835e9a026f831e7a11cd771537e0f4a` and reverse-fetched from GitHub `main`; its SHA256 is
`cb429a4015e26b3e41709cf9d918b63c23867190ac8c8e8f19082d9fc55f12cf`.
The remote copy passed its self-test under Python 3.10.12. The production
Gate A/B checks used the frozen TASK03 Python 3.12.14 runtime at
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`.

U5 Gate A passed with status `TASK03_U5_COMPAT_COPY_METADATA_ONLY_PASS`.
The source export remains untouched. Its fresh compatibility copy contains
17 files / 32,778,904,174 bytes; only `config.json` changed, by the exact
architecture string substitution `FSDPQwen3ForCausalLM` to
`Qwen3ForCausalLM`. `model_type=qwen3`, every other config field, and all
non-config file hashes are unchanged. The Safetensors index is unchanged
(SHA256 `222640211d1b3b55d5bafede67c601ac70b25f8c1b65505619d66623d920877`)
and references all seven expected weight shards.

U5 Gate B passed with status `TASK03_U5_COMPAT_MODEL_FREE_PASS` under pinned
Transformers 4.53.0 / vLLM 0.9.2. AutoConfig resolved `Qwen3Config`, the
tokenizer loaded, and all 399 state-dict keys matched the ordinary Qwen3
index. The endpoint manifest, contract, and resolved-config hashes matched
the frozen Protocol 159 values. This was model-free: no model was
instantiated; generation requests, optimizer updates, critic calls, and
teacher forwards were all zero. The four Gate A/B JSON records and
`SHA256SUMS` are copied under
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/compat_recovery_162/`.

At Gate B completion, `/mnt/data` had 1,609,773,371,392 bytes free and all
eight RTX 4090s had 0 MiB allocated. Gate A/B evidence was committed in
`e6d59a62a7695d3fb9bfb40ed4a20b4d65f52f79`, fetched back from GitHub
`origin/main`, and all four JSON hashes in `SHA256SUMS` matched the fetched
blobs. The verifier script hash also matched. The Protocol 162 Gate C scope
is therefore unlocked: exactly one pinned vLLM load-only smoke, with no
generation request. Its dedicated runner was committed as
`00232deec239a726240688e2bae49c6310c50f15`, fetched back from GitHub `main`,
and hash-verified at
`5dc3864aa64b8306df77addfe715953d2a75d56a7c3f517e654a8d73d79deff2`.
The runner uses the frozen endpoint's TP=4, BF16, max-model-length 36,608,
0.4 GPU-memory fraction, and vLLM 0.9.2; static inspection confirms it has no
generation call site. It records a durable one-shot start marker, process exit
code, clean shutdown, GPU/disk state, and zero generation/training counters.
The Gate C result is recorded in the following dated status section. Training
was not rerun, and TASK04 was not started.

Gate C evidence was committed in
`04a41005293b38b0b93776c5c61013a51dfa5cda`, fetched back from GitHub
`origin/main`, and every entry in the updated `SHA256SUMS` matched the fetched
blob. The U5 load-only smoke result and runner log are therefore
reverse-verified. No endpoint generation has occurred yet.

The next authorized action is one fresh U5 40-key evaluation on the frozen
Protocol 159 manifest. A separate small router is being prepared to invoke
the byte-identical frozen `runtime/task03_eval.py` logic while routing only
the model path to the already verified compatibility copy and the output path
to a new unique recovery directory. Before any endpoint generation, this
router must pass model-free manifest/source/SIF/tokenizer checks, resource and
projected-disk guards, and its preflight/authorization evidence must be
committed and reverse-verified. No training rerun or TASK04 is authorized.


## 2026-09-29 TASK03 U5 Gate C load-only smoke — Protocol 162

The single authorized Gate C smoke passed: status
`TASK03_U5_VLLM_LOADABILITY_PASS`, actual process exit code 0, model
initialized and cleanly shut down in 34.98 seconds. It used pinned Python
3.12.14, Transformers 4.53.0, vLLM 0.9.2, TP=4, BF16, max model length
36,608, and the frozen evaluator's memory/sequence settings. No prompt was
provided; the runner has no `generate()` call site; model/generation requests,
endpoint trajectories, optimizer updates, critic calls, and teacher forwards
were all 0. All eight GPUs returned to 0 MiB, and `/mnt/data` had
1,609,773,334,528 bytes free after shutdown.

The durable Gate C start/result JSON, runner log, exit-code file, and updated
`SHA256SUMS` are copied under the Protocol 162 evidence root. The Gate C
evidence is awaiting its GitHub commit and reverse-fetch/hash verification.
Only after that succeeds may the one fresh frozen U5 40-trajectory endpoint
evaluation proceed. Do not rerun training, retry Gate C, reuse the failed
original U5 attempt, or start TASK04.

## 2026-09-29 TASK03 U5 eval-router preflight correction — Protocol 162

Gate C evidence is sealed and reverse-verified in commit
`04a41005293b38b0b93776c5c61013a51dfa5cda`. The first model-free
compatibility-evaluator preflight stopped before model initialization because
the new router compared the trained U5 export's config hash
(`a0d9d1b1...658350a8`) with the pristine BASE model config hash
(`f7c4eadf...447c30`). These are expected to differ. This was an adapter
preflight-code defect, not a checkpoint, tokenizer, runtime, or experiment
failure. The preserved attempt01 resource snapshot records all eight GPUs at
0 MiB, free `/mnt/data` 1,609,773,256,704 bytes, and projected free space
1,282,023,256,704 bytes (>1.1 TB guard). The exact resource snapshot SHA256 is
`ab86f0d5bc7231ad4d218dcdaecbf806787a9a1ee7c394abab1285c7d81c2316`.

No model was instantiated; generation/model calls, optimizer updates, critic
calls, and teacher forwards were all 0. The eval preflight, authorization,
and endpoint output paths remained absent, and the original export was not
modified. The failure record and resource snapshot are preserved separately;
neither is overwritten by the next attempt.

The router correction and first adapter failure record were committed and
reverse-verified in `6476ad1f7cfe9b7d4d5fe9179b0af66585aa69f1`. Static
regression tests pass 3/3. The first fresh attempt02 preflight then stopped
before model initialization because the SSH invocation omitted the exact
`PYTHONPATH` exported by frozen `runner/run_eval_task03.sh`, yielding
`ModuleNotFoundError: No module named 'terminal_rlsd'`. This was an invocation
environment defect; the frozen launcher supplies the required runtime paths.
Its resource snapshot is preserved at
`eval_resource_preflight_u5_attempt02.json` (SHA256
`2a8d00062dfc1ae247ebc5f529181ddc184715bdd7dc71fe1bf0adcbd15f23f7`). A
separate failure record preserves the error. At the subsequent 04:45:04 UTC
read-only check, all eight GPUs were idle, `/mnt/data` free space was
1,609,773,232,128 bytes, and eval preflight, authorization, and endpoint
output paths were absent. Model/generation calls, optimizer updates, critic
calls, teacher forwards remained 0; original exports were untouched.

The attempt02 records were committed and reverse-verified in
`1f703aabf0514b7cdc6fc5b33fb6d18a335e6592`. The next router resource snapshot
uses the exclusive path `eval_resource_preflight_u5_attempt03.json`. Its
model-free invocation reproduced the exact `PYTHONPATH` from the reverse-
verified frozen launcher `runner/run_eval_task03.sh` (SHA256
`f45c071807c0d0dca98edff5219554c6f74b8dff421093047f9eb9afd2a5a425`). The
remote router copy matched committed source SHA256
`140683b7da94fc6a752c2d0cfe1afcb6ce0daec8818a07d06842f38a1ef172ad`.

Attempt03 passed with `TASK03_EVAL_MODEL_FREE_PREFLIGHT_PASS`: the frozen
manifest contains 40 trajectories over 20 tasks; all 20 SIF hashes and 20
source-tree hashes passed; all prompt lengths are within the 36,608-token
limit; the model identity resolves to the U5 compatibility copy, with its
seven unchanged weight-shard hashes matching Gate A; the teacher-only
guideline is absent from student inputs. The preflight explicitly records
model calls=0, optimizer updates=0, critic calls=0, and teacher forwards=0.
The copied eval-preflight JSON SHA256 is
`68dfe5053e18951e61d1ac5e5954b2e2367d5b2c70ffce49e114f6c83f74f259`; its
attempt03 resource snapshot SHA256 is
`29283266b8f9eaf6e2e0fe3e58bbf3769fc209ba95c934a933187d8f9a969d34`.
At the 04:48:50 UTC post-run check, all eight GPUs were idle and `/mnt/data`
free space was 1,609,773,203,456 bytes; projected free space in the snapshot
was 1,282,023,215,744 bytes (>1.1 TB guard). No endpoint output directory or
endpoint authorization exists yet.

Next: commit and reverse-verify the attempt03 preflight/resource evidence.
Only after that, create and commit a separate explicit authorization bound
to those hashes and reverse-verify it; then copy that authorization to the
server, verify its SHA, and run exactly one fresh frozen U5 40-key endpoint
evaluation. No training rerun, no retry of Gate C, and no TASK04.

## 2026-09-29 TASK03 U5 Gate D authorization payload — Protocol 162

The attempt03 model-free preflight and resource snapshot are sealed in
`dc9408b84682cc59e716ce25d505b437bf1bb06f` and all 18 evidence SHA256 entries
were reverse-verified from `origin/main`. No endpoint generation has occurred.

A separate Protocol 162 Gate D authorization payload is now prepared at
`TASK03_U5_COMPAT_EVAL_AUTHORIZED.json`, SHA256
`713472d2445c68d70d10f9ea01d6e57a2d7837dc918c6b6d4c642c15dc0d906c`. It
authorizes exactly one fresh 40-trajectory U5 eval on the frozen manifest,
bound to preflight SHA256
`68dfe5053e18951e61d1ac5e5954b2e2367d5b2c70ffce49e114f6c83f74f259` and
resource snapshot SHA256
`29283266b8f9eaf6e2e0fe3e58bbf3769fc209ba95c934a933187d8f9a969d34`.
Training rerun, optimizer updates, critic/teacher calls, retries, and TASK04
are explicitly unauthorized. The authorization file is not yet on the remote
server; first commit and reverse-verify this payload and its SHA256SUMS entry,
then record that verification before copying the authorization and launching
the single eval. No model call has been made since Gate C.

## 2026-09-29 TASK03 U5 Gate D authorization reverse verification — Protocol 162

Authorization payload and updated `SHA256SUMS` are committed as
`ce1934ffdcf4dd30076bb6aec3298694ada32bd3`. `HEAD` and fetched
`origin/main` both resolve to that commit. All 19 SHA256 entries in the
Protocol 162 evidence manifest were recomputed from the GitHub `origin/main`
blobs and passed, including authorization JSON SHA256
`713472d2445c68d70d10f9ea01d6e57a2d7837dc918c6b6d4c642c15dc0d906c`.

The reverse-verified authorization has not yet been copied to the server;
the U5 endpoint output root is still absent and endpoint model/generation
requests remain 0. Next: commit and reverse-verify this status, copy the exact
authorization bytes to the server, verify its SHA256, recheck all eight GPUs
idle and the 1.1 TB projected disk guard, then run exactly one Protocol 162
Gate D 40-key U5 endpoint evaluation. No training rerun and no TASK04.

## 2026-09-29 TASK03 U5 Gate D authorization-contract correction — Protocol 162

The first Gate D router invocation was rejected before model initialization:
the authorization JSON had `eval_preflight_sha256`, while the committed
router contract requires the exact field `preflight_sha256`. At the 04:57:12
UTC status check, the one-shot output root remained absent, all eight GPUs
were idle, and `/mnt/data` had 1,609,773,199,360 bytes free. The exception
occurred before `prepare_report`, live resource loading, or `run_base`; model
calls, generation requests, optimizer updates, critic calls, and teacher
forwards remain 0. The original authorization is preserved on GitHub and
the rejected payload is separately recorded; no evaluation result exists.

The corrected, separately named authorization now uses the exact
`preflight_sha256` key and preserves all no-training/no-TASK04 constraints.
The router points to this unique attempt02 authorization path; the original
attempt01 file is not overwritten. Before any endpoint call, commit and
reverse-verify this correction and the rejection record, then sync both
corrected files to previously absent remote paths, verify their hashes, and
recheck the frozen preflight/resource hashes and live 1.1 TB/GPU guards. Only
then run the single Gate D evaluation; do not retry if a model/runtime failure
occurs.

The corrected package now has router source SHA256
`8370c47bd44e812609d40dcab81d09bdd64fa0f4382d1747abb1a4097c17b5cc`, static
regression suite **3/3 PASS**, rejection evidence SHA256
`0ddf3a0cc80a071e406c9228664c355b29494d26197bd55d9408d3da9c5b7254`, and
corrected attempt02 authorization SHA256
`7bef7084509f857378bc789cd64060b03aaa806fe89f11605f0ca19d99f29af4`.
These exact hashes are included in the updated `SHA256SUMS`. This package
still has not been synchronized to the server; no U5 endpoint model call has
occurred.

The corrected payload and router package are committed in
`f2bd1af5c0d51df243d7a2e02ff75ef7d1a8bf12`; `HEAD` and fetched `origin/main`
match. All 21 Protocol 162 SHA256 manifest entries were recomputed from
GitHub blobs and passed, including the corrected authorization
(`7bef7084509f857378bc789cd64060b03aaa806fe89f11605f0ca19d99f29af4`) and
router (`8370c47bd44e812609d40dcab81d09bdd64fa0f4382d1747abb1a4097c17b5cc`).
The corrected router/auth have not yet been copied to the remote host; the
only permitted next model work remains the single U5 40-key endpoint eval
after remote byte checks and live resource guards. Training rerun and TASK04
remain prohibited.

## 2026-09-29 TASK03 U5 authorization manifest-hash correction — Protocol 162

The next Gate D invocation was also rejected before model initialization:
the corrected authorization attempt02 contained a transposition in the
manifest SHA256 (`...c0edd5d3...` instead of the frozen
`...c0edd3d5...`). At 05:03:12 UTC, the endpoint output root remained absent,
all eight GPUs were idle, and `/mnt/data` free space was 1,609,773,178,880
bytes. The error occurred at the authorization comparison, before
`prepare_report`, model load, or generation; all model/eval/optimizer/critic/
teacher counters remain 0. The rejected attempt02 payload is preserved in
`endpoint_auth_attempt02_rejected.json`.

The separately named attempt03 authorization now takes its manifest hash
from the frozen eval manifest and binds the existing reverse-verified
preflight/resource snapshot. The router targets that unique attempt03 file.
A new static contract test compares authorization, router constant, frozen
manifest, preflight, resource snapshot, and router source hashes; the full
suite passes **4/4**, and all current SHA256SUMS entries pass locally. The
attempt03 auth/router package has not yet been pushed or copied to the server.
Next: commit and reverse-verify the package, sync to unique remote paths,
verify exact bytes, repeat the live guards, then make the single U5 endpoint
run. No training rerun and no TASK04.

The corrected attempt03 auth/router/test/evidence package is committed in
`f39388abcc8113b2a53a10df5b15095232e80f8e`; `HEAD` and `origin/main` match.
All 24 SHA256 entries under the Protocol 162 evidence manifest were
recomputed from GitHub blobs and passed. The frozen-manifest hash now matches
the router constant, source manifest, evaluator preflight, and authorization;
the authorization/preflight cross-hash regression is included in the 4/4
passing static suite. No model call or endpoint generation has occurred.

Next: sync the committed router and attempt03 authorization to unique remote
filenames, verify both SHA256 values and the existing preflight hashes, then
repeat live GPU/disk/output-root checks. If all pass, execute exactly one
fresh 40-key U5 endpoint evaluation. No training rerun, no retry after a
runtime/model failure, and no TASK04.

## 2026-09-29 TASK03 U5 Gate D complete — Protocol 162

The single authorized U5 endpoint evaluation completed once on
`lh4090-node031`; the SSH run process exited 0. The frozen 40-key manifest
was completed 40/40 with 256 target-model generation requests. Result:
14/40 successes (35.0%), 20 parser-failure events, 0 runtime failures, and
0 command timeouts. This is an in-pool preliminary endpoint result, not a
held-out/generalization or significance result. `optimizer_updates=0`,
`critic_calls=0`, `teacher_forwards=0`, blind/formal evaluation=0, and
Terminal-Bench=0. No retry occurred and TASK04 remains unstarted.

The complete 85-file U5 run bundle was copied byte-for-byte from the remote
result directory. Its nested SHA256 manifest has 85 entries; remote/local
hash comparison mismatches=0. The local ledger audit confirms the 40 keys
match the frozen endpoint manifest exactly, the run-complete event matches
the sealed summary, all 256 generation outputs verify against their raw
text hashes, and trajectory-derived success/parser/runtime/timeout counts
match the summary. Summary and execution receipt are bound by the Protocol
162 top-level SHA256SUMS. Before any U10/U20 model call, commit and
reverse-fetch this U5 evidence/status and verify every hash.

Next under Protocol 162 Gate E/F: only after that reverse verification,
create separate metadata-only compatibility copies for the frozen U10 and
U20 exports, independently verify non-config byte identity and exact
architecture-only config diff for each, and run each model-free validation.
If either export differs structurally, STOP. If both pass, run exactly one
40-key endpoint evaluation for U10 and then U20 under the frozen manifest.
No training rerun, no TASK04, no blind/Terminal-Bench, and no extra endpoint.

U5 Gate D evidence is committed as `d0676ac8be9bf62d33dd65a5f1e289abd6fe52fe`;
`HEAD` and `origin/main` match. GitHub reverse verification passed for 111
blobs, covering the U5 summary/receipt plus every file in the 85-file run
bundle. U5 endpoint: 40/40, 14 successes, 256 generation requests, 20
parser-failure events, 0 runtime failures/timeouts, and all training/critic/
teacher/blind/formal/Terminal-Bench counters=0. Scope remains in-pool
preliminary.

Read-only Gate E precheck: the frozen U10 and U20 exports each contain the
same 17-file layout and 32,778,908,270 bytes; both original config hashes
equal U5's `a0d9d1b1...8350a8` and retain
`FSDPQwen3ForCausalLM`/`model_type=qwen3`. The two compatibility copies are
unique and absent. Current free space is 1,609,770,246,144 bytes; copying
both frozen exports projects about 1,544,212,429,604 bytes free, above the
1.1 TB guard. All eight GPUs are idle.

A new isolated U10/U20 Gate E helper and synthetic model-free tests are
prepared. It never instantiates a model, only accepts checkpoints 10/20,
enforces the exact U5 config hashes, preserves originals, and fsyncs separate
per-checkpoint manifests/diffs/preflight evidence. The combined local suite
passes 7/7. Commit and reverse-verify this helper/status before copying it to
the server; then execute Gate A/B only. No U10/U20 generation starts until
all Gate E evidence is sealed and reverse-verified. No training rerun and no
TASK04.

## 2026-09-29 Protocol 162 Gate E — U10/U20 model-free compatibility PASS

Committed U10/U20 compatibility helper and model-free regression tests are
`75e77964dbfd8cc459ab73d0388241ed272c7712`; `origin/main` reverse-fetch
matched. The helper SHA256 is
`4194079d8e3cd0230f51f952ef574ee6e670acc610e0d82a547dfd2d4fbdf481`, and
its tests SHA256 is
`6c2653a627a2d40b0758c5f3214a2c2a60300acf50944e114f99b5be2a8d6ae3`.
The combined local compatibility suite passed 7/7.

On `lh4090-node031`, separate U10 and U20 compatibility copies passed Gate A:
17 files per export; the only changed file is `config.json`; its exact byte
transform is the single frozen architecture-name replacement; every other
file, including all seven weight shards and the safetensors index, retained
the source SHA256. Both original exports remain untouched. Gate B passed for
both checkpoints under Transformers 4.53.0 / vLLM 0.9.2: AutoConfig resolves
Qwen3Config, tokenizer parsing passes, all 399 state-dict keys match the
pristine Qwen3-8B index, all seven referenced shards exist, and Protocol 159
manifest/config hashes match.

Gate E server records were copied to this repository and their local SHA256
values matched the remote records exactly. They are included in this
directory's updated SHA256SUMS. U10/U20 model-free preflight records assert
`model_instantiated=false` and generation/optimizer/critic/teacher counters
all zero. Disk after both copies is 1,544,212,209,664 bytes, above the 1.1 TB
guard; all eight GPUs were idle. For Gate B, three already committed U5
prerequisite files were copied unchanged to the helper's expected remote root
paths after their server/GitHub hashes were confirmed identical; no source
evidence was edited.

No U10 or U20 endpoint generation has occurred. Before U10 Gate F, commit and
reverse-fetch these Gate E evidence/status/SHA256SUMS updates, then perform
the frozen one-shot U10 endpoint only. Seal and reverse-verify U10 results
before the one-shot U20 endpoint. Do not rerun training, retry an endpoint,
start TASK04, or run blind/Terminal-Bench.

The initial U10 Gate B invocation correctly stopped before model use because
three already-sealed U5 prerequisite JSON files were nested remotely while the
helper expected their canonical GitHub-root paths. Their bytes were compared
to the committed GitHub blobs and copied unchanged to the expected root paths;
all three SHAs matched. This was an evidence-layout handoff issue, not a
checkpoint failure; U10/U20 Gate A/B remain PASS.

A dedicated U10/U20 Gate F router is now prepared at
`scripts/formal_v23/task03_compat_eval_followups_162.py`. It accepts only
updates 10 and 20, reuses the pinned TASK03 evaluator, verifies the committed
Gate E hashes, exact 40-key manifest, model-free preflight, and live resource
guards, then delegates exactly once to the frozen evaluator. Each update has
its own preflight, authorization, and non-reusable output root; an incomplete
or failed endpoint cannot be retried. Local static/model-free suite passes
10/10. Commit and reverse-verify this router/tests before syncing to the
server. Then create and seal U10 model-free evaluator/resource preflights and
one-shot authorization before any U10 generation. Only after U10 is complete
and its evidence is committed/reverse-verified may U20 be authorized.

The first U10 model-free evaluator preflight invocation stopped with
`ModuleNotFoundError: No module named 'terminal_rlsd'` because the SSH command
did not explicitly provide the exact frozen launcher `PYTHONPATH`. It created
no resource/eval preflight, authorization, or endpoint directory; model,
generation, optimizer, critic, and teacher counters remained zero and all
GPUs were idle. The failure record is
`evidence_u10/eval_preflight_invocation_failure_attempt01.json`, bound by
SHA256SUMS. Re-run the model-free preflight only with the exact interpreter
and complete PYTHONPATH exported by frozen `runner/run_eval_task03.sh`; do
not alter runtime files or protocol settings.

The next U10 model-free preflight (attempt02) used the pinned Python and exact
frozen launcher PYTHONPATH, passed identity/resource checks, and stopped before
writing any target files because the new router called nonexistent
`u5_router.write_new_json`. No model was instantiated; no generation,
optimizer, critic, or teacher calls occurred; no preflight/resource/auth/run
directory was created. The append-only failure record is
`evidence_u10/eval_preflight_invocation_failure_attempt02.json`.

The router now delegates both exclusive/fsync JSON writes to the frozen
evaluator's `evaluator.write_new_json`. The updated router SHA256 is
`f309bbf2ab1e31633171a12c728989f6f7129f0e68d844e1563802b9f9d951f0`; the
updated test SHA256 is
`b0cab44b1712252d7817747a1383a2608a2af616e31e4e1ee1b43a7b8ba9f05e`; and
attempt02 failure-record SHA256 is
`ea474be9cba9ffb23fb4a8dc29b6fecac26651e780d4843061e2c207aac9c32a`.
The model-free/static suite passes 10/10, Python compilation passes, and
`git diff --check` passes. These changes must be committed and reverse-
verified before another preflight. Then use a unique remote copy of the
committed router and its exact SHA, verify that all one-shot targets remain
absent and live resource guards pass, and run only the U10 model-free
preflight. No training rerun, endpoint retry, or TASK04 is authorized.

Before invoking that model-free preflight, an outer SSH wrapper also failed
at its SHA extraction guard (`bash: line 6: $1: unbound variable`), before the
router was invoked. Its append-only record is
`evidence_u10/eval_preflight_wrapper_failure_attempt03.json`, SHA256
`15aa31bbe554f1ba0f4eadf6867ca41fdfba0b30b8aa72926c211bb7110dcff7`. A
read-only check immediately afterward confirmed all four U10 one-shot targets
were absent, all eight GPUs were at 0 MiB, and `/mnt/data` had
1,544,212,107,264 bytes free. No model/generation/optimizer/critic/teacher
call occurred. Continue only after committing and reverse-verifying this
record and manifest update; use `cut -d ' ' -f1` (not an awk `$1` expression
under remote `set -u`) for the remote router hash guard.

The corrected unique router copy
`compat_recovery_162/task03_compat_eval_followups_162_v2.py` matched the
committed router SHA256 and U10 model-free preflight passed. The evaluator
verified the frozen 40-key manifest, all 20 source/SIF identities, prompt
lengths, compatibility-copy config and seven unchanged shards; the
teacher-only guideline is absent from student inputs. Model instantiation,
generation, optimizer, critic, and teacher counts are all zero. Resource
snapshot: eight GPUs at 0 MiB; free disk `1,544,212,103,168` bytes; projected
free after reserved TASK03 checkpoints `1,216,462,103,168` bytes, above the
`1,100,000,000,000`-byte guard. U10 authorization and endpoint output remain
absent. The server-derived preflight/resource records are copied locally and
match remote SHA256 values `18f9f098130766817f27bf9ebfd48fb6a2a2ba51524042eede6d238e0371099c`
and `ef088d4e599584a98a650266d464d2fe90b490aaab27bf2efce893a5a1a3caa7`.
They must be committed and reverse-verified before preparing a distinct
U10 one-shot authorization. Training rerun and TASK04 remain prohibited.

The U10 one-shot authorization payload has now been prepared at
`evidence_u10/TASK03_U10_COMPAT_EVAL_AUTHORIZED.json`, SHA256
`b3bf073898b48010a09fccc579ad5b9b256c3e1184623283f8988dcd9dc232ba`. It
binds the reverse-verified preflight commit `0ec0985c7de2f7ae72f5dc5013794a5748590d1d`, exact U10 router/preflight/resource/manifest/Protocol 162 hashes, and authorizes only one fresh 40-key U10 endpoint (zero optimizer/critic/teacher, no retry, no TASK04). This payload is not yet committed or copied to the server. Commit and reverse-verify the authorization first; only then sync to its absent remote target, verify bytes and fresh resource guards, and invoke the exact U10 one-shot evaluator once.

The U10 authorization was committed in `1f4fabb1980bbb4b784fe7f2482d37bcac33eb38` and reverse-fetched from GitHub `origin/main`; HEAD and origin/main match. The authorization blob, SHA256SUMS, and CURRENT_TASK blobs all match their fetched hashes. Authorization SHA256 is `b3bf073898b48010a09fccc579ad5b9b256c3e1184623283f8988dcd9dc232ba`. Next: confirm the server authorization target and U10 result root are absent, copy this exact committed authorization to the server, verify its SHA256, recheck the 1.1 TB projected-disk and eight-GPU-idle guards, then execute exactly one U10 40-key endpoint with the verified v2 router and exact frozen evaluator environment. No retry after this endpoint starts; no training rerun; TASK04 remains unstarted.

## 2026-09-29 TASK03 U10 Gate F complete — Protocol 162

Exactly one U10 endpoint evaluation ran on `lh4090-node031` using the frozen
40-key manifest and the metadata-only U10 compatibility export. The SSH run
process exited 0. Result: **40/40 canonical, 20/40 success (50.0%), 268
generation requests, 31 parser-failure events, 0 runtime failures, 0 command
timeouts**, mean 6.7 turns. Optimizer updates, critic calls, teacher forwards,
blind/formal evaluation, and Terminal-Bench trajectories are all zero. No
retry or training rerun occurred; TASK04 was not started. This is an in-pool
preliminary endpoint result and not a held-out/generalization or significance
claim.

The 85-file remote run bundle was copied byte-for-byte; remote/local SHA256
comparison passed **85/85**. A nested 85-entry `SHA256SUMS` was generated and
verified. The trajectory ledger has 40 unique keys matching the frozen
manifest exactly, all source/SIF/student-prompt identity fields match, and
the derived success/parser/runtime/timeout/request/turn totals match the
summary. The 40 canonical event rows match the manifest's task/slot pairs;
those event rows omit `eval_seed`, which is independently present and exact
in each trajectory-ledger row. All 268 assistant-output raw-text hashes
verify and their request keys match the 268 generation-request events. The
U10 summary and execution receipt are bound by the Protocol 162 evidence
SHA256SUMS. Summary SHA256:
`a70f61dbc0b595c7985923a41700f55c71858bfed80e53f951ba08bfd898818d`.
Execution receipt:
`compat_recovery_162/endpoint_u10_execution_receipt.json`.

Post-run `/mnt/data` free space was `1,544,208,908,288` bytes; all eight
RTX 4090s were idle. Next, commit and GitHub reverse-verify this complete U10
seal before any U20 model call. Then perform only the frozen U20 model-free
preflight/resource checks and prepare/commit/reverse-verify its distinct
one-shot authorization. If those pass, run exactly one U20 40-key endpoint
evaluation and seal it before applying Protocol 159's pre-existing U* rule.
No training rerun, no endpoint retry, no TASK04, no blind/Terminal-Bench,
and no extra experiment.

## 2026-09-29 TASK03 U20 model-free preflight — Protocol 162

After U10's complete evidence seal was committed and reverse-verified at
`7e9969d8c0e3374fd403315a5e79392257274e90`, the exact pinned U20 router
passed its model-free evaluator and live-resource preflight. Both remote
records were copied locally and byte-verified against their server SHA256:

- `evidence_u20/eval_preflight_u20.json`:
  `f1d0e22dc406ab0c3b40e74c5e325039138bf02be07b7378badcc897a8a93faf`
- `evidence_u20/eval_resource_preflight_u20.json`:
  `9b7c87dc77f4da5f5695a10d676b08e512395fa92f9d36bf75d2da667e1f8ea3`

The frozen 40-key manifest and U20 compatibility export identities passed;
20/20 source and SIF hashes were verified; the teacher-only guideline is not
in student inputs. No model was instantiated and model calls, generation,
optimizer, critic, and teacher counters are all zero. The live snapshot had
all eight GPUs idle, free disk `1,544,208,908,288` bytes, and projected free
disk `1,216,458,908,288` bytes after reserved checkpoints, above the
`1,100,000,000,000`-byte guard. U20 authorization and endpoint output were
absent at preflight.

Next: commit and GitHub reverse-verify these U20 preflight/resource records
and the updated SHA manifests. Then create a distinct U20 one-shot
authorization bound to that reverse-verified commit and the exact U20
router/preflight/resource/manifest/Protocol 162 hashes. Reverse-verify and
sync that authorization before invoking exactly one U20 40-key endpoint.
No retry, training rerun, TASK04, blind, or Terminal-Bench.

## 2026-09-29 TASK03 U20 one-shot authorization prepared — Protocol 162

The distinct U20 authorization is prepared at
`compat_recovery_162/evidence_u20/TASK03_U20_COMPAT_EVAL_AUTHORIZED.json`,
SHA256 `0ece82b8a4dc5548ff8ed618caa4f51d14b1929b36c56e9f19c7e0c36dd31b34`.
It binds the reverse-verified U20 model-free preflight commit
`bcad27475ce1f4adcc029e7e02a2382f6fd456d8`, the committed router, U20
preflight/resource hashes, frozen manifest and Protocol 162; authorizes one
40-trajectory U20 endpoint only, with training/optimizer/critic/teacher,
retry and TASK04 explicitly unauthorized. No U20 endpoint or model call has
started yet.

Commit this authorization with updated SHA256SUMS, push and reverse-verify
all changed blobs. Then copy the exact committed authorization to the server,
verify its SHA256 and confirm its output root is still absent, refresh the
projected 1.1 TB disk guard and eight-GPU-idle snapshot, and invoke the U20
one-shot router exactly once under the frozen evaluator environment. Stop
on any incomplete run/failure; do not retry, train, or start TASK04.

## 2026-09-29 TASK03 U20 endpoint complete — Protocol 162

The single authorized U20 endpoint exited 0 and completed **40/40** frozen
keys. Its summary reports **21/40 successes (52.5%)**, mean turns 6.325,
253 target-model generation requests, 27 parser-failure events, runtime
failures 0, timeouts 0, and retry count 0. Endpoint optimizer updates,
critic calls, teacher forwards, blind/formal evaluation, and Terminal-Bench
counts are all 0. No training was rerun and TASK04 was not started.

The 85-file remote result tree was copied without overwriting any prior
artifact. Remote/local SHA256 comparison passed **85/85**; the generated
85-entry nested `evidence_u20/u20_endpoint_eval/SHA256SUMS` verifies.
Independent model-free ledger checks passed: 40 unique trajectory keys
exactly equal the frozen 40-key manifest; 40 canonical event task/slot pairs
match; source/SIF/student-prompt identity mismatches 0; 253 request events
match 253 assistant-output keys; raw assistant text SHA mismatches 0. The
three endpoint counters reconcile to the summary. The outer Protocol 162
`SHA256SUMS` verifies all 309 listed artifacts, including all 86 U20 bundle
entries. U20 receipt and copied summary are at
`compat_recovery_162/endpoint_u20_execution_receipt.json` and
`compat_recovery_162/endpoint_u20_summary.json`.

Post-run snapshot at `2026-09-29T10:45:01Z`: all eight GPUs reported 0 MiB
allocated; `/mnt/data` free space was 1,544,205,721,600 bytes. The U20
in-pool preliminary endpoint completes Protocol 162's planned endpoint
curve:

| checkpoint | endpoint success |
|---|---:|
| runtime-matched BASE | 22/40 |
| U5 | 14/40 |
| U10 | 20/40 |
| U20 | 21/40 |

Applying Protocol 159 without changing its prospective rule gives
`Smax=21`, threshold `Smax-1=20`, and **U*=10** (the earliest checkpoint
meeting that threshold). This is a development-cost selection rule, not a
statistical-equivalence or generalization claim. All endpoints are
single-seed, same-pool in-pool preliminary results.

U20 evidence is now staged for commit and GitHub reverse verification. Keep
TASK04 unstarted as explicitly requested; do not launch any further model
call, training, endpoint, blind, Terminal-Bench, Batch-3, or extra-seed work.

## 2026-09-29 TASK03 U20 evidence seal — GitHub reverse verification

The complete U20 result bundle, receipt, copied summary, final compatibility
summary, outer SHA256SUMS, and this status were committed at
`41348900856725ac6f1e5ce938e5184bbb74b023` and pushed to GitHub `main`.
After fetching `origin/main`, `HEAD == origin/main`; all **91 changed files**
were read back from the fetched commit and their content SHA256 values matched
the local files (91/91, 0 mismatches). The outer 309-entry checksum manifest
and nested U20 85-entry manifest both verify.

Protocol 162 TASK03 compatibility recovery and the U5/U10/U20 endpoint curve
are sealed. Protocol 159's frozen rule yields U*=10. Stop here: TASK04,
additional training/evaluation, blind, Terminal-Bench, Batch-3, and extra
seeds remain unstarted and were not authorized by the TASK03 request.

## 2026-09-29 — TASK03 final report; prepare budget-bounded TASK04

The TASK03 outcome is recorded in
`docs/evidence/formal_v23_weekly_task03_grpo_length_20260928_build04/TASK03_FINAL_REPORT.md`.
The weekly GRPO-length curve is sealed, and Protocol 159's prospective rule
selects U*=10. This does not authorize rerunning TASK03.

The user has directed execution of the 2026-09-28 weekly plan. Continue with
Protocol 163 as narrowly amended by Protocol 164 (`docs/164_TASK04_FINAL_ONLY_CHECKPOINT_AND_COMPATIBILITY_ADDENDUM.md`), a preregistered, budget-bounded three-point LR sensitivity contrast: reuse the already sealed TASK03 U10/LR=1e-6 reference and, subject to all gates, run exactly one fresh 10-update arm at LR=5e-7 and one at LR=2e-6. Both arms use the same pristine Qwen3-8B, seed17, N20 identities, first-10-update task/rollout seed schedule, and frozen 40-key endpoint. The 5e-6 arm is prospectively deferred by the storage/time budget. Protocol 164 requires final-only U10 checkpoint/export, metadata-only evaluation compatibility copies, and storage reservation for both checkpoint/export pairs plus both compatibility exports.

**Current stage: TASK04_MODEL_FREE_PREPARATION. No new model calls are yet
authorized.** TASK03 report/Protocol 163 and Protocol 164 are present on main.
The corrected TASK04 builder and its parent-directory regression are committed
at `670257aa86da1aa7d0f872d14b8e985a63e86821`; its exact code/runtime files
passed local/server reverse hash checks and the pinned remote model-free suite
passed 17/17. The remote builder produced the sealed first-40-row Parquet,
configs, schedule, seed map, and premodel manifest. The read-only model-free
evaluator/resource preflight is recorded at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_remote_model_free_preflight.json`;
its copied artifacts matched remote hashes. Commit
`e178087f9575c5929059cf0008111db860890bd0` was pushed to main and all 10
changed GitHub blobs were reverse-verified. The exact 17-file runtime and
premodel bundle was synced to the fresh server path
`/mnt/data/ywj/formal_v23_task04_bundle_e178087`; local/server file SHA256
comparison passed 17/17. No model was instantiated, and model calls,
generation requests, optimizer updates, critic calls, teacher forwards, and
evaluations remain zero. Do not create or infer a model-call authorization
from this preparation record. Any identity/hash, config, runtime, resource,
or shared-infrastructure mismatch stops before model instantiation. No retry
or cleanup. Preserve unrelated server processes.

After sealing TASK04, reassess the remaining mainline budget before any
optional experiment. Do not start LoRA, another framework, extra seeds,
Hindsight/RLSD, SFT, flagship-model, blind, Terminal-Bench, or Batch3 under
this TASK04 authorization.

## 2026-09-29 Protocol 162 final-summary status reconciliation

The Protocol 162 `final_compat_recovery_summary.json` had a stale status value
(`...PENDING_GIT_REVERSE_VERIFICATION`) despite the subsequent main-branch
reverse-verification record. Its status metadata is corrected to
`TASK03_U5_U10_U20_COMPATIBILITY_AND_ENDPOINT_EVIDENCE_SEALED_GITHUB_REVERSE_VERIFIED`
and now cites commit `248e1b300005ddf4d51edc7150a4ebe8c7018e2b` (91/91 changed
files matched, 0 mismatches; outer checksum manifest 309/309 and nested U20
manifest 85/85 verified). No model outputs, weights, endpoint values, or run
counters changed. The outer Protocol 162 checksum manifest was updated and
rechecked 309/309. This is a record-consistency repair only: no training,
model call, endpoint evaluation, or TASK04 launch occurred.

## 2026-09-30 TASK04 fresh live model-free prelaunch audit

TASK04 remains at model-free preparation until the separate
`TASK04_MODEL_CALL_AUTHORIZED` status record is committed and reverse-verified.
The user has explicitly delegated continuing the frozen Protocol 163/164 goal;
this does not waive any identity, resource, one-shot, or sealing gate.

Commit `5b77276e6c607aa03d5e72baa861755f2203d079` added a reusable fresh live
prelaunch audit and test. Local and pinned remote Python 3.12.14 model-free
tests pass **19/19**. The exact server audit bundle at
`/mnt/data/ywj/formal_v23_task04_premodel_audit_5b77276` matched GitHub source
hashes 20/20. The corrected remote TASK03 evidence root was verified and the
live audit passed on `lh4090-node031` at `2026-09-29T18:23:25Z`; it is recorded
at `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_fresh_model_free_prelaunch_audit_5b77276.json`.
All 11 frozen source hashes, 12 Qwen3-8B loader files, six derived inputs,
40/40 first-ten-prefix training rows, 10-update/160-rollout schedule, 1,280
unique request seeds, and both allowlisted LR configs passed. All eight
candidate output roots were absent; no TASK03/TASK04 run or NVIDIA compute
process was active; all eight RTX 4090s were at 0 MiB. The unrelated
AgentWorld proxy was preserved. No Torch/Ray/vLLM imports or model
instantiation occurred; model calls, generations, updates, critic, teacher,
and evaluation counters remain **zero**.

Fresh disk was `1,544,202,039,296` bytes free. The complete Protocol 164
reservation projects `1,134,577,039,296` free, above the 1.1 TB guard by
`34,577,039,296` bytes. A conservative wall-time estimate charges each 10-step
candidate the full measured TASK03 20-step interval (4h19m20s, including its
startup/export) and each endpoint the slowest measured 40-key endpoint
(4,936.1s): two arms plus two endpoints = **11h23m12.2s**. No numeric weekly
wall-time cap was found in the current task/protocol/supplied weekly plan; the
forecast and this limitation are recorded at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_walltime_forecast_5b77276.json`.

Immediate next steps: commit the live audit, forecast, hash list, and this
status; fetch from GitHub and verify all changed blobs. Then create a separate
`TASK04_MODEL_CALL_AUTHORIZED` payload bound to those hashes, the premodel
manifest, verified runtime bundle, and exact two-arm scope; reverse-verify it,
copy its exact bytes to the server and verify SHA256. Only after that may the
launcher make the fresh resource check and start **LR-LOW**. It is exactly one
10-update / 160-rollout arm at LR `5e-7`, fresh Qwen3-8B initialization,
final-only U10 checkpoint/export. Seal and reverse-verify its endpoint before
the single LR-HIGH arm. No retries/resume, LR `5e-6`, optional experiments,
blind, or Terminal-Bench.

The stable TASK04 runtime bundle at
`/mnt/data/ywj/formal_v23_task04_execution_bundle` was additionally checked
against GitHub commit `47b59999c83bbad501c33420eadf73e34aa0160d`: **18/18
deployed files match**, 0 mismatches; the pinned remote model-free suite in
that exact bundle passes **18/18**. Protocol 163 is intentionally absent from
the execution bundle because it is a design document, not runtime code. The
machine-readable file inventory is
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_execution_bundle_47b599_sha256.json`.

The fresh prelaunch and wall-time records, plus the runtime bundle inventory,
are covered by
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/TASK04_PRELAUNCH_HASHES_927e1ae.txt`.
All remain model-free. Commit and reverse-verify this complete prelaunch
status, then prepare a **separate** model-call authorization bound to the exact
input, audit, runtime, and resource hashes. Reverse-verify that authorization,
sync and re-hash it on the server, and let the frozen launcher perform a fresh
one-shot resource gate. Only then start LR-LOW. No retry/resume and no LR-HIGH
until LR-LOW is complete and reverse-verified.

## 2026-09-30 TASK04 model-call authorization and fresh server check

The separate `TASK04_MODEL_CALL_AUTHORIZED` payload is on GitHub main at
`7aefd1133a51a78bf97a6529ba39101a4d1373bb`, SHA256
`4b6ac8676549083a19dafa63f2f9d9c772518aaad1583430a3ea2772608d261e`. Its
local bytes matched the reverse-fetched `origin/main` blob exactly. It binds
the frozen TASK04 premodel manifest, fresh model-free audit, wall-time
forecast, verified 18-file execution-bundle inventory, TASK03 source
manifest, and frozen endpoint manifest. The exact auth bytes were copied to
the required server status path and re-hashed there; the remote SHA matches.

The auth permits only LR-LOW (`5e-7`) then conditionally LR-HIGH (`2e-6`),
each from pristine Qwen3-8B, seed17, 10 updates / 160 fresh training rollouts,
and one frozen 40-key endpoint. No retry/resume, extra LR/seed, blind,
Terminal-Bench, or optional study is allowed. LR-HIGH requires a completed,
eligible LR-LOW run and its GitHub-reverse-verified seal.

Fresh remote check on `lh4090-node031`: `/mnt/data` free
`1,544,202,022,912` bytes; full reservation `409,625,000,000`; projected
free `1,134,577,022,912`, which is `34,577,022,912` above the 1.1 TB guard.
All eight RTX 4090s were at 0 MiB; NVIDIA compute-app and TASK03/TASK04
trainer scans were empty; LR-LOW run, endpoint, and compatibility outputs
were absent. The unrelated AgentWorld proxy remains untouched.

**Current stage: AUTHORIZED, NOT STARTED.** The copied auth is valid, but the
frozen launcher still has to perform its own one-shot fresh GPU/disk/process/
output gate. Immediately launch only LR-LOW through
`/mnt/data/ywj/formal_v23_task04_execution_bundle/docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runner/launch_task04_lr_arm.sh`.
If that fresh gate passes, it may start the single frozen 10-update arm. If
any gate fails, preserve evidence and stop; do not retry. At this status,
TASK04 model calls, generation requests, optimizer updates, endpoints, critic
calls, and teacher forwards remain **zero**.


## 2026-09-30 TASK04 LR-LOW authorization-contract recovery — Protocol 165

The failed LR-LOW launcher invocation is classified as a pre-model engineering authorization-schema failure. It created no run directory or RUN_STARTED record and produced zero model calls, rollout/generation requests, optimizer updates, critic calls, teacher forwards, and endpoint trajectories. It is not a scientific run.

Root cause is confirmed: the authorization JSON stores the manifest hash under `binding_hashes.task04_premodel_manifest_sha256` and the one-shot flag under `one_shot.no_retry_or_resume`, while the launcher incorrectly read both from the top level.

The narrow engineering repair has been applied on GitHub main:
- launcher nested-field fix commit `50f68bff927c9094179fe2c2273f976ea16abf7a`
- regression assertion commit `d4876f61978b13236d15bbfd8a3d4eebe7d7b3fa`
- recovery protocol `docs/165_TASK04_LR_LOW_AUTH_CONTRACT_RECOVERY.md`, commit `79167c685ec9a27d642baafc944fab5cfe31cbe5`

The previous TASK04 authorization at `7aefd1133a51a78bf97a6529ba39101a4d1373bb` is retired for execution and must not be reused.

Continue without waiting for another Supervisor response through Protocol 165's **model-free** Gates A/B/C:
1. reverse-fetch/hash-verify the repaired launcher/test/protocol;
2. run the pinned model-free TASK04 suite;
3. refresh/reseal only the execution bundle/inventory mechanically required by the repair;
4. prove LR configs, train Parquet, seed map, endpoint manifest, TASK03 trainer, and model-loader inputs remain frozen;
5. perform a fresh live server GPU/process/disk/hash audit.

If and only if those gates pass and projected free disk remains >=1.1 TB, create a **new LR-LOW-only** authorization payload `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`, bind it to the repaired launcher/bundle and fresh audit, commit it to main, reverse-fetch exact bytes, copy those exact bytes to the required server status path, and verify SHA256.

After that distinct V2 authorization is fully verified, execute exactly one LR-LOW launch (LR=5e-7, seed17, fresh Qwen3-8B, 10 updates, 160 fresh canonical training rollouts, final-only U10). Then apply the Protocol 164 metadata-only compatibility-copy path and exactly one frozen 40-key endpoint evaluation. Seal and reverse-verify LR-LOW.

Any new gate failure after V2 authorization is a hard stop; do not issue another authorization automatically.

**LR-HIGH remains unauthorized.** Do not start it after LR-LOW automatically. Report/seal LR-LOW first, refresh disk/time/resource budget, then wait for/record a separate LR-HIGH authorization.

All other prohibitions remain: no TASK03 rerun, no LR=5e-6, extra seed, LoRA/framework, Hindsight/RLSD/SFT/flagship, Batch3, blind, Terminal-Bench, cleanup, retry, or resume.

## 2026-09-30 Protocol165 Gates A/B/C status

Fetched and fast-forwarded the clean local checkout to authoritative GitHub
main `d532617ffcc2b90b5c94acf88047a1a0bfc41d06`. The source/test and the
remote pinned-Python regression suite passed Gate A:
- repaired launcher and regression test are from main commits
  `50f68bff927c9094179fe2c2273f976ea16abf7a` and
  `d4876f61978b13236d15bbfd8a3d4eebe7d7b3fa`;
- 25 transferred tracked files matched their main-source SHA256 values;
- TASK04 model-free suite passed 19/19 locally and 19/19 on the server's
  pinned Python 3.12.14. The stable-bundle test first exposed a missing
  model-free verifier dependency (18/19); the exact verifier from main was
  added to the bundle and the complete stable-bundle suite then passed 19/19.
  No scientific inputs/configs changed.
- Gate A record:
  `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_auth_schema_repair_gate_a.json`.

Gate B refreshed only the stable execution bundle's repaired launcher,
regression test, and required model-free live-verifier dependency. The 16
remaining baseline files match the Protocol 163/164 bundle inventory; the
three overlays match their main-source hashes. The composite 19-file inventory
is `task04_execution_bundle_165_sha256.json`; server comparison passed 19/19,
zero mismatches. Frozen configs, training Parquet, seed map, manifests,
TASK03 trainer, and model-loader inputs were not rebuilt or edited.

Gate C fresh live model-free audit passed on `lh4090-node031` at
`2026-09-30T05:03:50.428618+00:00`. All 11 frozen source hashes, 12 Qwen3-8B
loader files (16,397,431,693 bytes), six derived artifacts, and the 40-row
TASK03 first-ten-update prefix passed. The 10-update/160-rollout schedule and
1,280 unique rollout seeds matched. All eight RTX 4090s were at 0 MiB; no
NVIDIA compute process or TASK03/TASK04 run was active; all eight candidate
output roots were absent. `/mnt/data` free was `1,544,201,166,848` bytes;
reservation was `409,625,000,000`; projected free was `1,134,576,166,848`,
`34,576,166,848` above the 1.1 TB guard. No model runtime was imported or
instantiated; all model/generation/update/critic/teacher/evaluation counters
were zero. The unrelated AgentWorld proxy remains untouched. Remote and local
audit SHA256 matched:
`e2cc30d9c17aeea5813a427fc6ce87af626768afe339b63216452841d96aab44`.

Gate records are ready to commit and reverse-verify before creating the new
LR-LOW-only V2 authorization. The retired V1 authorization is not reused.
LR-LOW remains unstarted; no V2 authorization has been created yet. After
those records are committed and reverse-verified, create and reverse-verify
one V2 authorization, copy exact bytes to the server, re-hash, then launch
LR-LOW once. LR-HIGH remains unauthorized.


## 2026-09-30 TASK04 V2 authorization-status contract correction

A second pre-model contract mismatch was identified before creating the V2 authorization: Protocol 165 requires status `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`, while the launcher still accepted only retired V1 status `TASK04_MODEL_CALL_AUTHORIZED`. The same launcher also still expected the old two-arm execution order, which is incompatible with Protocol 165's LR-LOW-only V2 scope.

The narrow engineering correction is now on main:
- `10f34b89a3c3987084a46b714c616b4c28437064`: launcher accepts only `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`, explicitly rejects LR-HIGH, and requires `execution_order == ["LR-LOW"]`;
- `12aebea8b88720394b7332064c35c59633e8a235`: regression coverage verifies V2-only status, LOW-only sequencing, retired V1 rejection, and the prior nested-field fixes;
- Protocol 165 addendum commit `bc6cdb416d1598405cd62069ed9f22afa2249b9b`.

The Gates A/B/C seal at `4b99f2f9f574b52c5b026fd89dd745a2c8ca912a` remains valid historical model-free evidence but is **not sufficient to authorize launch after launcher bytes changed**. Re-run the affected model-free verification against current main:
1. reverse-fetch/hash-verify launcher/test/protocol;
2. run full pinned model-free suite;
3. refresh/reseal stable execution bundle and inventory with current launcher/test/support files;
4. prove all scientific configs/data/seed/endpoint/trainer/model-loader inputs remain byte-identical;
5. run a fresh live GPU/process/disk/hash audit.

Only after the refreshed evidence is committed and reverse-verified may a new LR-LOW-only V2 authorization be created. It must use:
- status `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2`;
- `execution_order: ["LR-LOW"]`;
- only the LR-LOW arm;
- nested one-shot fields required by Protocol 165;
- bindings to the repaired launcher SHA, refreshed bundle inventory, fresh live audit, frozen premodel/task03/endpoint manifests.

Then sync/hash the exact V2 bytes on the server and launch LR-LOW exactly once. No automatic third authorization after any subsequent hard gate failure.

LR-HIGH remains unauthorized and must not be present in the V2 payload.

## 2026-09-30 TASK04 V2 re-seal Gates A/B — 0e00368

Authoritative GitHub `main` was verified at `0e00368fd0605b7eec809af7cb7803bfe55a2a11`; it already contains the V2-only, LR-LOW-only launcher and regression test. No additional code/protocol repair was made.

Gate A passed against those exact current-main bytes:
- local model-free suite: 19/19;
- remote pinned Python 3.12.14 suite: 19/19;
- latest-main Git blob identities match for CURRENT_TASK, Protocol 165, launcher, and regression test;
- isolated remote staging root: `/mnt/data/ywj/formal_v23_task04_auth165_gateA_0e00368`;
- the first isolated-stage run lacked the frozen TASK03 evidence root; rerunning with the test's supported `TASK04_TASK03_EVIDENCE_ROOT` pointed to the existing frozen source made the complete suite pass. No source/test failure was observed.
- Gate A record: `task04_v2_auth_contract_gate_a_0e00368.json`.

Gate B passed after updating only the stable execution bundle's launcher and test to exact main bytes. The live bundle inventory check passed 19/19: 16 baseline files unchanged and three source overlays bound, zero mismatches. Scientific configurations, data, seeds, endpoint, trainer, and model-loader inputs remain unchanged. The inventory is `task04_execution_bundle_0e00368_sha256.json`.

Gate C passed against the resealed bundle on `lh4090-node031` at `2026-09-30T05:44:42.655709+00:00`. The fresh audit verified all 11 frozen source hashes, 12 Qwen3-8B loader files (16,397,431,693 bytes), six derived artifacts, 40 exact TASK03-prefix rows, 10 updates / 160 trajectories, and 1,280 unique request/turn seeds. All eight RTX 4090s were at 0 MiB; compute-app and TASK03/TASK04 run scans were empty; all eight candidate output roots were absent. `/mnt/data` free was `1,544,200,290,304` bytes; reservation was `409,625,000,000`; projected free was `1,134,575,290,304`, `34,575,290,304` above the 1.1 TB guard. No model runtime was imported or instantiated. The audit is `task04_live_model_free_prelaunch_audit_0e00368.json`, SHA256 `fd2cb3cfe795c4be946b82630e9aa74ae0e632c7c7e0d7b39e1a0bc58e974133`.

Gate A/B/C evidence has been committed and reverse-fetched/hash-verified from GitHub main at `d9e8ee20ea566f948ba4167c985da65f41f7084f` and `77fb75899ef118bef3cbad585c9d42f09c4a7e9f`. A V2 authorization payload is prepared locally but not committed or server-synced. LR-LOW outputs and TASK04 processes remain absent; model/generation/update/critic/teacher/evaluation counters remain zero. Do not launch until the V2 payload is committed, reverse-verified, copied to the frozen runtime auth slot, and SHA-verified. LR-HIGH remains unauthorized.

## 2026-09-30 TASK04 LR-LOW V2 authorization prepared

Gates A/B/C are committed and reverse-verified on main (`d9e8ee20ea566f948ba4167c985da65f41f7084f` and `77fb75899ef118bef3cbad585c9d42f09c4a7e9f`). A new V2 authorization payload has been prepared at `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V2.json`, SHA256 `eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994`.

The payload authorizes exactly one fresh LR-LOW run only: pristine Qwen3-8B, seed17, LR `5e-7`, 10 updates, 160 fresh training rollouts, final-only U10 export, and one later frozen 40-key endpoint. `execution_order` is exactly `["LR-LOW"]`; `arms` contains only LR-LOW; all three nested one-shot prohibitions are true. Its bindings cover the current launcher, 19-file execution-bundle inventory, TASK04 premodel manifest, fresh Gate C audit, walltime forecast, TASK03 source manifest, endpoint manifest, and Gate A evidence. LR-HIGH is absent and remains unauthorized.

Before using the launcher, commit and reverse-verify this authorization. The frozen launcher reads the runtime auth slot at `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/TASK04_MODEL_CALL_AUTHORIZED.json`; that slot currently contains the retired V1 bytes (SHA256 `4b6ac8676549083a19dafa63f2f9d9c772518aaad1583430a3ea2772608d261e`). Preserve those exact bytes to a new retired-V1 archive path and verify its hash before copying the exact V2 bytes into the launcher’s runtime slot. Verify the V2 SHA there; only then invoke LR-LOW once. Never reuse V1 bytes. No V2 server copy or model call has occurred yet; current counters remain zero. Any launch gate failure is a hard stop with no new authorization/retry. LR-HIGH remains unauthorized.

## TASK04 LR-LOW V2 one-shot attempt — HARD STOP (2026-09-30)

The single V2-authorized LR-LOW launch was dispatched once on `lh4090-node031` using fresh Qwen3-8B, seed17, LR=`5e-7`. The V2 runtime authorization SHA256 was `eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994`; retired V1 bytes remain preserved at the server archive path with SHA256 `4b6ac8676549083a19dafa63f2f9d9c772518aaad1583430a3ea2772608d261e`.

The launcher's fresh resource gate passed. The run generated **16/160** fresh reward rollouts with **99** target-model generation-request attempts (batch mean raw reward 0.50; pass@4 0.75), then recorded exactly **one** finite successful optimizer event at global_step 1 (8-step accumulation; raw_grad_norm 143893.625). Critic model calls=0; teacher forwards=0.

The runner then exited **1** at the shared trainer checkpoint guard: LR-LOW resolved config has `checkpoint_steps=[10]`, while the reused TASK03 contract fixes `MILESTONE_STEPS=(5,10,20)`; `_save_task03_milestone_if_due()` raised `RuntimeError: TASK03 checkpoint schedule changed: (10,)` after policy_train/global_step 1 and before any checkpoint decision/save. No checkpoint or export was produced; the 10-update training is incomplete. This is an engineering/config-contract hard stop, not an LR efficacy result.

Per Protocol 165, the one-shot attempt is closed: **no retry/resume, no endpoint, no LR-HIGH, and no third authorization**. The raw run artifacts remain on the server under `/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01/runs/lr_low`; no cleanup occurred. Their hashes, exact counters, and failure evidence are indexed in [the one-shot result record](../docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/task04_lr_low_v2_one_shot_hard_stop_20260930.json) (Git blob `5e3b36a496af9f5a3766aafe9749cb5e2238b8a4`). After exit, no matching TASK03/TASK04 process remained and all eight GPUs were at 0 MiB.

LR-HIGH and all other follow-on experiments remain unauthorized. Any future run would require a new explicit authorization and a separately reviewed engineering repair; do not resume this run.


## 2026-09-30 TASK04 LR-LOW U1 hard stop → Protocol 166 recovery

The V2 LR-LOW one-shot run is closed as an engineering failure, not a scientific LR result. It completed 16/160 canonical training rollouts, 99 generation-request attempts, and exactly one finite optimizer update, then hard-stopped before any checkpoint/export or endpoint because the effective runtime checkpoint contract was TASK03 `MILESTONE_STEPS=(5,10,20)` while the TASK04 resolved config froze `checkpoint_steps=[10]`.

Evidence is sealed at main commit `ed75b989f6134df3b655e51ca16b67f4577b6620`. The failed run must remain untouched and excluded from efficacy comparisons. No resume is allowed.

The root-cause class is the shadowed `task03_optimizer_contract` module name used by the frozen trainer at two runtime import sites. Protocol 164's final-only intent remains valid, but its module-shadowing implementation is retired for LR-LOW.

A new narrow engineering recovery is defined by `docs/166_TASK04_LR_LOW_FINAL_ONLY_CONTRACT_RECOVERY.md`.

Implementation already on main before this status:
- unique LR-LOW contract module: `3d3941a87512039872fab3bf07e904ab9f9da412`;
- bootstrap exact-two import-name rewrite: `f855805eaea2fb9d325c7cb061f6cd2abaeb0283`;
- model-free regression coverage: `55984477ef6e652f3498db095f2114a31a3e58e5`;
- Protocol 166: `3f6fcd0b5eeaa4802d9c914760b060ccc76feb10`.

Continue without waiting for another Supervisor response through Protocol 166 Gates A-C only:
1. reverse-fetch/hash-verify current main;
2. run the full pinned TASK04 model-free suite;
3. prove the frozen TASK03 trainer differs in compatibility bytes only by exactly two imports from `task03_optimizer_contract` to uniquely named `task04_lr_low_optimizer_contract`;
4. prove the unique module resolves to `MILESTONE_STEPS=(10,)` and `FUTURE_ARM_PAIRS=1` even with TASK03 runtime earlier on `PYTHONPATH`;
5. create a fresh LR-LOW recovery namespace/config with only operational path/run-label differences from the frozen LR-LOW scientific config;
6. build/reseal a recovery launcher and execution bundle that accepts only a future V3 authorization and never reuses the failed `runs/lr_low` paths;
7. perform a fresh host/GPU/process/disk/hash audit and preserve the full >=1.1 TB guard without cleanup;
8. commit and reverse-verify all Gate A-C evidence.

Only after Gates A-C pass may a new authorization `TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3` be created and reverse-verified. It must bind the repaired bootstrap, unique contract, recovery config, recovery launcher/bundle, frozen data/seed/endpoint hashes, exact fresh resource audit, and unique recovery output roots.

After that distinct V3 authorization is verified, exactly one fresh replacement LR-LOW run from pristine Qwen3-8B is allowed: LR=5e-7, seed17, same N20 first-ten-update schedule and seeds, 10 successful updates, 160/160 fresh rollouts, final-only U10 checkpoint/export, then one metadata-only compatibility copy and one frozen 40-key endpoint.

The failed V2 U1 run is never resumed or merged into this replacement. Any hard gate failure after V3 launch stops execution; do not automatically issue V4.

**LR-HIGH remains unauthorized.** No HIGH, extra LR/seed, TASK03 rerun, LoRA/framework, Hindsight/RLSD/SFT/flagship, Batch3, blind, Terminal-Bench, retry/resume, or cleanup is allowed.

## 2026-09-30 Protocol166 Gates A-C passed; V3 only after evidence reverse-verification

The exact Protocol166 source bundle is pinned to code commit
`c78716fc046107efc8a775f1f4752ca9a4c7d8bc`, which was fetched back from
GitHub `main` before transfer. Its 49-file execution inventory is
`task04_execution_bundle_recovery166_final_sha256.json`, SHA256
`e5acc37f8a2906106b07ef8784e3c7d0ef3d1f68b5106179dd426ec0e85f1fd8`.
The pinned Python 3.12.14 server suite passed 31/31 at
`/mnt/data/ywj/formal_v23_task04_execution_bundle_recovery166_c06f91a`.
This includes exact-two-import replacement/byte-diff proof, unique contract
resolution with TASK03 runtime earlier on `PYTHONPATH`, `(10,)` final-only
milestone and one future arm-pair reservation, plus rejection of V1/V2 auth.
See `task04_recovery166_gate_a.json`.

Gate B rebuilt the recovery config from the frozen base config. The exact
seven-path operational JSON-pointer diff and both file hashes match the
committed config/diff; LR=`5e-7`, seed17, Qwen3-8B, H8, 4 rollouts/prompt,
10 updates, 160 rollouts, final-only U10, and no resume are unchanged. See
`task04_recovery166_gate_b.json`.

Gate C passed on `lh4090-node031` at
`2026-09-30T11:06:07.117319+00:00`. It verified all 11 frozen source hashes,
the 12-file/16,397,431,693-byte model-loader identity, six derived artifacts,
the exact 40-row TASK03 prefix, the complete 49-file bundle inventory, and
all nine V2 raw artifacts without modification. All six recovery output/auth
paths were absent; all eight RTX 4090s were at 0 MiB; compute-app and
TASK03/TASK04 process scans were empty. `/mnt/data` free was
1,544,191,455,232 bytes; the frozen reservation was 409,625,000,000 bytes;
projected free was 1,134,566,455,232 bytes, 34,566,455,232 bytes above the
1.1 TB guard. Model/runtime import and instantiation, model calls, generation,
updates, critic, teacher, and evaluation counters were all zero. The live
audit is `status/lr_low_recovery166_live_prelaunch_audit.json`, SHA256
`c9f7ed2238845cb2a9374ca1e9350b550e6a6770d16dd424308bda730e0c0fdf`.

Two earlier model-free Gate C invocations stopped before writing an audit
because the verifier looked for the sealed V2 record/config-diff in the wrong
server-root location. The corrected verifier reads both from the sealed
bundle; the final clean bundle and fresh audit above pass. No V2 artifact was
changed and no model call occurred during either stopped invocation.

Gate A, B, C evidence and this status update are committed together and must
be fetched back from GitHub `main` with every changed blob/hash verified before
creating V3. Only then create and reverse-verify one
`TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3`, copy its exact bytes to the distinct
V3 runtime auth path, verify SHA256, and launch the fresh LR-LOW replacement
once through the Protocol166 recovery launcher. Never resume V2, never use
the old V1/V2 auth slot, and never start LR-HIGH. Any fresh launcher hard gate
failure is terminal; do not issue V4.

## 2026-09-30 Protocol166 V3 authorization prepared

After the Gate A-C evidence commit `0827dd296cc6a8192591517f2f698104d187ebc2`
was fetched back from GitHub main and its tree/hash-checked, the new
LR-LOW-only V3 payload was prepared at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json`.
Its canonical authorization SHA256 is
`eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096`.
The payload binds the exact Protocol166 bootstrap and unique contract, the
49-file bundle inventory, resolved recovery config, frozen Parquet/seed/
endpoint/premodel hashes, TASK03 trainer, and fresh Gate C/disk audit. It
contains only `execution_order=["LR-LOW"]`, LR `5e-7`, fresh Qwen3-8B seed17,
10 updates/160 rollouts, and the three unique recovery output roots. Its
one-shot flags prohibit retry/resume and HIGH.

This V3 payload is authorization for one fresh replacement only. Before
launch, commit it with this update, fetch back from GitHub main and verify the
canonical/raw SHA, copy the exact bytes to the distinct runtime path
`status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V3.json`, verify its SHA, then
invoke the Protocol166 recovery launcher once. Do not resume V2, use the old
V1/V2 auth slot, or launch HIGH. Any launcher hard-gate failure is terminal.

## 2026-09-30 Protocol166 V3 invocation — HARD STOP before model

The single V3 launcher invocation stopped in its fresh resource gate with
`TypeError: projected_free_bytes() takes 2 positional arguments but 3 were
given`. The recovery launcher passed the base-contract three-argument form
to the LR-LOW wrapper, whose frozen signature accepts only two arguments.
This occurred before resource-preflight fsync, fresh run-root creation,
`RUN_STARTED`, trainer/bootstrap invocation, or model initialization.

Read-only postcheck on `lh4090-node031` confirmed the V3 authorization SHA
still matches; run, resource-preflight, endpoint, and compatibility paths are
absent; no TASK03/TASK04 process or NVIDIA compute app is active; all eight
RTX 4090s are at 0 MiB. Model calls, generation requests, optimizer updates,
critic calls, teacher forwards, and evaluations remain zero. `/mnt/data`
free was 1,544,191,410,176 bytes. Full details are sealed in
`status/task04_lr_low_recovery166_v3_prelaunch_hard_stop.json`.

Per Protocol 166, the V3 one-shot authorization is consumed by this hard-stop
invocation. Preserve the V2 and V3 authorization/failure evidence and stop:
**do not rerun the launcher, resume, create V4, or start LR-HIGH**. Any further
attempt requires a new explicit authorization after separate review.

## 2026-09-30 Protocol 167 — model-free resource-gate repair only

This section supersedes the Protocol 166 next-action language above. Current
authoritative starting main is `c0cca5726f62b5c74e18272d2cb64b1b95d919cb`.
The single V3 launcher invocation is consumed and hard-stopped before model
behavior on the wrong-arity call to the frozen LOW disk-projection wrapper.
Preserve all V2/V3 records and raw evidence unchanged.

Protocol 167 (`docs/167_TASK04_LR_LOW_MODEL_FREE_RESOURCE_GATE_RECOVERY.md`)
authorizes model-free repair, executable regression, config/bundle reseal,
Gates A/B/C/D, evidence commit, and GitHub reverse verification only.
Unify Gate C, Gate D, and future launcher resource checks through the shared
preflight helper; the LOW wrapper remains the exact two-argument API, with
`MILESTONE_STEPS=(10,)` and `FUTURE_ARM_PAIRS=1`. Do not alter reservation,
guard, estimates, or scientific fields.

After Gates A-D pass, commit and reverse-fetch/hash-verify the evidence, then
stop and report. **Do not create/install/consume V4 authorization; do not
launch LR-LOW or any other model work.** No V2 resume, V3 reuse/retry,
LR-HIGH, cleanup, extra seed/LR, blind, Terminal-Bench, or other training or
evaluation is authorized.

## Protocol 167 execution status — 2026-09-30

Protocol167 source repair is committed as
`bb29236cc9695741e519c9dc2ec8234f16226608`; its 65-file execution bundle
inventory is committed as `a15b7e12e9994630456422394c30740f3818abce`.
Gates A-D have passed: pinned model-free suite 41/41; the resource-gate
regression executes the real shared helper and confirms the LOW wrapper's
two-argument call and equivalence to the base projection; Gate B preserves all
scientific fields; fresh remote Gate C and launcher-equivalent Gate D pass.
Five remote Gate A/B/C/D attestations were re-hashed on the server and match
the local evidence byte-for-byte. Evidence/status seal commit
`66e465d621702bce6616631b94738a9b7b3cda23` was pushed and reverse-fetched;
all seven changed file SHA256 values match GitHub `main`.

At the final read-only server check, free bytes were
`1,544,189,825,024`; reserved bytes `409,625,000,000`; projected free bytes
`1,134,564,825,024`; guard `1,100,000,000,000`. All GPUs reported 0 MiB and
no compute processes; an unrelated detached legacy AgentWorld/TerminalBench
starter was observed and left untouched. V2/V3 evidence remains immutable;
the recovery run root and V4 authorization are absent. All model/runtime
counters remain zero.

## 2026-09-30 — separate Supervisor authorization: TASK04 LR-LOW V4

The user supplied a new explicit Supervisor authorization after Protocol 167
closeout. This is the separate authorization required by Protocol 167 and
supersedes its earlier no-V4 boundary only for this exact one-shot scope. The
canonical V4 payload is
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/manifests/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V4.json`,
SHA256 `d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f`.

It binds the sealed Protocol167 package, Gate C/D attestations, frozen N20
inputs and unique recovery167 roots; scope is LR-LOW only, `5e-7`, pristine
Qwen3-8B, seed17, 10 updates, 160 fresh rollouts and one frozen 40-key
endpoint. Resume/retry, HIGH and any other training/evaluation remain
forbidden. Commit and reverse-verify this payload, install/hash-verify the
exact bytes at the distinct server V4 auth path, then perform the prescribed
final read-only checks. If all pass, invoke the Protocol167 launcher exactly
once. Any hard gate failure is terminal: preserve evidence and do not retry,
resume, or create V5. After the single run, complete only the authorized U10
export, compatibility copy, frozen endpoint, and result seal; then stop.

## 2026-09-30 — V4 single launcher attempt hard-stopped before model work

V4 authorization commit `b0df52c5cd4e19c23cf7fe528e2b5312ddfee0ec` and
payload SHA256 `d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f`
were reverse-verified, and the exact bytes were installed at the distinct
server V4 auth path. The single authorized SSH launcher command returned
exit 1 with `Connection to 120.221.130.26 closed.` and no launcher output.
Postchecks found no recovery resource-preflight file, run root, `RUN_STARTED`,
runner log, exit record, TASK03/TASK04 process, or NVIDIA compute process;
all GPU memory remained 0 MiB. Thus no model behavior is evidenced. Because
this is a one-shot authorization, conservatively treat its launch slot as
spent: do not invoke the launcher again, do not resume, and do not create V5.
Preserve the V4 auth and hard-stop record; stop pending any new explicit
Supervisor authorization. Full postcheck and immutable V2/V3 verification:
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery167_v4_launcher_transport_hard_stop.json`.

## 2026-09-30 — Protocol 169 transport-safe recovery (model-free only)

Current authoritative starting `main` is `a009cbd662e24d7a81659978bb05bcae4d2f70d4`.
V4 remains retired; its only SSH launcher invocation ended before any
scientific process or model activity. Preserve V2/V3/V4 authorizations and
hard-stop evidence unchanged.

Execute only `docs/169_TASK04_LR_LOW_TRANSPORT_SAFE_DISPATCH_RECOVERY.md`:

1. Implement and test the stdlib-only, idempotent detached dispatcher/wrapper
   and the future V5-only authorization contract. The remote exclusive
   `DISPATCH_CLAIM` is the conservative acceptance/consumption boundary;
   `DISPATCH_ACCEPTED.json` is written by the detached wrapper before any
   future launcher. An existing claim, fixed session, receipt, resource
   preflight, `RUN_STARTED`, output root, or matching process blocks all
   duplicate dispatches.
2. Pass Gates A and B, reseal the Git-bound bundle, and freshly pass Gate C
   on `lh4090-node031` without cleanup. Leave unrelated processes/sessions
   untouched.
3. Pass Gate D and both Gate E transport canaries using actual SSH. The
   canaries may run only a harmless stdlib operation; no scientific runtime
   is allowed.
4. Commit all Protocol169 evidence, reverse-fetch from GitHub `main`, and
   verify hashes. Then stop and report.

The first 83-file remote Gate A package attempt ran 65 tests and had 7
errors because the exact frozen TASK03 test-input dependency files were not
included. This is a bundle-closure repair, not a scientific/runtime failure.
Its full runner JSON is preserved at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery169_gate_a_initial_raw_output.json`
(SHA256 `9031c26fda01b5ad0a911e67fb4d4397d15ee7d978c8f5e6cd7d7eeb85383dd0`).
Preserve the first remote package and its original inventory/attestation;
create a new versioned isolated transfer root with the six test-input files
bound in a new inventory, then rerun Gate A there. Do not overwrite the first
attempt or mistake it for a Gate A pass.

Before the canaries, source review found a stale dispatcher status label that
reported tmux creation as the acceptance boundary. The actual protocol
boundary is the exclusive fsynced `DISPATCH_CLAIM` created before tmux. The
label and regression are corrected; previous dependency-closure A/B passes
are retained as historical, and A/B/C must pass again on this corrected
source before any Gate D/E canary.

Use only corrected-source root
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_d622_claim_boundary_20260930`
with inventory `task04_execution_bundle_recovery169_claim_boundary_sha256.json`.
The earlier transfer roots remain preserved and must not dispatch Gate D/E.

The first Gate E case-1 controller polled the wrapper's later
`DISPATCH_ACCEPTED` marker rather than the earlier remote acceptance claim.
It timed out and terminated only the local SSH client; a subsequent
read-only query confirmed no claim/session/marker/process, so the canary was
not remotely accepted. Preserve that attempt. The corrected controller polls
`DISPATCH_CLAIM`, records early-exit diagnostics, and may retry that same
model-free canary identity only while remote acceptance evidence remains
absent. Re-run A/B/C on the corrected bundle before canary work.
The pre-acceptance attempt/query record is preserved at
`docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/task04_lr_low_recovery169_gate_e_case1_preaccept_attempt.json`.
Re-run Gate D using canary identity `gate_d_normal_dispatch_claim_boundary_v2`
and a separate output directory; do not reuse/overwrite the earlier D record.
The claim-observer bundle root is
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_claim_observer_20260930`
with inventory `task04_execution_bundle_recovery169_claim_observer_sha256.json`.

The claim-observer Gate C attempt found the already-completed historical
`gate_d_normal_dispatch` canary and stopped because its audit incorrectly
required the whole canary status root to be absent. Preserve that completed
Gate D evidence; do not rerun or remove it. Protocol169 now permits a narrow
model-free Gate C correction: accept only that exact historical child after
comparing all four remote markers to the sealed Gate D record, verifying
`execution_count=1`, stdlib-only completion, zero model counters, and absent
session/process. All unknown or changed canary state and any pending Gate D v2
or Gate E canary state must still fail closed. Reseal source/inventory in a
new isolated transfer root `/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_c_history_20260930`
using inventory `task04_execution_bundle_recovery169_gate_c_history_sha256.json`,
rerun Gates A/B/C, then continue the already authorized model-free Gate D v2
and Gate E canaries. V5 remains unauthorized.

Gate D v2 then passed once (one session, one execution, duplicate query-only).
Gate E case 1 initially returned `ALREADY_ACCEPTED` with a lone
`matching_process` blocker while its concurrent remote status query carried
the same identity hash. The independent follow-up found no E1 directory,
claim/marker, matching tmux session, or wrapper process; therefore no remote
acceptance occurred. Preserve this pre-accept transport attempt. The likely
defect is substring-based process matching mistaking the concurrent status
query for the wrapper. Fix it to match the exact wrapper argv and exact mode/
identity flags, add regression tests, and update Gate C to accept only the
two completed sealed Gate D canaries (D1 and D2) while rejecting all unknown
state and any E1/E2 state/session. Seal a new bundle under
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_e_process_match_20260930`
with inventory `task04_execution_bundle_recovery169_gate_e_process_match_sha256.json`;
rerun A/B/C, then retry the same E1 transport identity only because the
read-only audit confirmed it was never accepted, and run E2 once. D is not
rerun. V5 remains unauthorized.

One model-free Gate C command was initially routed through the Protocol167
preflight wrapper with a Protocol169 inventory argument and exited on the
inventory schema check before running the host audit or writing an attestation.
The correct Protocol169 host-audit entry point was then run and passed; the
misrouted invocation changed no remote state and caused no model/runtime
activity.

This task does **not** authorize creation or installation of
`TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5`, a V5 scientific launcher, Qwen/model
loading, generation, optimizer updates, endpoint/evaluation, LR-HIGH, resume,
retry of V2/V3/V4, cleanup, or any other experiment. Do not invoke the V4 or
Protocol167 scientific launcher. Expected model-related counts throughout
Protocol169 are all zero.

## 2026-09-30 — Protocol 169 Gates A–E final closeout (model-free only)

Protocol169 Gates A–E passed on the corrected, isolated bundle rooted at
`/mnt/data/ywj/formal_v23_task04_transport169/reseal_protocol169_gate_e_process_match_20260930`.
Source repair was committed and reverse-verified at
`a2e1a9880ec8d2e21cee36e824e0b966e26f9c4a`; the 106-file bundle inventory
was committed and reverse-verified at
`2fe958d84fb9c9bca19ce4467811b80b7ee9086a` (inventory SHA256
`1fdc8a5887cbc9b1da568375f69540e867d81ea032910bf3d4aa87ac3668b053`).

- Gate A: PASS, 74/74 pinned model-free tests, 0 failures, Python 3.12.14
  on `lh4090-node031`. Attestation SHA256:
  `183bdb3fc3cb9eeaa0ee24e063f47ac04830d2cd4127aebf8ff9dfc4260f1500f`.
- Gate B: PASS, all 106 inventory files verified; Qwen3-8B, LR `5e-7`,
  seed17, H8, 4 rollouts/task, 10 updates, 160 training rollouts,
  final-only U10, and no-resume are unchanged. Endpoint manifest SHA256 is
  `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`;
  config-diff SHA256 is
  `56fbf553e769a264f31f5f58ada8379559787670b22545f93f1b690dbb41703d`.
  Attestation SHA256:
  `392ea8869665c00487c7ad8c15386183967793dc5cdcedb55f516d327ef31ec1`.
- Gate C: PASS, fresh live audit at `2026-09-30T14:39:22Z`. Free bytes
  `1544175902720`; reservation `409625000000`; projected free
  `1134550902720`; guard `1100000000000` (margin `34550902720`). Eight
  RTX4090s idle; no compute apps or TASK03/TASK04 processes; V5 paths absent;
  no cleanup. Attestation SHA256:
  `59219d83f73c945c6cb2be38716080a6fc3a8158868ef3a21f9cd61fa98d955c`.
- Gate D: both distinct normal-canary records are preserved and pass with
  exactly one detached session and one `stdlib_sleep_only` execution each;
  duplicate dispatches were query-only. D1 record SHA256
  `58ac154077d8fbd6023044697349060eaf0ec04461e3c558bf97f3165c832ed2`;
  D2 record SHA256
  `0352fc317064b7d8ffd77cf5ba895b23128f5bea168d5c65e732d73bdc8013a4`.
- Gate E1: PASS, remote acceptance survived intentional client disconnect;
  reconnect found the same completed state and duplicate dispatch was
  `ALREADY_ACCEPTED`, with one execution. Record SHA256
  `7faad5dafea74a5ef21bd2204a6eee5d114299d75994aad7bebf9683f0afb07d`.
- Gate E2: PASS, a pre-accept SSH transport failure left no remote state;
  retrying that same transport identity then completed exactly once, and a
  duplicate was blocked. This was a model-free transport retry, not a
  scientific retry. Record SHA256
  `436332cf3a0ada98e50ec6ad1f57b512f546f0494e621a1b70260ca858eade08`.

The independently reread remote E1/E2 marker bytes match their sealed records.
Their respective `DISPATCH_CLAIM`, `DISPATCH_ACCEPTED`, `LAUNCHER_ENTERED`,
and `CANARY_COMPLETE` SHA256s are preserved in the corresponding Gate E
attestations. The initial E1 false-positive process match was preserved; a
read-only follow-up confirmed it had no remote acceptance, after which only
the same unaccepted model-free canary identity was retried.

Post-E read-only host snapshot at `2026-09-30T14:41:43Z`: `/mnt/data` free
`1544175853568` bytes; using the same frozen reservation, projected free is
`1134550853568` bytes, still `34550853568` bytes above the 1.1 TB guard. All
eight RTX4090s showed 0 MiB allocated, NVIDIA compute-process listing and
TASK03/TASK04/recovery169 process scan were empty, and the only tmux session
was the unrelated `docker_registry_proxy_20260901`, left untouched. V5
authorization and output roots remain absent.

Immutable prior evidence remains bound by Gate C: V2 authorization evidence
`eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994`, V3
authorization evidence `eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096`
and V3 hard-stop `ecf39f12dd59a5c1445f806eab3c626d8634f64a604599dd8122925666d4d97b`,
and retired V4 authorization `d8f4dff854cc2aa8b4c1f975c3e4244019fe7423f14f3538cb0bf5848a8b640f`
and V4 hard-stop `540f11b234658bdd0459eace45e33ba6860c8bd71f0c088ad1acb6786ca30b26`.

All Protocol169 model-related counters are zero: model calls 0, generation 0,
optimizer updates 0, critic 0, teacher 0, evaluation 0, and no checkpoint or
export. Commit the Gate A/B/C attestations, D/E evidence, and this closeout;
reverse-fetch from GitHub `main`, verify every changed blob/hash, then stop.
Do not create/install V5 authorization or launcher and do not start any
scientific run without a separate future authorization.

## 2026-09-30 — Protocol 170 authorized scope

Starting `main` is `2509a0ca0a6118e2588ccc9f11107440ee08d505`. Execute only
`docs/170_TASK04_LR_LOW_V5_TRANSPORT_BRIDGE_MODEL_FREE.md`: implement the
model-free V5 operational config/launcher bridge, strict V5 dispatcher and
wrapper integration, isolated synthetic-auth fixture/fake executor, tests,
bundle reseal, and Gates A–E. Keep `V5_EXECUTION_ENABLED = False`; do not
create/install a real V5 authorization or execute any scientific path. The
fixture must use a namespace separate from official V5 auth/output roots and
be rejected by the real authorization validator. After evidence is committed
and reverse-verified from GitHub `main`, stop. Preserve the two untracked
Recovery166 inventory files; do not stage or alter them.

### Protocol170 Gates A–E closeout (2026-10-01)

All authorized Protocol170 work is complete; do not create/install V5 auth,
enable the V5 switch, or launch any scientific path. The implementation/source
bundle is sealed by commits `7706abe706e239818ee76ee4558193928cc8fd7c`
(Protocol170 V5 bridge) and `fcd04e0cf77f9b2269ed7314bdfde4998ee5d2ec`
(inventory); the marker-timestamp evidence clarification is in
`fefddfacdd54bd1f0e0c147130483cec133f2267`.

- **Gate A:** the pinned `lh4090-node031` Python 3.12.14 suite passed 85/85
  on the sealed bundle (attestation SHA256
  `794f468524357cf7e6dc2904b1ebc1f0268560a740e02b48d1f42be3578c9a7e`).
  After correcting the audit-only `mtime_ns` uniqueness assumption, the
  updated full suite again passed 85/85 (attestation SHA256
  `73930bbb0d6d757d9d5a32c4aa77f39cec92d24353f549b5d48b544d173fe444`).
- **Gate B:** exact bundle/config verification passed: source commit
  `7706abe706e239818ee76ee4558193928cc8fd7c`, 1,865 inventoried files,
  inventory SHA256
  `5a22e51e79846a93eaec986b8bb27676904bfde21bc4cd5c8b8c392a6b4fa79b`.
  Resolved config SHA256 is
  `0b5962097f843612ddce74b256ba41086d3f2f86786451169ff12b567ea15031`;
  only the seven allowlisted operational output paths/labels differ from the
  frozen Recovery167 config. Qwen3-8B, LR=5e-7, seed17, data, H8, four
  rollouts, ten updates, final-only U10, and no-resume semantics are unchanged.
- **Gate C:** fresh pre-canary host audit passed (attestation SHA256
  `ed5aff50df5b6b146d9d7d9b8a837fca39bb6985975a1deb6ace33f851c616f2`).
  At audit time free bytes were `1544108916736`; reservation
  `409625000000`; projected free `1134483916736`, above the
  `1100000000000` guard. All eight RTX4090s were idle; no NVIDIA compute or
  TASK03/TASK04 process was present. Only the unrelated
  `docker_registry_proxy_20260901` tmux session was observed and left alone.
  V2/V3/V4 immutable evidence hashes were verified unchanged.
- **Gate D:** one detached synthetic-auth fixture session and exactly one
  stdlib fake execution; duplicate dispatch returned query-only
  `ALREADY_ACCEPTED`. Attestation SHA256
  `6f6864b02e58127ac01aac9ce13ea1102a6ed986b5d4e08d94f87d3962e7419b`.
  The first local checker stopped after observing the completed remote fixture
  because it incorrectly required distinct `mtime_ns` for every adjacent
  marker. No accepted fixture was relaunched: follow-up was read-only status
  plus a duplicate query. Equal adjacent timestamps are now handled as
  nondecreasing filesystem times, cross-checked against the hash-bound
  dispatcher/wrapper source call order. The original pre-accept no-state
  assertion had passed before the first claim.
- **Gate E:** client disconnect after durable claim, reconnect to the same
  completed state, one execution, duplicate blocked; the separate synthetic
  post-accept executor exit 23 was recorded once and could not be retried.
  Attestation SHA256
  `f10b664484ab74e14ea01d9e3af718edb5466f14e68bfb0c7f339e150a83a00b`.
- **Post-Gate-E read-only host snapshot:** `2026-09-30T16:12:51Z`; free
  `1544042139648`, projected `1134417139648` (still above the 1.1 TB guard);
  8/8 GPUs at 0 MiB, no NVIDIA compute/TASK03/TASK04 process, no official V5
  auth/output roots, and only the unrelated proxy tmux session. Snapshot SHA256
  `2020360eaaeb15bcabb36113c6cd30650adda44895b5fffa465b66e84f0a0ac0`.

Gate files are under `docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/status/`.
Across all attestations and the postflight snapshot, model calls, generation,
optimizer updates, critic calls, teacher forwards, and evaluation are all zero;
no checkpoint/export was created. `V5_EXECUTION_ENABLED` remains `False` in
the contract, dispatcher, wrapper, and launcher. Do not resume V2/V3/V4 or
start V5/HIGH without a separate future authorization.

Next: commit only this closeout and Protocol170 Gate A/B/C/D/E evidence, push
the branch as a fast-forward to `main` only if its base is still the recorded
starting commit, then reverse-fetch `main` and verify every changed blob/SHA.
Never stage or alter the two untracked Recovery166 inventory files. Stop after
GitHub reverse verification.

## 2026-10-01 — Protocol171 real-path model-free qualification

The Protocol170 closeout above is historical and immutable. Its source-level
real-path review found two operational gaps: the real scientific launcher must
accept the exact already-created, auth-bound three-marker V5 dispatch state
while keeping scientific output paths absent; and the trainer environment
must restore the exact ordered Protocol167/V4 Python/runtime environment. The
scope is now Protocol171 only:
`docs/171_TASK04_LR_LOW_V5_REAL_PATH_MODEL_FREE_QUALIFICATION.md`.

Starting main is `df1a1c3f9c2d94ccb98d697ff356f713d6b33347`. Repair and test the
shared real-path marker validator, bind both shell and Python launcher hashes
through dispatcher/wrapper markers, restore one shared frozen runtime env
builder, and preserve future operational runner/GPU/exit evidence. Keep the
existing seven Protocol170 config pointers and every scientific input exactly
unchanged; do not create or install any real V5 authorization.

Execute only Protocol171 Gates A–E: full pinned Python 3.12.14 test suite;
bundle/config/runtime parity reseal; real-shaped marker state in an isolated
synthetic Gate C namespace through the exact launcher validator; exact
Python/PYTHONPATH/bootstrap/TASK03 import qualification with no model/runtime
initialization; and a fresh live host/GPU/process/disk plus immutable V2/V3/V4
audit. No cleanup; preserve the unrelated registry-proxy tmux session and the
two untracked Recovery166 inventory files. Commit/push/reverse-verify all
source and evidence against GitHub `main` only while it remains descended from
the Protocol170 baseline.

This scope does **not** authorize V5 authorization creation/installation,
execution-switch enablement, V5 dispatch, Qwen/model loading, generation,
training, optimizer, critic, teacher, endpoint/evaluation, LR-HIGH/V6, resume,
or cleanup. All model counters must remain zero. Once Gates A–E pass and every
changed GitHub blob/SHA has been reverse-verified, report the source/evidence
hashes and stop for separate Supervisor authorization.

### Protocol171 closeout status

The repaired exact-main bundle passed Protocol171 Gates A–E on
`lh4090-node031`; see the execution closeout in
`docs/171_TASK04_LR_LOW_V5_REAL_PATH_MODEL_FREE_QUALIFICATION.md` and the five
status attestations under the TASK04 evidence directory. Gate A: 94/94 pinned
Python 3.12.14 tests. Gate B: 1,887 files, exactly seven operational config
pointers and zero runtime environment differences. Gate C real-path synthetic
preflight PASS. Gate D exact runtime/import qualification PASS. Gate E fresh
host audit PASS with projected free `1134346520512` bytes above the
`1100000000000`-byte guard; eight GPUs idle and no TASK03/TASK04 process.
V2/V3/V4 evidence is unchanged; all model/generation/update/critic/teacher/
evaluation counters remain zero. Preserve the first Gate A failure record and
both untracked Recovery166 manifests. Commit and reverse-verify this closeout
against GitHub `main`, then stop. Protocol171 does not authorize V5 auth
creation/installation, a switch change, V5 dispatch, model loading, training,
evaluation, resume, HIGH/V6, or cleanup; those require separate authorization.

### Protocol171 Gate A platform repair

The first pinned-host Gate A attempt on source `452261d18f84dc4714c259e28e94f08d47fbd3a3` ran 94 tests but had 7 setup errors: the new test hard-coded macOS `/private/tmp`, which is absent on Linux. Preserve its failed attestation; do not overwrite it or call it a pass. Use the platform-default temporary directory, preserve the old inventory as immutable history, and build a separately named requalified inventory for the repaired source before rerunning Gates A–E on a fresh exact-main bundle. This remains model-free Protocol171 work only; all V5/model actions stay unauthorized.

## 2026-10-01 — Protocol172 V5 LR-LOW enablement and one-shot execution

Latest authorized baseline: GitHub `main` at
`2348835fdb3dcbc29484b320154253a21fdeeb76`, with Protocol171 Gates A–E
passed and reverse-verified. The Supervisor has now explicitly authorized
exactly one fresh TASK04 LR-LOW V5 scientific run. Follow
`docs/172_TASK04_LR_LOW_V5_ENABLED_EXECUTION.md`; this supersedes Protocol171
only for V5 enablement/execution.

Permitted source changes are limited to the three V5 switch assignments
(contract, scientific launcher, wrapper) changing `False` to `True`; the
bundle verifier positively requiring all three enabled and checking that the
dispatcher imports/observes the contract switch; and mechanical inventory
filename/status/protocol metadata updates to the new immutable
`task04_execution_bundle_recovery172_v5_enabled_sha256.json`. The sole
additional wrapper launch correction is to pass `--bundle-root` with the
sealed bundle path to the shell launcher, retaining the existing auth-SHA
environment binding and marker order. Do not modify
tests, dispatch/marker logic, validators, authorization schema, runtime env,
trainer/bootstrap, resource projection, scientific config, optimizer,
sampling, data, seed, output roots, or checkpoint logic. Preserve the prior
Protocol171 inventory, all retired V2/V3/V4 evidence, and the two untracked
Recovery166 inventory files.

Create the enabled bundle at the unique
`/mnt/data/ywj/formal_v23_task04_v5_execution_<SOURCE_SHA>/` path, commit and
reverse-verify its inventory, then run only the prescribed pinned-Python
model-free enablement smoke. No additional synthetic transport canary.
Require the three switches and imported dispatcher value True, exact enabled
inventory verification, unchanged zero-diff runtime environment and nine
ordered PYTHONPATH entries, exactly seven pre-existing operational config
pointers, `(10,)` LOW milestone, `FUTURE_ARM_PAIRS=1`, and no torch/Ray/vLLM/
transformers import. Keep all model-related counters zero through this gate.

After smoke PASS, create exactly one canonical
`TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5`, bind it to the enabled bundle and
Protocol169/170/171 evidence, commit/push/reverse-verify its canonical SHA and
exact bytes, and install those bytes at the frozen V5 auth path. Recheck the
host, eight idle RTX4090s, no TASK03/TASK04 process, absent official V5 output
roots, unchanged V2/V3/V4 hashes, and fresh disk projection with the
409625000000-byte reservation and 1100000000000-byte guard. No cleanup.

Then perform one transport-safe V5 dispatch. `DISPATCH_CLAIM` is the durable
consumption boundary. A transport retry is allowed only if independent
read-only verification finds every acceptance signal absent; after any claim,
never dispatch again, resume, or retry. Run only pristine Qwen3-8B, LR `5e-7`,
seed17, H8, four rollouts/prompt, 10 updates/160 fresh rollouts, critic=0,
teacher=0, final-only U10. On training success validate U10 export without
model inference, make and verify the metadata-only compatibility copy, then
run the single frozen 40-trajectory endpoint. Seal either success or accepted
hard-stop evidence to GitHub and reverse-verify. Stop after the result seal;
LR-HIGH/V6, all other training, extra seeds, cleanup, blind, and Terminal-
Bench remain unauthorized.

### Protocol172 pre-claim import repair addendum — 2026-10-01

The prior V5 authorization `83ff7fa93f8028ff6d786f055ab188e548a76b23e291d132fd521be2d346f1e2`
was installed but no `DISPATCH_CLAIM` was created. It is preserved as a
pre-claim superseded authorization and must not be used with changed source.
The relocation copy under `formal_v23_task04_transport170/` passed its
1,894-file inventory and all 23 existing binding checks. Its read-only
launcher preflight exposed that the contract did not export
`V5_DISPATCH_ROOT`; do not dispatch that bundle.

Goal Mode authorizes the narrow pre-claim repair: the Protocol170 contract
exports `V5_DISPATCH_ROOT = TASK04_ROOT / "status/v5_dispatch"`, matching the
unchanged dispatcher; tests cover contract/dispatcher path identity and
model-free imports of dispatcher, wrapper, and launcher. The repaired source
uses a new immutable inventory filename
`task04_execution_bundle_recovery172_v5_enabled_r2_sha256.json`; keep the
original Protocol172 inventory and original relocation bundle unchanged.
Build a unique new source bundle directly under
`/mnt/data/ywj/formal_v23_task04_transport170/protocol172_v5_execution_<SOURCE_SHA>/`,
seal and reverse-verify its inventory, run full pinned-Python model-free
qualification, then compute a replacement LOW-only V5 authorization from
`real_v5_bindings` of that exact bundle. Preserve the previous V5 auth bytes
and GitHub commit; install replacement bytes only after GitHub reverse
verification. Keep all scientific inputs, runtime versions/order, output
roots, and one-shot semantics unchanged.

Do not dispatch until the repaired bundle, replacement authorization, full
pre-dispatch validation, and fresh live host/GPU/process/disk audit all pass.
The sole consumption boundary remains exclusive fsynced `DISPATCH_CLAIM`;
after it appears, no source/auth change, second dispatch, retry, resume, or V6.

### Protocol172 R2 inventory and pinned model-free qualification — 2026-10-01

The repaired source is pinned to `3d9f43c1e18fae2da0caf85088fff5311f92f649`.
Its R2 inventory was committed as
`1b29f64edfc2a07e8c5b33011d3c3f90075692b2`, pushed to `main`, and
reverse-fetched byte-for-byte. Inventory SHA256 is
`6a044b3b22eee2048f12bc66621414f9d206c93b168e8f1e3da2c5c8472608a4`.
The new transport170 materialization verifies all 1,897 inventoried source
files; including the inventory sidecar it contains 1,898 regular files, no
symlinks, and no `__pycache__` additions. The pinned server Python 3.12.14
model-free suite passed 94/94. The enabled smoke passed: all three entrypoint
switches are `True`, the dispatcher observes the contract switch object, the
runtime-environment diff is empty with nine ordered PYTHONPATH entries, the
config has exactly the seven operational-pointer differences, and the LOW
contract is `MILESTONE_STEPS=(10,)`, `FUTURE_ARM_PAIRS=1`. No torch/Ray/vLLM/
transformers imports occurred. These results are recorded in
`status/task04_recovery172_r2_model_free_smoke.json`.

The previous V5 authorization remains untouched and superseded pre-claim
evidence. Next: compute and validate a fresh V5 authorization against all 23
R2 bundle bindings, commit/reverse-verify its uniquely named manifest, then
install those exact bytes only after verifying the original server bytes have
been preserved. No dispatch claim or model/runtime activity exists yet.

### Protocol172 replacement V5 authorization prepared — 2026-10-01

After the R2 model-free smoke passed, a fresh LOW-only V5 authorization was
derived from the exact 23 `real_v5_bindings` of the R2 bundle and validated
against the unchanged Protocol169 authorization contract. The new, uniquely
named evidence artifact is
`manifests/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5_RECOVERY172_R2_20261001.json`.
Its canonical authorization SHA256 is
`78c4f32dedf559f9092f479aae65d39c26c2a37a804099dae15bbb0ea2ba03fe`; raw
file SHA256 is
`11a1d1f83ea46d32618b847de988bb62bd0bf3a22e2cc944be382c37fcac0a4d`.
Compared with the superseded pre-claim V5, exactly two binding values differ:
the R2 inventory SHA and the repaired scientific Python launcher SHA; the
other 21 bindings match. The status/scope remains one LR-LOW arm at `5e-7`,
Qwen3-8B, seed17, H8, 10 updates/160 rollouts, final-only U10, no resume,
and one frozen 40-trajectory endpoint. The prior standard V5 manifest and
the server's existing V5 authorization bytes remain unchanged at this point.

Next: commit/push and reverse-verify this exact new manifest and CURRENT_TASK
record; then preserve the old server authorization under a unique immutable
path, install only the reverse-verified replacement bytes at the official
path, and perform the fresh pre-dispatch read-only validation. No
`DISPATCH_CLAIM` exists and all model/runtime counters remain zero.

### Protocol172 replacement authorization reverse verification — 2026-10-01

The new V5 authorization manifest was committed and reverse-fetched at
`56202184a47ea423cb2bd7da41be65ee46ed2784` (GitHub `main` equals local
HEAD). The exact reverse-fetched bytes have raw SHA256
`11a1d1f83ea46d32618b847de988bb62bd0bf3a22e2cc944be382c37fcac0a4d` and
canonical authorization SHA256
`78c4f32dedf559f9092f479aae65d39c26c2a37a804099dae15bbb0ea2ba03fe`.
On `lh4090-node031`, the pinned Python 3.12.14 validator recomputed all 23
R2 bundle bindings and accepted the exact GitHub bytes; no torch/Ray/vLLM/
transformers imports occurred. The old official server auth still has its
original raw SHA256
`157d2df1d40cf75280e86f3803a94ac61f89431836b0c4a204c550d6221698dd` and
canonical SHA256
`83ff7fa93f8028ff6d786f055ab188e548a76b23e291d132fd521be2d346f1e2`.
It has not yet been replaced; no dispatch claim exists. Next: preserve those
old server bytes under an exclusive immutable archival name, install only
the reverse-verified new bytes at the official V5 path, and run the actual
launcher read-only preflight immediately before the one authorized dispatch.

### Protocol172 fresh pre-claim audit and authorization installation — 2026-10-01

The old official server auth was first preserved without modification at
`status/TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5_SUPERSEDED_PRECLAIM_83ff7fa9.json`
(mode `0444`, raw SHA256 `157d2df1d40cf75280e86f3803a94ac61f89431836b0c4a204c550d6221698dd`,
canonical SHA256 `83ff7fa93f8028ff6d786f055ab188e548a76b23e291d132fd521be2d346f1e2`).
Only then were the exact GitHub-reverse-fetched replacement bytes installed
at the official V5 path; the installed raw/canonical hashes are
`11a1d1f83ea46d32618b847de988bb62bd0bf3a22e2cc944be382c37fcac0a4d` and
`78c4f32dedf559f9092f479aae65d39c26c2a37a804099dae15bbb0ea2ba03fe`.

The fresh read-only launcher audit passed at
`2026-09-30T19:51:22.520679+00:00`; its report is
`status/task04_recovery172_r2_pre_dispatch_audit.json`. It ran the actual
`validate_v5_inputs` against the exact bundle and installed auth, while an
in-memory-only adapter represented the expected pre-claim absence of the
dispatch root/state and asserted every scientific output path absent. This
adapter created no marker. The first direct call without that adapter stopped
at the expected missing-dispatch-root check and wrote nothing. Real dispatch
marker validation remains unchanged and was covered by the 94/94 pinned test
suite; the real launcher invokes it after dispatcher acceptance. The audit
also reverified immutable V2/V3/V4 hashes, eight idle RTX4090s with no compute
process, no TASK03/TASK04 processes or task tmux sessions, and disk:
free `1543762956288`, reservation `409625000000`, projected
`1134137956288`, guard `1100000000000` (margin `34137956288`). The unrelated
`docker_registry_proxy_20260901` session was observed and left untouched.
No cleanup occurred and all model/runtime counters remain zero.

After this audit record is committed/reverse-verified and copied byte-for-byte
to the server, perform one last fresh resource/absence check and the single
authorized V5 dispatch. Do not rerun any preflight that requires post-claim
markers before dispatch; the wrapper/launcher will perform that validation
inside the accepted one-shot session.


## 2026-10-01 — Protocol173: V5 LR-LOW U10 frozen endpoint recovery

The SHA-bound user attachment is stored at
`docs/173_TASK04_V5_LR_LOW_U10_ENDPOINT_RECOVERY.md`. This narrow
authorization supersedes Protocol172's endpoint path hard stop only for one
frozen evaluation of the existing V5 LR-LOW U10 export. Protocol172 training
outputs and dispatch evidence remain immutable.

Permitted: metadata-only compatibility copy; a new recovery wrapper differing
from the pinned TASK04 wrapper only in the two LOW filesystem mappings;
independent one-shot authorization and model-free preflight; one exclusive
fsynced `ENDPOINT_EVAL_CLAIM`; and exactly one frozen 40-key evaluation
using the pinned TASK03 evaluator/manifest. After claim, any error is
fail-closed; no endpoint retry.

Forbidden: training, optimizer, training rollouts, resume, a new training
dispatch, HIGH/V6, extra seeds, endpoint retry, blind, Terminal-Bench,
cleanup, or any other experiment.

The existing TASK04 wrapper establishes the compatibility model layout
`compat/lr_low_update10/policy`; create the new authorization-bound
compatibility root with `policy/` as its child. Change only
`config.json.architectures` from `FSDPQwen3ForCausalLM` to
`Qwen3ForCausalLM`; all weights and other files remain byte-identical.
The old wrapper, TASK03 evaluator, and endpoint manifest are immutable.

Stop after SUCCESS (40/40 canonical) or sealed FAIL-CLOSED evidence and
GitHub reverse verification.
