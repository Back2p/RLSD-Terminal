# Task 16 Amendment 004 — Runtime Freeze and Invalid Pre-Freeze Attempt

Status: `APPEND_ONLY_ENGINEERING_AMENDMENT`

Date: 2026-09-17

## Scope

This amendment records runtime corrections discovered after the Task-16
training authorization and quarantines the first baseline/seed-17 attempt. It
does not change tasks, seeds, schedule, model initialization, optimizer,
credit coefficients, endpoint, evaluation set, or analysis rule.

Blind evaluation remains `0/144`.

## Invalid attempt

The first attempt used the runtime wiring before this amendment was committed:

- condition: `baseline`
- seed: `17`
- preserved run directory after quarantine:
  `/mnt/data/ywj/task16_hierarchical_gate_v1/runtime/invalid_attempts/baseline_seed17_pre_runtime_freeze_20260917`
- original run directory:
  `/mnt/data/ywj/task16_hierarchical_gate_v1/runs/baseline/seed_17`
- observed optimizer updates: `2`
- evidence: preserved `logs/training.log` and launcher log under the quarantined directory
- status: `INVALID_PRE_RUNTIME_FREEZE_ATTEMPT`
- disposition: excluded from Task-16 analysis; never resumable

The attempt was stopped immediately after the runtime-freeze decision. Its
observed rewards and logs are retained as engineering evidence only and were
not used to change any scientific setting.

The next baseline/seed-17 run starts from the original frozen Qwen3-8B model
with `policy_update_steps=0` in a new clean run directory.

## Runtime corrections frozen by this amendment

1. The server mirror is synchronized to the repository implementation of the
   real hierarchical path. SkyRL's pinned worker performs the teacher forward
   on teacher-only guideline context and applies the frozen RLSD token formula;
   the turn-credit overlay supplies `A_turn`, so the worker's token sign is
   `sign(A_turn)`.
2. Runtime dataset/config adapters are append-only views. They preserve all
   frozen scientific fields and change only YWJ-owned loader/output paths.
3. Pinned SkyRL rejects `max_ckpts_to_keep=0` before launch even when
   `ckpt_interval=0`. Runtime configs therefore use `max_ckpts_to_keep=1`,
   retain `ckpt_interval=0`, and preserve the single semantic
   `update_5_final` export policy. This is a validation compatibility fix,
   not a training or checkpoint-budget change.
4. `RAY_TMPDIR` is moved to the short YWJ path
   `/mnt/data/ywj/t16_<condition>_<seed>` to satisfy Ray's 107-byte Unix
   socket limit. No system or shared path is used.

## Frozen implementation evidence

The following hashes identify the runtime used after this amendment:

| Artifact | SHA256 |
|---|---|
| `scripts/turn_credit_pilot_train.py` | `a7c845923fcc839af749f42b6460b8688f7693a44d1b0761b42128ae89ec2bc7` |
| `scripts/materialize_task16_runtime_config.py` | `042368b18b80056aacde8fdaad8701996e5e8052e4461e6578345b6de412217f` |
| `scripts/verify_task16_runtime_config_adapter.py` | `e9aa80da92ce42397cf636084a14ced6a7f00f9ff678eac01f88afe6491b8fc8` |
| `scripts/run_task16_one.sh` | `da968b7dac07957b0ab7ab286497b1e193370a155043af315d7a5a5420033261` |
| `scripts/prepare_task16_runtime.py` | `38bc11b3451db58d50a9217bd7847772e17b4fbdd23c3a9d5d01611e8790aa0a` |
| `scripts/append_task16_recovery.py` | `62141f7d7e67596e7672669a14e1cf1e7a8fb803abea09ea0d740481cce06f7e` |
| frozen schedule | `c4b7856b221d5e336494fdf67be5fa59e6529c6ba8490023c5e7bf352c5d85cf` |
| frozen teacher guidelines | `d67b289865572270abbf82b1f7ea0367f6155967cb6eef779ad2eb6c73dd5241` |
| frozen training manifest | `746e1fde72526119651a3cea597a1d34bf89e37aadd5cf5a595b5643a268d3db` |
| runtime schedule adapter | `cc16821359e5beb3a4755fdb46c5b1661fda297ac9515fee78c9f628613b976b` |
| runtime guideline JSONL | `d50dca0b9c6d0b4fe488eb816d90a4926fb24a4cae6612ec99089a522d4c1360` |

The six runtime config files passed the field-level adapter gate: all
differences from their frozen counterparts are limited to loader/output paths
and the two validation/lifecycle paths described above. The hierarchical
config retains `terminal_rlsd.enabled=true`, `lambda=0.5`,
`reweight_clip_range=0.2`, `oracle_required=true`, and the frozen `A_turn`
sign source.

## Safety and protocol state

- no sudo or system configuration changes;
- no other-user files or processes modified;
- all Task-16 writes remain below `/mnt/data/ywj`;
- no blind task received a reward rollout;
- no formal result includes the invalid attempt;
- scientific protocol: unchanged.
