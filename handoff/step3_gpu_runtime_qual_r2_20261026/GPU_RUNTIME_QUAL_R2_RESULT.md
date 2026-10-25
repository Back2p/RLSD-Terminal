# Step3 GPU Runtime Qualification R2 — preclaim result

## Verdict

`GPU_QUAL_PRECLAIM_NO_GO`. The runner stopped before creating the R2 Claim or run root. No vLLM engine, model weights, CUDA context, worker RPC, generation, Terminal, Verifier, training, or DEV40 was started. The qualification one-shot was **not consumed**; this failed preclaim was not retried.

## Frozen identity

- Authorization: [Issue #32, comment 6403125813](https://github.com/Back2p/RLSD-Terminal/issues/32#issuecomment-6403125813)
- Run ID: `task117-step3-gpu-runtime-qual-r2-20261026`
- Execution commit: `f57e7089e14a08fa2a759a3111638fedb566b216` (branch `codex/step3-gpu-runtime-qual-r2-20261026`)
- Runner SHA256: `03a5c29e6b289cd0373847860a296471ea9e0d6e917f7cd9ae6aa73fca18d59e`
- Config SHA256: `7030c58688f89351ddd92715d60ee08912529c0d7a0b827d092d8c8fcf8136b5`
- Test SHA256: `e06b7bbd9ea5fd213e0093d82a8a5990e7c52b909018c470e7eca3723f158d72`
- CPU test result on pinned server Python 3.12.14 / vLLM 0.9.2: **24/24 PASS**.
- Production `--cpu-check`: `GPU_QUAL_CPU_PRECLAIM_PASS`; `claim_created=false`, `cuda_initialized=false`, `ray_initialized=false`.

## Live preclaim failure

The single `--run-once` invocation completed the config, checkout, Core, GPU-idle, runtime-import, and initial resource checks. It hashed `step3_export_manifest.json` once; its SHA256 matched the frozen value `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e`. It then stopped in `verify_model_identity()` with:

```text
GPU_QUAL_PRECLAIM_NO_GO
QualificationError: Step3 export manifest content differs from frozen identity
```

The exact mismatch is the `model.metadata_file_sha256.merges.txt` entry:

- R2 config expected: `8831e4f1a044471340f7a0c83d7bd71306a5b867e95fd870f74d0c5308a904d5`
- Frozen export manifest contains: `8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5`

This is a configuration transcription mismatch, not evidence that the model is corrupt. The runner checks the manifest's embedded metadata map before hashing the model weights; therefore the 32.76 GB `model.safetensors` file and individual metadata files were **not** hashed in this attempt. No model-load conclusion can be drawn.

## Resources and side effects

- Host: `lh4090-node031`, user `ywj`, Python `3.12.14`.
- Preclaim resource floor passed: available RAM `499,635,408 kB`; `/mnt/data` free `563,460,304,896` bytes.
- Authorized RTX 4090 indices 0–3 matched the frozen UUID/PCI order and were idle at the immediate prestart snapshot; the runner's preclaim also checked the GPU inventory. Post-failure, indices 0–3 remained at `0 MiB`, with no qualification compute-app rows or qualification-owned child process. No unrelated process or container was stopped or modified.
- Exit code: `2` (`GPU_QUAL_PRECLAIM_NO_GO`). Claim absent; run root absent. No old qualification or DEV40 Claim was read or modified.
- Raw console: [`evidence/preclaim_console.log`](evidence/preclaim_console.log), SHA256 `6694c2ff4799032b54d6a1ab25620a26c7ecb3d04e16007b3733f356ec4b06e9`.
- Exit code record: [`evidence/preclaim_exit_code.txt`](evidence/preclaim_exit_code.txt), SHA256 `53c234e5e8472b6ac51c1ae1cab3fe06fad053beb8ebfd8977b010655bfdd3c3`.

## Boundary and follow-up

No change was made after the mismatch was found. Under the Issue #32 fail-closed rule, execution stops here: do not edit this frozen config and rerun it under the same authorization. Any corrected identity/config and subsequent qualification require a separate Supervisor decision. DEV40 remains `NOT_RUN`; `INIT_IDENTITY_UNPROVEN` remains unchanged.
