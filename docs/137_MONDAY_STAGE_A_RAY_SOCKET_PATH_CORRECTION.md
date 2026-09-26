# Monday DEV4 Stage-A — Ray Socket Path Correction

Date: 2026-09-26

Status: RUNTIME-ONLY STARTUP CORRECTION; METHOD GATE NOT PASSED

This supplements docs 135 and 136. It records a second startup-only failure
and corrects the remaining overlong temporary root. No scientific setting or
the Stage-A TP4 profile changes.

## Observed failure

The GRPO attempt using the attempt-specific DEV4 config
`configs/dev4_method_gate_stage_a_tmpfix3/grpo.json` (SHA256
`05419f02669e445242e7a902a41cbd1bdfa107887bb929b97e4290b9544a0971`)
failed during `ray.init()`, before a Ray actor or vLLM engine was created.
The preserved log is:

`logs/dev4_gate/grpo.stageA-tmpfix3-31f0db7.log`

Log SHA256:
`ca2099e689e6e48b09d3cbe8f538b12334b5932f98745698ba391e2a7c83eff1`.

Ray's plasma-store socket path included
`/mnt/data/ywj/rm36_982f06d/stageA7c7/raygate2/ray/session_.../sockets/plasma_store`
and exceeded Linux's 107-byte AF_UNIX limit. The shortened `TMPDIR` had fixed
the separate vLLM path, but the Ray root itself was still too long. This was
not an FSDP OOM and made no model request or rollout.

## Exact runtime correction

Use a fresh, substantially shorter Ray root and keep all temporary variables
under it, following the established Task16 convention:

- `RAY_TMPDIR=/mnt/data/ywj/m36a3` (19 characters);
- `TMPDIR=TMP=TEMP=$RAY_TMPDIR/tmp` (23 characters);
- keep Stage-A `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True`;
- keep Qwen3-8B, TP=4, FSDP CPU offload, both gradient-checkpointing flags,
  and every scientific setting unchanged.

The observed Ray socket suffix was 68 characters; with this root, its total
path is about 87 characters, below the 107-byte limit. The vLLM IPC endpoint
also remains below the limit.

The next attempt uses a fresh run/config root and the frozen DEV4 data and
provenance. The four configs passed pinned SkyRL `validate_cfg`; their shared
normalized config SHA256 matches the original Stage-A profile exactly:

`b600f4d8d2639b8674d2160adb304c364582c7ccb3fc922060d450a488958417`

Config-manifest SHA256:
`cd15eb5e0604012e0c82a51810473d15e9c6d8254e769c4c50e803efba51d404`

Resolved config SHA256 values:

- GRPO: `f4c3dd54dc23cfd5cc8f5ca9b16a02b54056ad44c47cf2ae12da3d663cfa80b2`
- PURE_RLSD: `350f30d5d718eaf48b3e509e5e43e563932165d3b66bee86bc7361309419033c`
- HINDSIGHT: `7817d35d946d0b432a6a440ccd089c8c7a909d5f1a0b9eaa1e6b6d5a2f5959b7`
- HINDSIGHT_RLSD: `d574c610a0dfd9d8f9202e5d627b2727f75846da5719aea614402adc6fd71953`

The configs are committed under
`docs/evidence/formal_v23/monday_n36_pilot/dev4_stage_a/configs/dev4_method_gate_stage_a_tmpfix4/`.
Earlier attempt directories and logs are retained and are not reused.

## Gate state at this incident

- target-model calls / reward rollouts: `0 / 0`
- optimizer updates: `0`
- critic calls: `0`
- teacher forwards: `0`
- DEV evaluation trajectories: `0`
- DEV4 method gate: `0/4`

Stage B remains conditional only on a reproducible FSDP initialization OOM.
This Ray socket-path failure does not meet that condition.
