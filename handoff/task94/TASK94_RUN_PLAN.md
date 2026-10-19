# Task94 — fixed interpolation candidate evaluation

## Frozen scope

- Candidate: `FP32(0.75 * M3 + 0.25 * M0)`, tree SHA256 `da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`.
- Evaluator: Task86's frozen 40-slot DEV manifest, SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.
- Frozen references: M0 `20/40`; M3 `24/40`. This repeatedly observed DEV pool is neither blind nor evidence of independent generalization.
- Budget: at most 40 trajectories and 320 generation-request attempts; optimizer, critic, teacher and training updates remain zero.
- Deadlines: no dispatch at/after 2026-10-19 18:00 UTC; stop at/after 2026-10-19 23:00 UTC.

## Safety and claim boundary

`preclaim` and `launch` use the same process-level gate function. The negative control launches a separate stdlib-only subprocess with an explicitly empty `CUDA_VISIBLE_DEVICES`; that subprocess must reject before importing torch/Ray and before any claim or run root. The production wrapper itself never sets, clears, or rewrites `CUDA_VISIBLE_DEVICES`, `NVIDIA_VISIBLE_DEVICES`, or `RAY_ADDRESS`.

The launch process rechecks host GPU UUIDs/use, disk and RAM, process visibility, Ray child GPU mappings, candidate and manifest identities, and the real evaluator's persisted-preflight predicate. Only after all gates pass does it exclusively create and fsync a new Task94 claim; the next operation invokes the pinned evaluator. Any post-claim error is terminal: preserve evidence, do not resume, retry, or redispatch.

The Task93 adapter is packaged byte-for-byte from the frozen Task93 commit `fb589dc02237fdc5ed319e77505f56a42589d13d` (source SHA256 `74d7fce2f209d43f6fb6e03188063f92dc1ad709427ace660eff4dbbfff6927f`) because the server's sealed Task93 root contains run evidence but not the source file. Task94 reads this copy from its own source directory; it does not add or modify files in the Task93 root.

The Ray visibility probe starts only a private local Ray session, assigns four one-GPU CPU-only probe tasks, does not fabricate cluster resources, does not load a model or run a CUDA kernel, shuts down Ray before its temporary session directory is removed, and confirms no Ray service process remains. No external or other-user process/container is touched.

## Evidence limits

Successful source/receiver ACK or manager version is not independent proof of resident weights; no extra model forward will be added. Evaluation outcome is reported only if all 40 trajectories complete. An incomplete run is `NOT EVALUATED`, not `0/40`.
