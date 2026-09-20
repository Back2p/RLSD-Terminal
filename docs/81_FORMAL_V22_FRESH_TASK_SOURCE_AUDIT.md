# Formal v2.2 Fresh Terminal Task Source Audit

## Status

`TASK_PLANNING_FOR_SUPERVISOR_REVIEW`

## Background

Formal v2.2 的目标是验证：

`Hindsight Turn Credit` vs `Hierarchical Credit`

是否能够改善 Terminal Agent 的强化学习效果。

当前已经完成：

- RLSD / Hierarchical Credit 机制设计；
- SkyRL + Terminal runtime 验证；
- Endless 历史 pilot 结果复盘；
- TermiGen Formal screening。

当前主要阻塞不是算法实现，而是缺少适合 RL 训练的 fresh task pool。

## Current Findings

### Endless historical environment

历史 24 task 分布：

- Hard: 16
- RL-friendly candidate: 6
- Easy: 2

其中 success rate 约 `1-6/8` 的任务可提供 reward variance。

结论：

Endless 环境适合作为机制验证环境，但历史 24 task 已参与 pilot，不应直接作为 v2.2 正式训练数据。

### TermiGen

当前 screening 显示大部分任务对 Qwen3-8B 过难：

- 大量 task success rate 接近 0；
- 缺少 successful trajectory；
- reward signal 稀疏。

结论：

TermiGen 不应直接作为未经 calibration 的训练池。

## Next Objective

调查是否存在 fresh Terminal task source，满足：

1. 可复现 environment；
2. 有 verifier/reward；
3. 多轮 interaction；
4. 具有 RL-friendly difficulty distribution。

## Audit Scope

### Track A: Endless Expansion

检查：

- upstream 是否存在更多 fresh tasks；
- 是否存在 task generator；
- environment/verifier 是否完整；
- 是否可以构建新的 train split。

### Track B: Existing Terminal Datasets

调查：

- TermiGen
- Endless Terminals
- TerminalWorld
- Terminal-World
- CLI-Universe

关注：

- task 数量；
- environment availability；
- verifier availability；
- difficulty calibration 可能性。

## Recommended Calibration Protocol

禁止直接训练。

### Stage A: Coarse Screening

每个候选 task：

- 4 rollouts
- 固定 seed protocol

记录：

- success count；
- reward；
- failure reason；
- trajectory length；
- turn count。

分类：

- 4/4: easy/ceiling candidate；
- 0/4: likely too hard；
- 1-3/4: candidate。

### Stage B: Qualification

candidate task 追加 4 rollouts。

总计 8 rollouts/task。

目标训练区域：

`1/8 <= success <= 6/8`

避免：

- 全失败：无 reward signal；
- 全成功：无优化空间。

## Deliverable

最终输出：

`docs/82_FORMAL_V22_TASK_SOURCE_DECISION.md`

内容：

1. 可用 task source；
2. calibration 结果；
3. 推荐 training pool；
4. 是否进入 Hindsight vs Hierarchical 正式训练。

## Restrictions

本阶段禁止：

- training；
- optimizer step；
- critic training；
- teacher optimization；
- final evaluation。

目的：先保证实验变量可解释。