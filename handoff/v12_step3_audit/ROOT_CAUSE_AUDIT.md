# Task117-v12 第四批全零 Reward 根因审计

审计时间：2026-10-25（服务器只读检查约 12:12 UTC）
执行身份：bfd37407f2a6e9772f55cb83cb52cbdb6796e357
Run ID：task117-rebuild-c-v12-seed17-five-updates
结论：ZERO_SIGNAL_BATCH_CONFIRMED; ROOT_CAUSE_ENV_NOT_PROVEN
训练状态保持：TRAINING_FAILED / ONE_SHOT_CONSUMED；不重试、不恢复、不改写历史。

## 结论摘要

第 4 批的全零是一个无学习信号批次，现有证据不支持把它直接判为 Hindsight/RLSD 算法失败。Trainer 记录该批 16 条序列的 avg_raw_rewards=0.0。在本协议二值 Verifier reward 合同下，这对应 0/16 成功。GRPO 组内优势因此全为零；Hindsight 的 Turn Credit 即使有数值差异，也乘在零 Episode Advantage 上，最终 101 个 Turn 的 turn_advantage 全为零。

Critic 并没有失效：第 4 批 16/16 响应解析有效、0 fallback、均以 stop 结束；记录了 101 个 Turn score（-1.0: 81，0.0: 19，0.5: 1）。更新门禁因无非零 GRPO advantage 拒绝第 4 次更新。这是 fail-closed 的预期行为，避免把零信号批次当作有效策略更新。

但现有运行没有逐槽 Verifier receipt、终止原因、超时或明确的逐槽成功字段，且两个 rollout 缺少 terminal journal。因此，任务难度、模型行为变化与环境/奖励绑定异常之间不能做确定归因。不能把全零解释为模型退化，也不能排除环境/Verifier 记录链存在异常。

## 运行进度与各批表现

| Update | Rollouts | Verifier reward=1 | 平均 raw reward | 结果 |
|---|---:|---:|---:|---|
| 1 | 16 | 11/16 | 0.6875 | 完成并保存 |
| 2 | 16 | 11/16 | 0.6875 | 完成并保存 |
| 3 | 16 | 9/16 | 0.5625 | 完成并保存；global_step_3 |
| 4 | 16 | 0/16（由二值批次均值推得） | 0.0 | 零优势门禁触发；未更新 |
| 合计 | 64/80 | 31/64 | — | 3/5 optimizer updates |

Update 4 的 0/16 是从批次均值 0.0 与二值 reward 合同推得；原始逐槽 Verifier 成功标记没有持久化，因此矩阵中会保留“聚合推导”与“逐槽未记录”的区分。

## 四种竞争解释

| 假设 | 支持证据 | 反证/限制 | 缺失证据 | 判断 |
|---|---|---|---|---|
| A. 第 4 批任务组合更难 | 4 个任务中 2 个此前未出现在前三批；另 2 个曾在此前小样本中成功过 | 不同 seed 的小样本；无冻结难度标签 | 校准难度、任务级历史覆盖 | 有一定可能，无法确认 |
| B. 三次更新后模型行为退化 | 重复出现的 task_000000_4ad2b6d1 此前 1/4，第四批 0/4；task_000000_99eebca3 此前 2/4，第四批 0/4 | 每任务每批仅 4 条，seed 不同；另外两任务无此前对照 | 可逐条比对的前三批 action/observation/reward join 与配对分析 | 可能但证据弱，不能称为退化 |
| C. Environment / Verifier / reward 绑定异常 | 逐槽 verifier 状态、timeout、termination 未保存；两个 rollout journal 缺失 | 日志有正常 batch 汇总，未见明确 verifier exception；不能据此排除静默或绑定问题 | 16 槽 verifier 原始结果、退出码、超时/终止状态及 reward 映射 receipt | 未解决，不能排除 |
| D. Grouping、seed、mask 或截断导致假零 | 冻结调度为 4 tasks × 4 rollouts；日志确认 16 sequences；Critic stop_reason=stop、无截断 | Student 每槽 finish reason 未完整持久化，无法证明所有生成未截断；group_id/逐槽 advantage provenance 不全 | per-slot group/seed/mask/finish-reason/Verifier join | 未见 grouping 错误；仍有记录缺口 |

没有发现证据表明第 4 批分组数量错误。也没有证据足以确认模型行为退化或 Verifier 异常。最稳妥的表述是：第四批真实得到全零 reward，正常触发零优势 fail-closed；全零的上游原因无法在现存逐槽证据下判定。

## 机制核对

生产 _apply_task86_turn_credit() 对 Critic 分数计算 episode 内归一化 z_score，再形成：

turn_advantage = episode_advantage * (1.0 + 0.5 * z_score)

因此，当二值 reward 全为 0、GRPO group advantage 全为 0 时，无论 Critic score 是否有差异，Turn Advantage 仍为 0。该批诊断记录 all_advantages_zero=true、critic_invalid_ratio=0、quality_gate=PASS；随后的 validate_hindsight_update_signal() 要求 all_advantages_zero 必须为 false，故拒绝更新并抛出：

ValueError: Task159-P2 rollout group has no nonzero GRPO advantage signal

该错误不是 Critic fallback，也不是 optimizer 已更新后失败。Update 4 没有完成 policy update，且没有对应 provenance 记录。前三次 update 的 checkpoint 保持原样。

## 第四批任务与轨迹概况

具体逐槽映射见同目录 BATCH_ROLLOUT_MATRIX.csv。其中 14/16 槽有 terminal action journal，2 槽没有；journal 记录 action/command、episode_id、effective_seed、rollout_slot、task_id、turn_index 等，但不含可核验的 verifier outcome、完整 observation/stdout/exit code 或终止状态。Critic diagnostic rollout IDs 与 terminal journal episode IDs 不可连接，故不做伪造 join。

## 后续建议（不修改 v12）

未来全新协议可预先定义零信号批次的处理，例如在训练前冻结“跳过该批并停止”或“有预算上限的预先指定 replacement”规则，同时保存逐槽 verifier receipt 与采样 finish reason。不得在 v12 上改门槛、补数据、重算或续训；任何未来策略都须作为新协议，不得把 v12 的零信号批次追认成更新。
