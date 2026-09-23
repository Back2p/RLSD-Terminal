# Formal v2.3 stdio/lifecycle repair — incident seal

Status: `INCIDENT_SEALED_BEFORE_REPAIR`

The first H8 screening batch stopped after 24 canonical outcomes.  This file
seals the incident evidence before any adapter code change.  The existing 24
rows are immutable; rank 4 / slot 1 is not a reward outcome and has not been
converted into one.

## Preserved screening state

- rank 1: `2/8` successes
- rank 2: `0/8` successes
- rank 3: `0/8` successes
- canonical outcomes: `24`
- target-model call attempts: `25`
- infrastructure-failed attempts: `1`
- infrastructure retries: `0`
- blocked key: rank `4`, slot `1`, seed `70024`, task `task_000000_c07ea718`

The canonical JSONL is preserved at
`docs/evidence/formal_v23/screening/incident_20260923/formal_v23_h8_screen_rollouts.jsonl`
with SHA256:
`2a68e703dd49d9428f486eca4cda53dd8afcd10aaeb3d1a414baa7b864649d1c`.

The blocked attempt's raw assistant/action journal is preserved at
`docs/evidence/formal_v23/screening/incident_20260923/rank_004_slot_01_raw_assistant_outputs.jsonl`
with SHA256:
`fcd2187909bafe2bf427fca7b7e9dfaceafd9b9c378f66c6cf6ed608d9f9f045`.

## Root cause

The model emitted the unchanged student command:

```text
python3 -m http.server 9090 --directory /home/user/mock_api &
```

The foreground shell returned, but the background server inherited the
Apptainer stdout/stderr pipe.  Host-side `subprocess.run(...,
capture_output=True)` therefore waited for pipe EOF until the 300-second
command timeout plus the 30-second outer watchdog elapsed.  The event is
`OuterLifecycleTimeoutError`, not reward `0`, parser failure, or task failure.

The event JSONL is preserved with SHA256:
`e76ad44daccd2153d9ed108101d2eb79b6167f7274293350e183ca374e3ff771`.

## Repair boundary

The repair is limited to project-owned adapter output/lifecycle plumbing and
model-free regression tests.  It must preserve the exact student command,
H8/Qwen3-8B/4096 sampling contract, task/verifier bytes, timeout semantics,
persistent instance, late verifier isolation, reward semantics, and frozen
ordering.  The only permitted replay is one exact infrastructure retry of the
unsealed rank-4/slot-1 key after the repair commit and tests pass.

The full machine-readable incident record is
`docs/evidence/formal_v23/screening/incident_20260923/formal_v23_stdio_lifecycle_incident.json`.

At capture, free space was `1515062296576` bytes; the screening runner had
exited; GPU inference/training was idle; and optimizer, critic, teacher, and
formal-evaluation counters were all zero.  The unrelated AgentWorld process
was not touched.
