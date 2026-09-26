# Monday DEV4 Stage-A — vLLM IPC Path Correction

Date: 2026-09-26

Status: RUNTIME-ONLY STARTUP CORRECTION; METHOD GATE NOT PASSED

This note records a launch-path failure after the Protocol 135 Stage-A
configuration was committed. It does not change the scientific protocol or
authorize Stage B.

## Observed failure

The GRPO Stage-A launch using config SHA256
`746b9d463610af7b997bfcf28d395957e1cfc2235092de6df0fdf398bb0c3c0e` exited
while initializing the vLLM weight-sync communicator. The preserved log is:

`logs/dev4_gate/grpo.stageA-7c7ccff.log`

Its SHA256 is
`b1622b74a8e5a56ad71af2aa576ccadbaeee88d744f55a55e0445eb0a91afd10`.

The terminal exception was a ZeroMQ `AF_UNIX` IPC address longer than Linux's
107-byte socket-path limit. The failing endpoint was derived from the long
`TMPDIR` under the execution tree. The vLLM actor failed before accepting a
generation request. This was not an FSDP OOM and produced no model output,
canonical rollout, optimizer update, critic call, teacher forward, or DEV
evaluation result. The failure log and empty output directories are retained.

The cause and correction are corroborated by the existing Task16 runner
`scripts/run_task16_one.sh`, which documents that vLLM's ZMQ endpoint derives
from `TMPDIR` and sets `TMPDIR`, `TMP`, and `TEMP` to a short path under the
short per-run Ray root.

## Exact correction

- Keep Protocol 135 Stage A: Qwen3-8B, TP=4, FSDP CPU offload, both gradient
  checkpointing settings, and all frozen scientific settings unchanged.
- Use a new attempt-specific run/config root so the failed attempt is never
  overwritten.
- Set only the temporary-path environment to a short, fresh per-attempt path:
  `RAY_TMPDIR=/mnt/data/ywj/rm36_982f06d/stageA7c7/raygate2` and
  `TMPDIR=TMP=TEMP=$RAY_TMPDIR/tmp`. The expected ZMQ endpoint remains safely
  below the 107-byte limit.
- Do not enter Stage B unless a subsequent Stage-A run produces the specified
  FSDP initialization OOM.

The selected attempt configs are model-free materializations using the
frozen DEV4 parquet and provenance, with a new run root. Their shared
normalized configuration SHA256 is exactly the already frozen Stage-A value:

`b600f4d8d2639b8674d2160adb304c364582c7ccb3fc922060d450a488958417`

Config-manifest SHA256:
`5d69ec895232b3266afa478a80911aaac93f69bfb2dcb714f8e75a177cbc64f7`

Resolved config SHA256 values:

- GRPO: `05419f02669e445242e7a902a41cbd1bdfa107887bb929b97e4290b9544a0971`
- PURE_RLSD: `95b0a3a0fa82cd0b4c5cf313d966fc08af500ee5643866e110d6a30da4c63432`
- HINDSIGHT: `f8eb081da95284cf8d39707bec02f3dce39553f286240f419d13639c459b6eaa`
- HINDSIGHT_RLSD: `50ec79f30ff1e8c82b50c43ae5c5cf08af500ee5643866e110d6a30da4c63432`

The frozen DEV4 inputs, Qwen3-8B identity, seed, one-update gate budget,
16 trajectories per method, H8, optimizer, reward/parser/verifier, and credit
definitions are unchanged. The new configs are stored under
`docs/evidence/formal_v23/monday_n36_pilot/dev4_stage_a/configs/dev4_method_gate_stage_a_tmpfix3/`.
All four passed the pinned SkyRL `validate_cfg` plus assertions for the exact
DEV4 input/provenance, Qwen3-8B path, TP4, Stage-A FSDP safeguards, H8, four
rollouts per task, one expected optimizer update, and 16 expected trajectories.

An intermediate model-free config materialization (`tmpfix2`) accidentally
used the train36 input instead of DEV4. It was not launched, has no model
calls, and is excluded from the committed attempt configs; its server-side
files are left untouched for provenance.

## Counters and gate state

At the time of this correction:

- target-model calls / reward rollouts: `0 / 0`
- optimizer updates: `0`
- critic calls: `0`
- teacher forwards: `0`
- DEV evaluation trajectories: `0`
- DEV4 method gate: `0/4`

Protocol 135 Stage B remains conditional only on an FSDP initialization OOM.
The IPC-path startup failure does not satisfy that condition.
