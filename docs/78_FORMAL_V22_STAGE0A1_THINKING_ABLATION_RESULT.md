# Formal v2.2 Stage 0A.1 — Thinking Ablation Result

Status: `STAGE0A1_COMPLETE`

This document seals the primary DEV-only action-format diagnostic. It does not
authorize Formal v2.2 training, Hindsight critic execution, RLSD teacher
forward, or blind evaluation.

## Frozen protocol and execution

- Protocol freeze: `4b857af3c5f2bd4b95b9e6b11b26a34813f52029`
- Mode-propagation audit: `ccd8533`
- Primary cells: `thinking_on/G=4096` and `thinking_off/G=4096`
- Context limit: `40960`
- Max input length: `40960 - 4096 - 256 = 36608`
- Tasks: the same 12 permanently DEV-only tasks in frozen order
- Paired seeds: `42, 43, 44, 45`
- Rollouts: `48 + 48 = 96`
- Horizon: `4`
- Parser and stop strings: unchanged and shared by both cells
- Reward: recorded for audit only; never used for selection or resampling

The inference implementation and append-only engineering recoveries are
recorded by commits `53b5c866`, `b69b896b`, `fdf4e1ad`, and `1ec9228b`.
The first completed ON cell was preserved byte-for-byte; the OFF cell resumed
from `0/48` after the pre-inference recovery. No model request was resampled.

## Results

| Cell | Rollouts | Fully parser-valid | Parser-invalid turns | Near-cap turns | Finish reasons | Command timeout | Lifecycle failures | Gate |
|---|---:|---:|---:|---:|---|---:|---:|---|
| Thinking ON, G=4096 | 48/48 | 43/48 (89.58%) | 5/189 (2.65%) | 2/189 (1.06%) | 188 stop, 1 length | 0 | 0 | PASS |
| Thinking OFF, G=4096 | 48/48 | 42/48 (87.50%) | 7/189 (3.70%) | 2/189 (1.06%) | 188 stop, 1 length | 0 | 0 | PASS |

Both cells satisfy the frozen mechanical gate: fully parser-valid rollout
fraction at least `0.8`, parser-invalid turn fraction at most `0.2`, near-cap
turn fraction at most `0.2`, command-timeout fraction at most `0.05`, and zero
unexplained lifecycle/teardown failures.

Rewards were identical at the aggregate level: `2/48` nonzero rollouts and
mean reward `0.0416666667` in each cell. These values are descriptive only and
did not affect any experimental decision.

## Interpretation and boundary

1. At `G=4096`, both native thinking modes pass the DEV action-format gate.
2. The severe action-format instability observed at the earlier `G=2048`
   configuration is not reproduced at this larger budget in this diagnostic.
3. This small diagnostic does not establish that thinking ON or OFF is better.
   ON is numerically one rollout higher on fully valid trajectories, while OFF
   has no corresponding advantage on the other primary metrics.
4. The result is not a reward or learning comparison. It does not support a
   claim about task-solving performance or credit assignment.

The predeclared `thinking_on/G=8192` secondary diagnostic was not authorized
or run: both primary cells passed, and the protocol says to stop after primary
success.

## Integrity and untouched boundaries

- Primary rollout rows: `96/96`
- Optimizer updates: `0`
- Backward calls: `0`
- Hindsight critic calls: `0`
- RLSD teacher forwards: `0`
- Formal/blind evaluation trajectories: `0`
- Reward-based selection: `false`
- Task replacement or post-request resampling: `false`
- Formal v2.2 training authorization: not granted

The duplicate-registration/vLLM teardown issue and the pinned SkyRL registry
import issue were handled as append-only engineering recoveries before the OFF
cell. The recovery tests reported `30 passed`; the completed ON ledger was not
rerun or edited.

## Server artifact anchors

The authoritative raw ledger, summary, execution manifest, and per-rollout raw
journals remain under:

`/mnt/data/ywj/formal_v22_stage0a1_thinking_ablation/`

The compact hashes and paths are recorded in:

`docs/evidence/formal_v22/formal_v22_stage0a1_thinking_ablation_manifest.json`

This result is sealed for Supervisor review. No subsequent inference or
training should start from this commit without a new task authorization.
