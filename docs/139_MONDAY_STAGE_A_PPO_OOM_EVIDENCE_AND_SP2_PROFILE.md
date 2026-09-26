# Monday Stage-A PPO OOM Evidence Freeze and SP2 Profile

Date: 2026-09-26
Type: engineering evidence and runtime-only recovery record
Authority: `docs/136_MONDAY_POST_ROLLOUT_PPO_OOM_RECOVERY.md` and
`codex/CURRENT_TASK.md` at `c686dc0197a8b522f3976cb9203c56c38be7b7bf`.

## Preserved Stage-A failure

The failed Stage-A attempt remains in place and is not reused as a gate result.
Its exact remote paths and SHA256 values are:

| Artifact | Remote path | SHA256 |
|---|---|---|
| Full GRPO log | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/logs/dev4_gate/grpo.stageA-tmpfix5-03470ef.log` | `2293539b91e2b7d69579c24911c69923634332aadcd899883c3328d9c1750076` |
| Accounting ledger | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/runs/dev4_method_gate_stage_a_tmpfix5/gate/grpo/metrics/accounting.jsonl` | `bda265bad57efed7f554d939cca5adada18087ebb6c93380f157a81f1a89f25b` |
| Resolved Stage-A GRPO config | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/configs/dev4_method_gate_stage_a_tmpfix5/grpo.json` | `379c750a0efaef6c446e01710abbbcdbcee2241ea2839895078655340001fff1` |

The accounting ledger records 107 target-model generation requests, 16/16
completed gate rollouts, reward 1: 8 and reward 0: 8, zero critic calls, zero
teacher forwards, and zero optimizer updates. These rollout rewards are
engineering-failure evidence only and must not be used for method comparison,
selection, or scientific claims.

The failure was after rollout generation in the policy training path:

- `FSDPPolicyRayActorBase.ppo_train()`;
- `skyrl_train/workers/worker.py:719`;
- CUDA allocation request: 9.90 GiB;
- GPU 0 free at failure: 7.16 GiB of 22.03 GiB;
- process memory reported by PyTorch: 12.96 GiB, including 12.22 GiB
  allocated by PyTorch.

This was a post-rollout long-sequence policy-training OOM, not an
initialization OOM. Stage-A evidence was re-hashed on the server before this
record was created; no Stage-A artifact was overwritten.

## Stage-B1 config profile to materialize

For all four trainable methods, for both DEV4 gate and seed17 phases, the
materializer now explicitly freezes this common runtime profile:

- policy sequence parallel size: 2;
- sequence-parallel backend: Ulysses;
- policy CPU offload: enabled;
- policy reshard-after-forward: enabled;
- policy and trainer gradient checkpointing: enabled;
- policy/ref GPU allocation: 4/4;
- training and forward microbatch per GPU: 1/1;
- vLLM inference tensor parallel size: unchanged at 4;
- exact frozen Qwen3-8B path, unchanged.

No task, seed, reward, credit, optimizer, H8, context/generation budget,
rollout-count, or training-batch field is changed by this profile. Fresh
attempt-specific config/run directories must be used; existing failed
artifacts must not be overwritten.

The first fresh SP2 configs were materialized from the pinned SkyRL base
config and passed `validate_cfg` model-free:

| Phase | Remote config directory | Manifest SHA256 | Shared normalized config SHA256 |
|---|---|---|---|
| DEV4 gate | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/configs/dev4_method_gate_stage_b1_sp2` | `f41c4ff9bbde0ac62ff25a8815e53dffbf1f98c7b10e16b399f3bd4f02963821` | `317c835fc7acaf7fc5078e9965f7b9372e484d640995c8926549b12e7b147bfa` |
| seed17 | `/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/configs/seed17_stage_b1_sp2` | `a1679c5c6e74601294069d70a714975213d90764bf9eeec8403b5cfc16049dfc` | `3cf55d4f6a31337236c7f83debacfef572947f4b68e95f48b92150cae020148f` |

Each manifest lists the exact SHA256 for its four method configs. All eight
resolved configs passed the pinned runtime's `validate_cfg`. The source repo
contains a byte-for-byte copy of these configs under
`docs/evidence/formal_v23/monday_n36_pilot/dev4_stage_b1_sp2/configs/`;
source and copied-file SHA256 values were compared before the pre-run commit.

Before the authorized single GRPO SP2 retry, regenerate all four method
configs for both phases, validate the pinned SkyRL config, and commit/push the
runtime amendment. During the gate, record actual DP size, accumulation steps,
training microbatch count, and optimizer-step count. The gate passes only with
the exact 16 trajectories and exactly one completed optimizer update, with
finite diagnostics, and matching intended update semantics. The same SP2
profile must then be used for all remaining arms.
