# Step3 DEV40 — CPU identity gate and run plan

**Preparation:** `DEV40_CPU_IDENTITY_GATE_PASS`  
**Execution:** `DEV40_NOT_AUTHORIZED` — no evaluator, Claim, or GPU model call has run.

## Frozen evaluation identity

- Step3 model: `/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3`
- `model.safetensors` SHA256: `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`; saved FP32. The future vLLM path must explicitly load BF16.
- Task86 manifest: `/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json`, SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.
- Grid: 10 frozen tasks × seeds 311/313 × slots 0/1 = 40 unique slots, in manifest order.
- Task86 harness SHA256 `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`.
- N20 evaluator core SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`.
- TermiGen adapter SHA256 `f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051`; Task86 preflight helper SHA256 `b950f79feed56c1a9704a192d9f0a8f01aff3754e1cffe8032dae5db4d5e70e9`.
- Frozen SIF identities: **10/10 current SHA256 matches**; paths, sizes, and hashes are recorded in [CPU gate receipt](DEV40_CPU_IDENTITY_GATE.json). Task source-tree digests remain bound in the frozen manifest and must be recomputed at a future authorized launch.

## Runtime contract (unchanged)

- H8; BF16; tensor parallel 4; temperature 0, top-p 1, top-k -1, min-p 0.
- 4,096 max generated tokens per turn; 36,608 max input tokens; stop strings `</command>` and `</action>`, included in output.
- Maximum 320 model-call attempts; no optimizer, Critic, or Teacher calls; `trust_remote_code=False`.
- Preserve parser, verifier, task order, and stop behavior through the exact pinned harness/core/TermiGen identities above. Do not alter budgets after observing results. Record any length stop as truncated/incomplete rather than silently treating it as a complete action.
- The CPU load check was FP32. It does **not** validate the GPU BF16/vLLM loading path or 4-GPU execution.

## Isolated proposed run identity — not created

- Run ID: `task117-v12-step3-dev40-20261025`
- Output root: `/mnt/data/ywj/task117_v12_step3_dev40_20261025`
- Claim path: `/mnt/data/ywj/task117_v12_step3_dev40_20261025/status/DEV40_CLAIM.json`
- CPU gate confirmed the root and claim are absent and do not overlap the export tree, v12 checkpoint, Task86 inputs, or prior DEV40 output roots. No directory or Claim was created.

## Fresh launch GO/NO-GO template (must be rerun after separate evaluation approval)

| Gate | GO evidence required | Current prep snapshot |
|---|---|---|
| GPU | Four authorized 4090 UUIDs selected; zero conflicting compute PIDs and acceptable memory/utilization | Read-only snapshot: indices 0–3 each 0 MiB / 0%; no compute PIDs. Index 7 showed 2% utilization without a compute PID. **Not an execution authorization.** |
| RAM | Available RAM ≥128 GiB | 511,796,187,136 bytes at prep snapshot |
| Disk | `/mnt/data` free ≥192 GiB (128 GiB reserve + 64 GiB guard) | 564,029,075,456 bytes at prep snapshot |
| Inputs | Recheck model/export identity; recompute all 10 SIF and task-source hashes; verify harness/core/parser and frozen manifest | SIF 10/10 passed now; source-tree hashes and all inputs must be refreshed at launch |
| Isolation | Output root and Claim absent; paths remain disjoint from every frozen input/output | PASS now; refresh immediately before launch |
| Claim | Only after a separate DEV40 GO: atomically create with `O_CREAT|O_EXCL`, fsync file and parent; bind model/config/manifest/harness/core/parser/SIF identities, GPU UUIDs, 40-slot budget, and no-retry rule | **Not created** |

If any fresh gate fails: `NO_GO`, stop before Claim. Otherwise the next action is still a separate Supervisor decision; this preparation itself grants no DEV40 authorization.

**Interpretation:** DEV40 is a repeatedly observed development set, not blind generalization. Because `INIT_IDENTITY_UNPROVEN` remains, report Step3's `success/40` as an in-pool model result and do not infer causal benefit over the historical 28/40 SFT score or old M3.
