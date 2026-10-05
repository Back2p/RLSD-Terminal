# Protocol188 candidate — R3 SFT shared run-root ownership repair

Status: **MODEL-FREE ENGINEERING CANDIDATE ONLY; Protocol187 remains closed.**
This document and its tests do not authorize a model load, training dispatch,
endpoint evaluation, retry, resume, or mutation of any Protocol187 run root.

## Research-line boundary

The Oct 2–11 mainline remains the bounded R3 question: are the frozen
text-reconstructed N20 demonstrations learnable under the Qwen3-8B SFT path,
compared with the already sealed same-interface BASE? Any eventual result is a
single-seed, in-pool preliminary diagnostic, not a credit-method comparison,
held-out generalization result, or significance test. This repair contributes
no scientific result and must not divert work to TASK04, extra seeds, blind,
Terminal-Bench, or cleanup.

## Incident and cause

Protocol187 attempt05 was consumed and closed after rank 3 raised
`FileExistsError` on the shared SFT `RUN_DIR` before tokenizer/model loading.
Rank 0 could create the directory after its own check while a slower rank was
still evaluating `RUN_DIR.exists()`. The immutable failure record is
`docs/evidence/r3_text_reconstructed_20261002/status/sft_attempt05_consumed_failure01/ATTEMPT05_ONE_SHOT_FAILURE_CLOSEOUT.json`.

The repair must preserve both protections, at their correct lifecycle layers:

- The single-process model-free `preflight()` still rejects a pre-existing or
  symlinked training root, preventing accidental reuse before dispatch.
- Distributed `train()` no longer performs a per-rank existence check on the
  shared root. After all workers join the process group, all ranks enter the
  same `claim_shared_run_root()` helper. Rank 0 alone checks symlink/existence,
  exclusively creates the root, and initializes the `metrics/`, `exports/`,
  and `RUN_STARTED.json` entries. It broadcasts a serializable success/failure
  record. Every rank raises the same fail-closed error on failure; all ranks
  cross a barrier only on success. A partially initialized root is retained;
  no cleanup or resume behavior is introduced.
- `execution_source_hashes()` binds the helper bytes. This changes the
  operational source binding, so the old Protocol187 executor/sidecar is not
  compatible with this candidate and must not be reused for a future run.

The regression also asserts the source order
`init_process_group → claim_shared_run_root → AutoTokenizer.from_pretrained`,
that `train()` contains no `RUN_DIR.exists()` call, and that `preflight()`
retains its run-root absence guard.

## Scientific invariance

No scientific or runtime training field was changed. The executable test pins
`canonical_sha(TRAINING_CONFIG)` to
`45c04daf65af7ab236da9d183558f27835a5dc751b4582096f78d51b41fdbbf5`.
Model path, selected examples, token IDs, seed, optimizer, learning rate,
schedule, loss/mask, runtime backend, and endpoint definition remain untouched.

## Model-free qualification

The exact candidate files were copied to a fresh temporary server tree and
SHA256-compared with the local working files before execution. Tests ran on
`lh4090-node031` using the evidence-bound interpreter
`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`:

- Python `3.12.14`; Torch `2.7.0+cu128`; Gloo available.
- `py_compile`: PASS for trainer, helper, tests, and fixture.
- Existing R3 SFT model-free suite plus new source-order/config-binding tests:
  **37/37 PASS**.
- Real 4-process CPU/Gloo regression: **3/3 PASS**:
  1. rank-skew success initializes the shared root once and all ranks pass;
  2. a pre-existing root makes all ranks fail closed without modifying its
     sentinel;
  3. a synthetic rank-0 initializer error reaches all ranks without a hang,
     preserving the partial root and omitting `RUN_STARTED.json`.
- `CUDA_VISIBLE_DEVICES` was empty. The Gloo fixture asserts CUDA was not
  initialized and Transformers was not imported. No Qwen checkpoint was
  loaded.

Raw pinned-host outputs are retained under
`docs/evidence/r3_text_reconstructed_20261002/status/protocol188_run_root_claim_candidate/`:

| File | SHA256 |
|---|---|
| `pinned_py_compile.log` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| `pinned_r3_sft_unittest.log` | `3af094174c27a4268adfec757849b7b885a99a1755b68afce7e5ec9cccdfe8fc` |
| `pinned_gloo_4rank_unittest.log` | `4ce8f2d116822cb1558cafb666cd9c5228b9f903ab0243869588287ec8a7aabb` |

Candidate source SHA256s:

| File | SHA256 |
|---|---|
| `scripts/r3_train_sft.py` | `85db9206cf151626d317a053b4bc85d7f788e40c89832bc368fca28e0b4aec0f` |
| `scripts/r3_sft_run_root.py` | `3bb5b062fc6ffc3a4f931afdea83e1d370cfaac96dc223a9c427eb9cf5a42e81` |
| `tests/test_r3_sft.py` | `94a406b8ec204984010fc23e4342d75c75e11dd186e1cfaaf665fca82268b714` |
| `tests/test_r3_protocol188_distributed_run_root.py` | `20da30b045b2f5c0668cf9cb79e66f4b485818ca05f11a6999bf8e98464e1e47` |
| `tests/fixtures/r3_protocol188_gloo_run_root.py` | `9db702e14d377b38a960db34e2c1abb7c20917bb415fd4957f46d07133afb133` |

## Post-test read-only host check

At `2026-10-05T04:56:17Z` on `lh4090-node031`, all eight RTX4090 devices
reported 0 MiB used (one device briefly reported 2% utilization); `/mnt/data`
had `1,313,904,852,992` bytes available. No matching R3/TASK03/TASK04 trainer,
evaluator, or supervisor process was found. The Protocol187 attempt05 run root
still contained only its immutable `RUN_STARTED.json` (SHA256
`3ff3de56af084ff96d9559b91bca5501415d7eaf72d8126946356ea9ee11f677`); its
endpoint root remained absent. The test snapshot was isolated under
`/tmp/r3-protocol188-final.EiuieD/`; no existing experiment root was written.

For this candidate, model loads/forwards, generations, optimizer updates,
endpoint trajectories, critic calls, teacher forwards, blind evaluations,
and Terminal-Bench runs were all **0**.

## Required boundary before any future model run

Protocol187 and its one-shot attempt05 remain permanently closed. Do not use
`r3_sft_attempt05_executor.py`, its old execution-binding sidecar, or any old
attempt root with these changed source bytes. This candidate is not a sealed
runtime bundle and is not launch-ready. Any future SFT run needs a distinct
protocol, a new unique run/status/claim root, a fresh source/config/input
binding that includes `r3_sft_run_root.py`, a fresh live preflight, and a
separate explicit model-call authorization. No retry, resume, attempt06,
endpoint, or model call follows from Protocol188 candidate qualification.

## Incident asset

- Symptom: one distributed worker observed a shared directory after rank 0
  created it and failed before model load.
- Root cause: a shared no-overwrite invariant was checked independently by
  every rank before rank-zero ownership was established.
- Repair pattern: keep the pre-dispatch existence guard; perform the exclusive
  claim once on rank 0 after process-group initialization; broadcast the exact
  outcome and never auto-delete partial output.
- Regression: rank-skewed four-process Gloo success, pre-existing-root
  fail-closed preservation, and initializer-failure broadcast/no-hang.
- Transferable rule: shared filesystem state needs one designated writer and
  a collective result; per-worker observation is not a safe ownership claim.
