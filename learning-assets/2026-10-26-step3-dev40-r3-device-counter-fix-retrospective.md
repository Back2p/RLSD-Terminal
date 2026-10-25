# R3 vLLM device binding and trajectory-counter incident

- Date: 2026-10-26
- Layer: runtime configuration and result accounting
- Disposition: R3 `FAILED_ONE_SHOT_CONSUMED / DEV40_NOT_RUN`; repair is CPU-only and does not authorize R4.

## What happened

The runner retained GPU UUIDs for authorization but also wrote those UUID strings into `CUDA_VISIBLE_DEVICES`. The deployed vLLM 0.9.2 `device_id_to_physical_device_id()` applies `int()` to each entry, so engine initialization failed before model load. Separately, the failure handler counted non-empty JSONL lines; the Core's `file_created` initializer was mistaken for one completed trajectory.

## Evidence-based repair

The new runner verifies each configured host index/UUID pair against the inventory snapshot, then emits decimal IDs for vLLM's parser. The plan, preflight, and Claim preserve both the UUID authorization and the numeric visibility string. This CPU contract does **not** establish that CUDA or a worker maps those ordinals to the authorized UUIDs; that still needs a separately authorized GPU runtime qualification.

Trajectory accounting now filters for canonical completed rows and counts unique task/seed/slot identities. Both failed-run counts and successful 40-slot readback ignore the file initializer; success mode rejects malformed or incomplete rows.

## Verification boundary

- 28/28 CPU tests on Python 3.12.13; syntax compilation and diff checks passed.
- Installed server vLLM 0.9.2 parser check passed for numeric IDs and reproduced UUID rejection; CUDA remained uninitialized.
- No GPU workload, model inference, Claim, or DEV40 slot was started.
- R3 original Claim, failure receipt, preflight, and trajectory bytes remain unchanged. The count correction is a separate erratum.

## Interview version

I traced an evaluation that failed before model loading to a device-identity contract mismatch: authorization used stable GPU UUIDs, while the pinned vLLM parser expected decimal indices. I kept UUIDs for authorization, added a checked host mapping before producing the runtime string, and explicitly left CUDA/worker mapping unverified until a GPU qualification. I also corrected accounting so an initialization event is not misreported as a completed trajectory. The consumed evaluation remains `NOT_RUN`, and no score is inferred.
