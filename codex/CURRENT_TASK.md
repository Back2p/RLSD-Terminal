# CURRENT TASK — Formal v2.3 DEV-Only H8 vs H16 Calibration

> Supervisor protocol:
> `docs/106_FORMAL_V23_DEV_H8_H16_PROTOCOL.md`
>
> Protocol commit:
> `6846b8668e3a2714cd74ccac8d269a932e15cba2`
>
> Accepted Phase-A seal:
> `4d5d4720573160751cb14a664badfdeec5b81a4e`

## Supervisor review

Phase A is accepted:

`PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY`

Frozen formal pools:

- blind primary: 16
- blind alternate: 8
- training-screen: 96
- total unique formal identities: 120

Do not modify these manifests.

## Execute

Read and execute exactly:

`docs/106_FORMAL_V23_DEV_H8_H16_PROTOCOL.md`

Required sequence:

1. resolve and hash the exact historical Qwen3-8B artifact;
2. reject any Qwen3-1.7B or substituted checkpoint;
3. perform read-only process/runtime preflight;
4. run 10/10 model-free DEV positive controls under r2 offline verifier runtime;
5. if 10/10 pass, execute exactly:
   - H8: 10 tasks × 8 slots = 80 trajectories
   - H16: 10 tasks × 8 slots = 80 trajectories
   - total = 160 DEV target-model trajectories
6. use paired seeds 62000..62079;
7. hold all settings fixed except max_turns;
8. analyze with the predeclared diagnostic rules;
9. commit/push result and evidence;
10. STOP.

## Formal-pool isolation

During this task:

- blind Qwen/model calls = 0
- training-screen Qwen/model calls = 0
- optimizer updates = 0
- critic calls = 0
- teacher forwards = 0
- formal evaluation = 0

## Still forbidden

- formal difficulty screening
- GRPO/Hindsight/Hierarchical training
- blind evaluation
- changing Phase-A task membership
- cleanup/deletion
- killing unrelated processes
- substituting model checkpoints
- adaptive resampling based on reward

## Deliverables

Create/commit/push everything required by protocol 106.

Then STOP.

The Supervisor will freeze the formal horizon and the training-screen
difficulty-selection rule only after reviewing this DEV result.
