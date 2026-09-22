# Formal v2.3 Process Resolution and Storage Cleanup Result

Status: `FORMAL_V23_STORAGE_CLEANUP_PASS_1P5TB_SEALED`

Protocol: `19329f70ab2950cede0acb0c398e24d8bf7c1e1d`  
Current task: `94a2e87d33d5d84c0c9c6a618308431d1651363d`  
Verified: `2026-09-22T14:45:47Z`

## Result

The server ledger hash and final free-space value match the authorized cleanup
protocol:

- ledger: `/mnt/data/ywj/formal_v23_process_resolution_ledger_20260922.json`
- ledger SHA256: `5ec952bbd59c00ab26fb250e71bcd6728f8ee2d0b6a6e8fdb1f496f0f342481f`
- final available bytes: `1,515,289,047,040` (about 1.515 TB)

The following exact historical roots were removed after owner, open-file,
process-tree, and submount checks:

| Root | Recorded size | Process action |
|---|---:|---|
| `/mnt/data/ywj/formal_poc_v1` | 329,491,017,728 B | 48 targeted SIGTERM; 0 SIGKILL |
| `/mnt/data/ywj/task16_hierarchical_gate_v1` | 208,537,944,064 B | 2 targeted SIGTERM; 0 SIGKILL |
| `/mnt/data/ywj/turn_credit_pilot_v1` | 198,588,493,824 B | 93 targeted SIGTERM; 0 SIGKILL |

All targeted process trees exited, open-file count was zero, and deletion was
verified. No broad process command was used.

## Protected assets and current experiment integrity

- `fourway_20260908/runs`: present and untouched.
- AgentWorld: separate process and path untouched.
- Current Formal v2.3 processes: 0.
- GPU compute applications: 0.
- Qwen3-8B identity: all sealed config, tokenizer, index, and five weight-shard
  hashes match the prior DEV identity.
- Phase-A manifests: 16 blind primary, 8 blind alternate, and 96
  training-screen identities; 120 unique tasks with no role overlap.
- Phase-A and cleanup counters remain zero for model calls, target-model reward
  rollouts, optimizer updates, critic calls, teacher forwards, and formal
  evaluation trajectories.
- r2 offline runtime, relay, and bundle hashes match the frozen evidence; all
  120 required SIF paths passed existence and byte-size checks.

## Boundary

This commit seals storage/process resolution only. It does not start the DEV
benchmark, formal training, blind evaluation, H16 screening, or
Terminal-Bench. The next authorized step is the H8 diversity-aware screening
under Protocol 109, beginning with the frozen 96-task batch and the 1.1 TB
free-space guard.

The compact machine-readable evidence is:

`docs/evidence/storage/formal_v23_storage_seal_20260922.json`

The full process-resolution ledger is retained at:

`docs/evidence/storage/formal_v23_process_resolution_ledger_20260922.json`
