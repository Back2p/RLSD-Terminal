# Fixed Core pre-model guard coverage

## What ran

On `lh4090-node031`, Python 3.12.14 ran the production R2 Runner `--cpu-check` at commit `69dbd314801f2bab5b37c6a39870a11a87062881`, config SHA256 `0aefafe9474cca729894f940396e4c1a186075a3e10b69a34d63042c63b3b4e3`. The runner constructed canonical preflight documents in an isolated temporary root, persisted and read them back, then called the pinned Core's actual `run_base()` pure prefix. A sentinel intercepted the Core's first inference import statement so execution stopped before its downstream startup side effects.

The pinned Core SHA256 was `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`.

## Fixed Core checks exercised before the stop boundary

| Core source | Check | Result |
| --- | --- | --- |
| lines 417–419 | `PREFLIGHT_PATH` exists and saved JSON is readable | Reached and passed |
| lines 420–424 | Exact static identity comparison; only `free_bytes` and `evaluator_script_sha256` excluded | Reached and passed against the serialized readback |
| lines 425–426 | Both saved/current `free_bytes` meet the effective `DISK_GUARD_BYTES` | Reached and passed using an explicit CPU fixture |
| lines 427–428 | Core evaluation `RUN_DIR` is absent | Reached and passed |
| line 437 onward | First downstream inference import | Sentinel stopped execution before the import statement ran |

The probe restored the Core globals and the environment variables assigned in `run_base()`. It verified no `RUN_DIR`, `RUN_STARTED`, or Claim was created and no vLLM/SkyRL Gym modules were imported by the probe.

## Runner-side checks represented

- Config is the frozen R2 identity and its exact SHA is checked.
- The real Task86 harness/Core Parquet path and digest binding, callable signature, and held-out task mapping are checked in the binding plan.
- The frozen 40-slot schedule is reconstructed and checked.
- Step3 model metadata/config/export manifest and file size are checked; this CPU path does **not** read/hash the 32.76 GB weight file or load model weights.
- Tokenizer prompt construction for 10 tasks is exercised; no vLLM `SamplingParams` is constructed in CPU-only mode.
- The CPU synthetic resource fixture is used only for JSON/Core guard validation. It is not a live GPU, RAM, disk-capacity, or exclusivity snapshot.

The effective Core disk guard in the bound runtime plan is 64 GiB, while the runner config's independent minimum free-space gate is 192 GiB. The fixed Core source's module default is 1.1 TB; the existing binding plan overrides that global for this evaluator invocation. The CPU probe used a synthetic value above both configured runner thresholds and verified the Core comparison path; it did not measure current server free space.

## Explicitly not verified

- Actual `transformers` model-weight load, CUDA initialization, BF16 execution, vLLM TP=4 startup, KV-cache allocation, or any model call.
- Real SkyRL environment registry collision behavior after importing the full inference/environment stack, SIF launch, TermiGen interaction, verifier execution, or any of the 40 DEV slots.
- Live GPU occupancy, live disk reserve, or resource authorization for a future run.
- Any R3 identity or authorization. R1 and R2 remain consumed; this work creates no replacement Claim.

The result is `CPU_PREMODEL_GATE_PASS`, not `DEV40_READY` and not a model score.
