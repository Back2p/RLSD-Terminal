# Step3 DEV40 R3 runtime-contract repair

Status: `CPU_REPAIR_COMPLETE / GPU_RUNTIME_NOT_VERIFIED / R4_NOT_AUTHORIZED`

R3 remains `FAILED_ONE_SHOT_CONSUMED / DEV40_NOT_RUN`. This repair does not reopen R3, create a Claim, or authorize another evaluation.

## Fix

- Execution fix commit: `2004c3dfcdb879c09eab4d0e5538beadc7325661`
- Branch: `codex/step3-r3-runtime-contract-fix-20261026`
- `scripts/step3_dev40_runner.py` now keeps GPU UUIDs as the hardware authorization identity, checks each configured `(host index, UUID)` pair against the resource snapshot, and emits decimal indices in `CUDA_VISIBLE_DEVICES` for the pinned vLLM 0.9.2 parser. Both former UUID assignments were replaced; the mapping is bound into the plan, preflight and Claim.
- The record explicitly says `cuda_runtime_uuid_mapping=NOT_VERIFIED_CPU_ONLY` and `vllm_worker_uuid_mapping=NOT_VERIFIED_CPU_ONLY`. CPU tests prove host-inventory/config consistency and the vLLM string-format contract only; they do not prove CUDA or worker ordinals select the intended physical cards.
- The success reader and failure counter now accept only canonical completed trajectory rows. The `{"event":"file_created"}` initializer is ignored. Failure counts use unique `(task_id, eval_seed, eval_slot)` identities; success readback still rejects malformed rows and validates the exact 40-slot order.

## Verification

- Python 3.12.13 local: `py_compile`, `python3.12 -m unittest tests.test_step3_dev40_runner -v` (**28/28**), and `git diff --check` passed.
- Authorized server runtime: Python **3.12.14**, `CUDA_VISIBLE_DEVICES=""`; the copied targeted suite also passed `py_compile` and **28/28** tests in a unique `/tmp` directory, which was removed after the run.
- On the authorized server, the installed vLLM **0.9.2** `CudaPlatformBase.device_id_to_physical_device_id()` returned `[0, 1, 2, 3]` for `CUDA_VISIBLE_DEVICES=0,1,2,3`, and rejected the UUID form with the same `ValueError` seen in R3. `torch.cuda.is_initialized()` was `False` both before and after this parser-only check.
- No model, vLLM engine, CUDA context, GPU workload, DEV40 slot, or Claim was started by this repair.

## R3 evidence preserved

The original server files were read-only checked again after the repair. Their SHA256 values are recorded in [R3_EVIDENCE_INDEX.md](R3_EVIDENCE_INDEX.md). The original `FAILURE.json` still says `completed_trajectories: 1`; that historical receipt is not edited. The separate [R3_ERRATUM.md](R3_ERRATUM.md) records the corrected interpretation: the only non-empty trajectory line is the file-creation event, so completed evaluation slots were **0**, and the result is `NOT_RUN`, not `0/40`.

## Remaining boundary

A separately authorized GPU Runtime Qualification must verify the actual CUDA/vLLM worker UUID mapping and BF16/TP=4 startup before any future fixed DEV40. This CPU repair is not that qualification and does not authorize R4.
