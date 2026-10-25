# Step3 GPU Runtime Qualification Q3 — closeout

**Final status: `MAPPING_UNVERIFIED` / `FAILED_ONE_SHOT_CONSUMED`.** The Q3 Claim was created once. The Step3 model loaded into vLLM and completed engine profile/KV-cache/warmup, but the qualification stopped at CUDA-visible UUID string comparison before worker RPC and effective-config postcheck. Do not retry or resume Q3. DEV40 remains `NOT_RUN`; no generation, Terminal, Verifier, or training call occurred.

## Frozen identity

- Run ID: `task117-step3-gpu-runtime-qual-r3-20261026`
- Authorization: [Issue #33, comment 6404494440](https://github.com/Back2p/RLSD-Terminal/issues/33#issuecomment-6404494440)
- Branch: `codex/step3-gpu-runtime-qual-q3-20261026`
- Execution commit: `734a49647773588a885820a1d7f851f8894054ac`
- Config SHA256: `1849e59d35b3ea137ef49cf9dcd49f8cd8ff5b210eccf439f90f96a24d25e6bc`
- Runner SHA256: `c70b76fb354de89553c38f639ce1a7ece6e502a3b6fbea9ff71f8d948815959a`
- Q3 root: `/mnt/data/ywj/task117_step3_gpu_runtime_qual_r3_20261026`
- Claim: `status/GPU_RUNTIME_QUAL_CLAIM.json` — exists and is consumed

## Phase A: CPU and manifest binding

- The source `step3_export_manifest.json` was fetched read-only from the frozen Step3 export and hashed to `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e`.
- The Q3 config was regenerated from that verified manifest by `scripts/build_step3_q3_config_from_manifest.py`; the full nine-entry metadata map was taken from the manifest rather than retyped. The expected `merges.txt` SHA is `8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5`.
- The CPU asset gate checks manifest digest and fields, exact metadata-map equality, direct-file inventory, non-symlink regular files, and actual hashes for all nine metadata files (15,883,990 bytes total). It checks the weight file's presence and size but explicitly does not hash its 32.76 GB contents in `--cpu-check`.
- The exact Q2 typo is a negative test. The asset gate also rejects mutated manifest/config hashes, altered metadata, absent files, and symlinks.
- Pinned server Python 3.12.14 suite: **29/29 PASS**.
- Actual production `--cpu-check`: `GPU_QUAL_CPU_PRECLAIM_PASS`; `claim_created=false`, `cuda_initialized=false`, `ray_initialized=false`. The real manifest and metadata files matched. The Q3 root/Claim were absent at this point.
- Preclaim resources: available RAM `510,436,454,400` bytes; `/mnt/data` free `563,425,820,672` bytes. Four authorized RTX 4090 UUID/PCI identities were idle, and the numeric visibility plan was `CUDA_VISIBLE_DEVICES=0,1,2,3`.

## Phase B: one authorized engine attempt

The fresh live preclaim completed before Claim creation. It performed the required full weight SHA256 read and matched the frozen Step3 digest:

`model.safetensors` — `32,762,987,816` bytes — SHA256 `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`.

One vLLM 0.9.2 engine was then created with BF16, TP=4, the frozen Step3 path and configured `enforce_eager=true`. The logs state engine construction succeeded and vLLM initialization/profile/KV-cache/warmup took 3.29 seconds. No model generation was called.

The first post-load check compared Torch's four `get_device_properties().uuid` values with the authorized NVML-style UUID strings. Torch returned the same 32-hex UUIDs in the same order but without the `GPU-` prefix, while the checker expected the prefix. The strict string comparison therefore failed at `cuda_runtime_uuid_mapping`:

```text
expected: GPU-76a1…5924, GPU-acf4…1d7, GPU-a5a1…9c39, GPU-73ef…154ec
observed: 76a1…5924, acf4…1d7, a5a1…9c39, 73ef…154ec
```

This is confirmed as a representation mismatch in the returned UUID strings. It is **not** sufficient evidence to certify physical worker mapping: `collective_rpc` was not called, no rank/PID/NVML worker map was persisted, and the effective vLLM config postcheck (including actual `model_config.enforce_eager`) was not reached. Requested `enforce_eager=true` in the Claim is not an effective-config verification.

## Closeout

- Claim: created once with `O_EXCL`; remains consumed.
- Runner exit: `3`; receipt status: `MAPPING_UNVERIFIED`.
- Engine: constructed and then shut down.
- Worker identity RPC: not run; mapping: unverified.
- Effective engine config postcheck: not reached.
- Generation / Terminal / Verifier / DEV40 / training: `0 / NOT_RUN`.
- Cleanup receipt: `cleanup_error=null`; `owned_child_processes_remaining=[]`, `task_process_rows_at_receipt=[]`, `foreign_gpu_processes_after_shutdown=[]`. After the runner printed its final status, the log also emitted an ignored Python `multiprocessing.resource_tracker` `ChildProcessError`; it was not recorded as a cleanup failure and no process/GPU residue was observed.
- Post-run live snapshot: authorized GPU indices 0–3 each showed 0 MiB and 0% utilization; no compute-app process rows. GPU 7 showed a transient 2% utilization reading with 0 MiB and no compute-app row. The Q3 tmux wrapper session was removed; no Q3 runner process remained.
- The one-shot is **not retryable**. This closeout does not authorize Q4 or DEV40.

## Evidence files

- `evidence/frozen_step3_export_manifest.json`
- `evidence/run/GPU_RUNTIME_QUAL_CLAIM.json`
- `evidence/run/MODEL_ENGINE_STARTUP_RECEIPT.json`
- `evidence/run/FAILURE.json`
- `evidence/run/qualification.log`

### Evidence SHA256

| File | SHA256 |
|---|---|
| `evidence/frozen_step3_export_manifest.json` | `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e` |
| `evidence/run/GPU_RUNTIME_QUAL_CLAIM.json` | `94772e924cad22ba06f7dcfd138d6020713df8b1e762b23eb9620d1d758ce675` |
| `evidence/run/MODEL_ENGINE_STARTUP_RECEIPT.json` | `81dd7e822d307ced4ccc3c434539ae1421a6de1097b525e58053bafea0058b59` |
| `evidence/run/FAILURE.json` | `6757e5f52c4de266a012f302127f9633a9069657cc6bd9ab9f61a9ed9651de21` |
| `evidence/run/qualification.log` | `2d3f7c57515f619db708eaf13be77e93b8e0270aec30bd472d494ff747f7f90d` |
