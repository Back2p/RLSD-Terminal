# Task94 Fixed DEV Evaluation — Failure Closeout

**Status: `NOT EVALUATED` — one-shot claim consumed; no retry/resume/redispatch.**

## Outcome

The single authorized Task94 launch reached the frozen N20 evaluation core, created the exclusive Task94 claim, then stopped at the core's disk guard before creating an evaluation run directory or starting model generation. This is an engineering/preflight-boundary failure, not a 0/40 result and not evidence about the interpolation model's capability.

The candidate remains the frozen `FP32(0.75 × M3 + 0.25 × M0)` model, tree SHA256 `da677cc2d57d1a119a94fce40c83a2021a1f4db35ab1bbf1806d0a4edb271db0`. No training or weight modification occurred. The fixed, repeatedly observed 40-slot Task86 DEV manifest remains SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`.

## Exact failure boundary

- Server: `lh4090-node031`.
- Launch source commit: `11520c9cf3416867c00dc98d0ff5708ae5f15c74` (the report-only descendant commit is not the runtime binding).
- Claim consumed at `2026-10-19 08:14:14 UTC` (`16:14:14` Asia/Shanghai).
- Claim status: `TASK94_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME`.
- Claim file SHA256: `b6a0e661c2ecc7d723876933ec1b185ed1b8a77096b682036d110d2293987192`.
- Frozen N20 core: SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`.
- The core raised at `run_base()` line 426: `N20 preflight or current disk space is below the frozen 1.1 TB guard`.
- At the immediately preceding resource snapshot, free space was `780,532,736,000` bytes. The post-failure read-only snapshot showed `780,532,723,712` bytes.
- Task94's outer resource gate had recorded a `64 GiB` floor plus a `128 GiB` reservation; the frozen core still enforced its `1,100,000,000,000`-byte guard. Thus the outer preclaim gate did not faithfully predict the authoritative core's launch-time decision. The exact failure is the gate/consumer guard mismatch; the frozen core and scientific/evaluation inputs were not changed.

The stack trace places the failure before the N20 core's environment setup, `from vllm import LLM`, LLM construction, and trajectory loop. The core's check precedes those operations. Accordingly, actual model generation requests and completed trajectories were `0`; no endpoint score exists. A CUDA platform-detection log line is not evidence that an LLM was instantiated or that inference ran.

## Immutable evidence and counters

| Evidence | SHA256 / value |
|---|---|
| `TASK94_EVAL_CLAIM.json` | `b6a0e661c2ecc7d723876933ec1b185ed1b8a77096b682036d110d2293987192` |
| `TASK94_RESOURCE_BEFORE_CLAIM.json` | `5a3386f2365299e8feae5ed32a7fbdfbe42b8ce787833e298a2d95ca44535ccb` |
| GPU visibility preflight | `9b0833b4f078aa1798e0fbd097dabc031ebf282dc9c2db3e4b8bd0d6f18a46c7` |
| resource preflight | `fb659fd50a7c8b143397e4e24bc02baf261f4fcfe36817228c56aa59b45f1bf2` |
| ready attestation | `2116135580d5515f593e5131728dd3fddf9b3245acebd86d2230277eccc4a8b8` |

| Counter/state | Observed |
|---|---:|
| Claim | 1 consumed; immutable |
| Evaluation run root | absent |
| `RUN_STARTED` | absent |
| Completed trajectories / generation requests | 0 / 0 |
| Optimizer updates | 0 |
| Critic calls / teacher forwards | 0 / 0 |
| Result summary | absent |
| Eight GPUs after exit | all 0 MiB; no compute PID |
| `/mnt/data/ywj` free after exit | `780,532,723,712` bytes |

The status directory contains the preflight, ready, pre-claim resource record, and consumed claim; no Task94 result file was created. Task92 and Task93 claims and evidence were not modified. The `verl` Docker container was not entered, stopped, or changed.

## Final disposition

Task94 is closed as `NOT EVALUATED`. The claim has been consumed, and the authorized no-retry/no-resume boundary forbids another launch under Task94. No replacement task, new authorization, disk cleanup, training, or further evaluation is initiated here. The interpolation candidate's DEV performance remains **unknown**; M3's 24/40 remains the best completed result in the comparison set.
