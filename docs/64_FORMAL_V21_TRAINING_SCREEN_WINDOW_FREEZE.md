# Formal v2.1 Training-Screen Window Freeze

Status: TRAIN_SCREEN_WINDOW_FROZEN

This report seals the model-free training-screen window after the corrected blind
manifest. No non-DEV Qwen rollout, reward screening, critic/teacher call,
optimizer update, or formal evaluation was run.

## Frozen window

- Corrected blind manifest: docs/evidence/formal_v21/formal_v21_blind_frozen_manifest_v2.json
- Corrected blind manifest SHA256: b35dbfd4d53a1b0f02af4b44a2bf5f302aad1822646d6e516e3129207e653716
- Frozen ordered universe SHA256: 3f87fcb0ce7453c61b24a1b00176f138cd600a0b214d91fe083369af3efe1baa
- Window rule: next 48 structurally-qualified candidates after the blind set, in frozen order.
- Rank 1: ordered index 14 / tcpdump_permission_denied_interface_hard
- Rank 48: ordered index 61 / jest_async_test_timeout_hard
- Ordered-index span consumed: 14–61
- Qualified identities: 48
- New candidates structurally attempted after the reused rank 1: 47
- Genuine structural failures in this window: 0

The complete compact identity/hash ledger is in
docs/evidence/formal_v21/formal_v21_training_screen_structural_ledger_v2.jsonl,
and the frozen machine-readable manifest is in
docs/evidence/formal_v21/formal_v21_training_screen_window_frozen.json.

## Evidence and recovery notes

Every window candidate passed fresh reset, pristine verifier, persistent
multi-turn state, student-phase verifier isolation, and teardown. Every server
import recorded network_used=false. The source commit remained
03bddac74ada2fa344df0e93b4a3ace2034294d1.

Two bounded evidence-recovery events were recorded without changing task identity,
task contents, dependencies, or scientific selection:

1. ordered index 16: first result retrieval was incomplete; the final sealed
   server result passed after the runner-result parser recovery.
2. ordered index 39: the first local result-copy path was wrong; the already
   completed server qualification was recovered and its archive bytes/SHA256
   matched the sealed server result. A stale relay rerun was not used as a
   scientific outcome.

Index 14 reused its already-sealed structural evidence as required; it was not
rebuilt solely because its role changed.

## Storage

- Retained server SIF bytes for the 48-window: 23260504064
- Processed relay archive bytes: 24682019328
- Server free before the first window entry: 519237709824
- Minimum observed server free before a candidate: 495360131072
- Server free after rank 48: 494951206912
- Pre-training minimum gate: 383982454448
- Current headroom above that gate: 110968752464
- Local host free after rank 48: 32700293120 bytes (read-only measurement; no broad cleanup).

Archives and exact candidate Docker images were removed only after server archive
hash/size, SIF hash/size, and structural evidence were available. Server SIFs
and compact evidence remain.

## Scientific counters and stop boundary

- Non-DEV model calls: 0
- Target-model reward rollouts: 0
- Screening outcomes observed: 0
- Optimizer updates: 0
- Formal evaluation trajectories: 0

This task is complete at the window freeze. Do not run Qwen screening, apply the
2/8–6/8 rule, select the six training tasks, generate guidelines, train, or
evaluate until a separate Supervisor task authorizes it.
