# Formal v2.3 DEV H8/H16 Calibration Result

Status: `DEV_H8_H16_RESULT_SEALED`

Date: 2026-09-22

This document seals the already-completed DEV-only H8/H16 calibration. It does
not authorize a rerun, formal screening, training, critic, teacher, or
evaluation.

## Scope and provenance

- Protocol: `docs/106_FORMAL_V23_DEV_H8_H16_PROTOCOL.md`
- Protocol commit: `6846b8668e3a2714cd74ccac8d269a932e15cba2`
- Seal protocol commit: `b685a45dd2f8d67461cd974c4ed0dd555908a630`
- Result source directory: `/mnt/data/ywj/formal_v23_dev_h8_h16_20260922/run_3751b69_retry2`
- Dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Runtime version: `formal-v23-forward-only-offline-runtime-20260922-r2`
- Relay version: `formal-v23-forward-only-offline-relay-20260922-r2`
- Runner path: `/mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/repo/scripts/formal_v23_dev_h8_h16.py`
- Runner SHA256: `0cfaed91578bcb540796a69ea7569b7ad0d6c65fa0ea8eebc0a099bd4ee4318e`

The ledger and summary were copied from the server without changing any
trajectory row. The server runner is stopped and no GPU remains allocated to
this run.

## Frozen configuration

- Model: Qwen3-8B, the model identity in `evidence/.../model_identity.json`.
- Thinking: `thinking_on`.
- Generation budget: 4096.
- Context limit: 40960.
- Maximum input length: 36608, from `40960 - 4096 - 256 = 36608`.
- Horizons: H8 (`max_turns=8`) and H16 (`max_turns=16`).
- Sampling: temperature 0.7, top-p 0.95, top-k -1, min-p 0.0.
- Stops: `</command>` and `</action>`.
- Paired seed formula: `62000 + task_index * 8 + (slot - 1)`.
- Execution order: H8, then H16.

The resolved configuration is preserved in `generation_config.json`; the full
pre-inference execution manifest is preserved as `execution_manifest.json`.

## Canonical coverage checks

The sealed ledger contains exactly 160 rows:

- 80 H8 rows and 80 H16 rows;
- 10 tasks × 8 slots in each horizon;
- every seed 62000–62079 appears once per horizon;
- no duplicate `(horizon, task_id, slot)` key;
- H8 and H16 are paired by task, slot, and seed;
- no reward-based retry or adaptive resampling.

The complete raw ledger is `rollouts.jsonl`. The canonical run summary is
`summary.json`.

## Results

| Horizon | Rollouts | Reward 1 | Reward 0 | Success rate |
|---|---:|---:|---:|---:|
| H8 | 80 | 27 | 53 | 33.75% |
| H16 | 80 | 29 | 51 | 36.25% |

The observed H16 minus H8 difference is **+2 successes out of 80**, below the
pre-registered `+8/80` clear-support condition. The paired transition counts
are `0→0: 50`, `0→1: 3`, `1→0: 1`, and `1→1: 26`.

Per-task successes, in frozen task order:

| Task | H8 successes/8 | H16 successes/8 |
|---|---:|---:|
| `task_000000_015c9641` | 0 | 0 |
| `task_000000_01ee6df4` | 0 | 0 |
| `task_000000_0228cd64` | 8 | 8 |
| `task_000000_02943f57` | 2 | 3 |
| `task_000000_0319faa5` | 4 | 6 |
| `task_000000_0326fa70` | 5 | 4 |
| `task_000000_03444611` | 0 | 0 |
| `task_000000_034899ca` | 0 | 0 |
| `task_000000_036e5aea` | 0 | 0 |
| `task_000000_03886675` | 8 | 8 |

## Runtime and parser health

- DEV positive control: **10/10 PASS**; the original positive-control summary
  is preserved as `positive_control.json`.
- Lifecycle failures: 0 for both horizons.
- Horizon-hit fraction: 0.0 for both horizons.
- H8 done-before-horizon fraction: 0.3375.
- H16 done-before-horizon fraction: 0.6125.
- H8 parser-invalid turn fraction: 0.15665.
- H16 parser-invalid turn fraction: 0.18616.
- H8 command-timeout turn fraction: 0.00182.
- H16 command-timeout turn fraction: 0.01074.

There was one H16 conversation-context-limit record. It is preserved in
`context_limit_record.json` and remains unchanged in the raw ledger:

- task: `task_000000_015c9641`;
- slot: 8;
- seed: 62007;
- turn count: 9;
- generated tokens total: 36864;
- response token count: 37175;
- final reward: 0;
- termination: `conversation_context_limit`;
- parser-invalid turns: 9;
- valid sealed outcome row: yes;
- no rerun or replacement.

The available evidence does not expose a separate input-context token length;
that field is recorded as `null`, not inferred. The summary counts this as one
H16 context-pressure event. It is not silently reclassified as an H16 success
or failure caused by task identity.

## Pre-model startup failures

Two earlier launches failed before producing a canonical model trajectory and
are preserved byte-for-byte under `startup_failures/`:

1. `run_80c59e7.log`: missing `skyrl_gym` import.
2. `run_a9d6c04_retry1.log`: legacy helper rejected the already-frozen G=4096
   configuration.

Neither attempt contributed a rollout, reward, or canonical outcome. The
successful run used the repaired runtime and explicit G=4096 configuration.

## Isolation and forbidden-counter checks

The sealed evidence records:

- formal-pool model calls before inference: 0;
- formal training-screen rollouts: 0;
- optimizer updates: 0;
- critic calls: 0;
- teacher forwards: 0;
- formal evaluation trajectories: 0;
- privileged guideline uses: 0;
- reward used for adaptive selection: false.

The formal 120-task pool, formal screening, and formal training/evaluation were
not touched.

## Decision boundary

The sealed result is **not** a formal algorithm comparison and does not itself
freeze H8 or H16. It records:

`DEV_H8_H16_RESULT_SEALED`

with diagnostic status:

`DEV_HORIZON_INCONCLUSIVE`

The Supervisor must decide the formal horizon after reviewing this sealed
evidence. No subsequent experiment is authorized by this result-seal commit.
