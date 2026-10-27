# C3 Critic 数值案例与语义证据边界

## 重要限制

本次可访问的 v12 Critic 证据保存了 64 条 raw JSON response、其 SHA256、turn count、parse 状态和数值 turn credits，但**没有保存对应的 task/action/observation 输入文本，也没有 Critic rationale 或每条 prompt 的截断标记**。因此下面是“数值如何进入 advantage”的真实案例，不是对模型动作的语义正确性判定。不能把 `score=0` 解释成“不重要”或“中性动作被 Critic 误判”，也不能从 hash 还原内容。

## 数值案例 A：失败轨迹中，中性分被相对排序抬高

- Update 2；task `task_000000_15ad2bda`；rollout `c090c61a4f6341c187d1f01b62b4cb9c`；Turn 0。
- Terminal verifier reward `0`；`A_episode=-0.8660239`。
- 原始 Critic response：`[ {"turn_index":0,"credit_score":0.0,"uncertainty":0.5} ]`；response SHA256 `bcbd29e4f6ef549df8b31ed7931e4112b06901f94d2bfdb723d61181d4a3cd8c`；parse `VALID`、stop `stop`。
- action token count 1,614；token IDs SHA256 `f4ea77f7615ce3b2310de2d85fe65dccfad5d619a33e2c6fd0e80339466e2f10`。
- 任务组内 `critic_z=+0.4185179`，得到 `A_turn=-1.0472472`。

结果：relative-z multiplier 让这个失败 Episode 的负 advantage 幅度增加约 20.9%。但该动作/观察内容缺失，无法判断这个方向是否语义合理。

## 数值案例 B：失败轨迹中高正分 + 正 z 的“放大惩罚”假设没有发生

在 U1–U3 的 48 个已训练 Episode 中，满足 `reward=0 AND A_episode<0 AND raw critic_score>0 AND critic_z>0` 的 Turn 为 **0**。所以当前证据不支持“失败轨迹中 Critic 高正分被放大成更强负惩罚”这一具体担忧。不得将此 0 解释成 Critic 与 verifier 语义一致，因为 action/observation 文本没有保存。

## 数值案例 C：成功 Episode 的低相对 z 会减弱正 advantage

U1–U3 中有 54 个 `reward=1, A_episode>0, critic_z<0` Turn，合计 89,858 Action token。按当前公式，它们的 `A_turn` 小于 `A_episode`。这是相对排序的直接效果；缺少动作文本，无法判断是合适地把信用转给同组其它回合，还是压低了关键成功动作。

## 证据覆盖与缺口

| 可观测 | 数值/证据 | 不可据此推断 |
|---|---|---|
| Raw response | 64 条文本，SHA 可重算，parse/stop reason 完整 | Critic 为什么给该分、是否看见关键验证失败 |
| 数值层 | score/uncertainty/z/A_turn 与 rollout、Turn、Action token count/hash 关联 | Action 属于命令/语法/验证/修复哪种 token；逐 token credit |
| Prompt 构造实现 | 代码对 task/action/observations 做 4000/2400/2400 chars cap；仅传终局数值 reward，无 verifier 文字 | 本次每条 prompt 实际长度、是否触发截断、丢了多少关键证据 |
| uncertainty | 每个 Turn 有值，config/代码可读 | 当前策略是否根据不确定性降低权重；实际答案：公式未使用 |
| Critic 请求 | 22 个 STARTED +22 COMPLETED event，累计请求/返回 64 trajectories | 额外生成 token 的确切数量；1024 是 ceiling，不是实际 tokens |

## 下一轮最小改进

不先改 Critic 评分公式或放宽/重标历史分数。若后续获得新的实验授权，只增加能区分语义与分布式记账的最小观测：保存完整、受访问控制的 Critic prompt 输入及截断标记；保存每个 Turn 的 `score/uncertainty/z/A_episode/A_turn`；对全局有效 Action token 记录 Teacher/Student delta 的分布摘要、clip 前后权重直方图以及全局变化 token 数分子/分母；再预先定义独立的 verifier-grounded credit rubric，由不看 DEV40 的标注/对照校准。原 v12 原始日志与证据保持不变。
