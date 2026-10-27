# C3：Episode → Turn → Action Token 信号审计

## 结论先行

v12 的三个已提交更新不是“只写了算法代码”：训练记录显示 Episode GRPO advantage、Hindsight Turn advantage、Teacher/Student token log-prob 差和 RLSD effective advantage 都进入了生产训练，且三次真实 optimizer step 均完成。但这证明的是**机制运行/信号非恒等**，不是 Hindsight+RLSD 优于 GRPO，也不是 DEV 能力提升。

前三次更新合计 48 个 TRAIN rollout，Verifier reward 成功 31/48（64.58%，训练批次观察值）。24/48 个 Episode 的 GRPO advantage 非零；Hindsight 将 118/272 个 Turn 的 advantage 变为非零，涉及 199,929/430,085 个 Action token（46.49%）。Critic 48/48 个已训练 Episode 的解析有效、无 fallback。第四批额外尝试了 16 个 Episode，Critic 16/16 有效，但 16/16 reward=0，导致 GRPO Episode advantage 全零、Turn advantage 全零；在更新门禁处停下，没有第四次 optimizer update。

## 按更新统计

| 更新/尝试 | Reward | 4 个 task group 中有组内差异 | 非零 Episode A | Turn 记录 / 非零 Turn A | Action token 总数 / 非零 Turn A token | Critic 有效 / fallback | 实际 optimizer |
|---|---:|---:|---:|---:|---:|---:|---:|
| U1 | 11/16 = 68.75% | 1/4 | 4/16 | 101 / 25 | 142,221 / 37,017 (26.03%) | 16 / 0 | 1 |
| U2 | 11/16 = 68.75% | 2/4 | 8/16 | 89 / 28 | 141,764 / 42,490 (29.97%) | 16 / 0 | 1 |
| U3 | 9/16 = 56.25% | 3/4 | 12/16 | 82 / 65 | 146,100 / 120,422 (82.42%) | 16 / 0 | 1 |
| U4 attempted | 0/16 aggregate; row-level reward vector unavailable | 0/4 (all groups uniform by aggregate evidence) | 0/16 | 101 / 0 | 150,394 / 0 | 16 / 0 | **0** |

U1–U3 的每组是 4 个同任务 rollout。Group reward pattern 原文和逐任务 ID 见 [CSV](derived/C3_UPDATE_GROUP_METRICS.csv)。只有混合成功/失败组能产生非零 outcome-normalized GRPO advantage；因此 U1/U2/U3 分别只有 1、2、3 个任务组有组内奖励方差，恰对应 4、8、12 个非零 Episode advantage。这里的“零方差组”是**组内 reward 方差为零**，不是“整个 update 的所有 loss 必定为零”。

U4 的 `reward_mean=0.0` 来自 trainer log 的 `avg_raw_rewards: 0.0`（16 条）和 Issue #26 Phase-A closeout；逐 Episode reward rows 没被写入 credit provenance。报告只将它标为聚合证据，未伪造 16 条 reward 行。U4 的策略 advantage 信号为零，但不能由此断言总 loss 数学上严格为零（配置中仍有 KL loss 项）；事实是批次在进入训练数据转换/optimizer 前被门禁拦下，未观察 U4 backward 或 optimizer。

## Episode → Turn：Hindsight 真正做了什么

实际冻结参数来自 v12 config：`condition=hierarchical`、`critic_beta=0.5`、`critic_criticality_clip=1.0`、Critic score 范围 `[-1,1]`。对同一任务组内所有已评分 Turn 计算相对 score z，并裁剪到 `[-1,1]`，再按：

```text
A_turn = A_episode × (1 + 0.5 × z_critic)
```

所以倍率仅落在 `[0.5, 1.5]`，不会改变 Episode advantage 的符号；它只放大或减小既有方向。`uncertainty` 被记录，但公式没有使用它。若 `A_episode=0`，任何 Critic score/z 都仍给出 `A_turn=0`。这解释了 U4：Critic 有 101 个有效 Turn 数值，score 也有变化，但 Hindsight 无法从全零 GRPO advantage 中恢复训练信号。

前三步共 118/272 条 Turn 的 `A_turn != 0`。按 Action token 数加权，Turn-level 非零信号覆盖 46.49% Action token；每步分别 26.03%、29.97%、82.42%。U3 的增加主要来自该批 4 个 task group 中 3 个组有混合 reward 以及 Critic z 对 Turn 的重分配，不能将其解读为“模型已经学得更多”或性能改善。

## Critic：输出可解析不等于评分语义已验证

- 四个已记录批次共 64 个逐轨迹 Critic response；64/64 `parse_status=VALID`、`stop_reason=stop`、0 fallback。Critic events 是批量请求事件：22 个 `STARTED`、22 个 `COMPLETED`；STARTED 的 `requested_trajectory_count` 合计 64，completed 的 returned count 也合计 64。不能将 44 条事件误读为 44 个评分。
- U1–U3 共 272 个 Turn score 的分布：`-1:205`、`0:21`、`0.3:4`、`0.5:9`、`0.75:1`、`1:32`。其中 75.37% 为 -1，提示输出集中在边界；没有 calibration/reference labels，不能判断这些是准确的强负 credit，还是 scale 使用过于粗。
- Critic prompt 使用 task、每 Turn 的 action/observation 和 episode 终局数值 reward；没有 verifier 的文本反馈。代码对 task/action/合并 observations 分别设置 4000/2400/2400 字符 cap；逐记录实际 prompt 与是否截断没有保存，所以真实截断数和关键事实丢失率为 `NOT_OBSERVABLE`。
- 生产 prompt 优先使用 `environment_action`（环境执行的规范化命令）而非 raw `generated_action`。这适合评价执行后果，但目前无法判定 Critic 是否把 parser 规范化文本与原始采样动作结构混为一谈；没有保存的输入文本/评分理由不能支持这类判断。
- v12 上下文预算诊断记录 `student_prompt_plus_action=40,704`、`teacher_prompt_plus_sampled_action=40,704`，模型窗口 `40,960`（预算余量 256）；Critic prompt + 1024-token JSON output 预算为 `37,632`。这是预算边界摘要，不是每条样本实际 prompt 长度/截断状态；训练证据没有逐 Student response finish_reason，不能据完整 episode 推断从未发生单轮 Action 截断。
- 当前 Critic response schema 只有 `turn_index / credit_score / uncertainty`，没有自然语言理由、证据 span 或 verifier feedback。**因此 Task35 能检验数值和公式，不能判定具体某个命令是否应该得正分/负分。**有限真实数值例子见 [C3_CRITIC_SEMANTIC_CASES.md](C3_CRITIC_SEMANTIC_CASES.md)。

## 一个值得正视的方向问题

此次审计没有发现“失败 episode 中正 Critic score 且正 z 把负 advantage 加得更负”：U1–U3 这类 Turn 为 **0 条、0 token**。原先对“高正分失败 turn 被放大惩罚”的具体猜测不成立。

但发现一个更微妙的可观察模式：失败 Episode 中有 9 个 `score=0, z>0` 的 Turn，共 20,562 Action token；公式把这些 Turn 的负 advantage 放大（例：`A_episode=-0.8660, z=0.4185 → A_turn=-1.0472`）。成功 Episode 中有 54 个 `A_episode>0, z<0` 的 Turn，共 89,858 Action token，正 advantage 被削弱。这是由“跨 rollout 相对 z × Episode A”直接推出的方向，不足以判断语义错，因为没有这些动作/观察文本；但它说明必须先定义 score 语义：若 score 表示“对成功有帮助程度”，失败轨迹里相对较高的 turn 不应未经解释地受更强负更新；若 score 表示“错误/风险重要度”，当前符号也需要用验证过的标签说明。

## Turn → Token：信号和 token 质量

Actor 保留每个 Turn 的真实采样 Action token IDs/hash，Teacher target 与这些 Student IDs 相同；`loss_mask` 只选 Action token。配置为 `loss_reduction=token_mean`。Turn advantage 在一段 Action token 上重复，因此相同 advantage 的长 Action span 对总 token loss/梯度质量贡献更多：U1–U3 最长四分之一 Episode 分别占 31.86%/37.28%/45.76% Action token；最长四分之一 Turn 分别占 51.11%/47.83%/55.03%。这不是实现错误，但不是“每个 Episode 等权”的目标。GRPO A3 必须保留相同 token_mean/采样 Action mask 才能公平比较，并同时报告按 Episode 等权的补充指标。

RLSD 实际实现为（仅对 action mask 生效）：

```text
delta = stop_grad(logp_teacher - logp_student)
w_raw = exp(sign(A_turn) × delta)
w_clip = clamp(w_raw, 0.8, 1.2)
w_eff = 0.5 + 0.5 × w_clip  # 实际范围 [0.9, 1.1]
A_token = A_turn × w_eff
```

所以 RLSD 只改变**已有 advantage 的幅度**，不改变符号，也不为 `A_turn=0` 创造信号。配置 `lambda=0.5`、clip range `0.2`；Teacher 是同一初始化/当前 actor 权重上的 no-grad forward，输入带合法 TRAIN-only guideline，不是独立训练的教师模型。

| 更新 | Teacher−Student delta mean / abs mean | delta 非零比例 | 记录的 RLSD effective-change 比例 | 原始 exp 权重 clip low/high | optimizer / grad norm |
|---|---:|---:|---:|---:|---:|
| U1 | -0.1120 / 0.1601 | 60.95% | 15.03% | 1.54% / 1.23% | 1 / 0.1300 |
| U2 | -0.1126 / 0.1618 | 61.17% | 32.49% | 2.47% / 3.67% | 1 / 0.3290 |
| U3 | -0.1057 / 0.1515 | 58.56% | 43.20% | 3.51% / 4.83% | 1 / 0.3561 |

`weight_mean` 的记录是未裁剪的 `exp(...)` 诊断，出现巨大数值；它不是训练实际使用的有效倍率。有效倍率经过 clip 和 lambda 插值，被限制在 0.9–1.1。日志显示 RLSD 分支确实执行且 Teacher/Student delta 非零，但无法从现有证据计算“相对同一批同一参数的 plain GRPO 梯度改变量”或 token 语义类别分布。

**需要特别解释的指标不一致：** U2 的日志 `effective_advantage_changed_ratio=32.49%`，大于从逐 Turn provenance 算出的非零 Turn-advantage Action-token share 29.97%。若二者确实使用同一 Action-token 总体且 `A=0` 位置不变，前者不应大于后者。实现中 ratio 在 rank/chunk 内先算，再由训练状态路径汇总；日志没有保存逐 rank 的分子、分母/归并权重，当前证据不能定位是 metric reduction 口径不同还是记录/聚合问题。**因此日志值可证明有非平凡 RLSD 变换，但不可和 Turn-level fraction 直接作百分点比较；下一轮必须记录全局整数 changed-token count / active-action-token count。**

## 训练与能力结果的边界

前三次训练 reward 是 31/48，不是独立评估。Step3 checkpoint 已成功导出，Step3 的固定 DEV40 R4 是 28/40；历史扩展 SFT 也是 28/40、M3 是 24/40，但初始化身份不一致未证实、DEV40 被反复观察，不能作因果或盲测结论。R4 有 18 个 4096-token length/parser failures；必须与分数一同保留。

完整逐更新数字、group reward pattern、证据源行与日志指标见 [C3_UPDATE_GROUP_METRICS.csv](derived/C3_UPDATE_GROUP_METRICS.csv)。每条 turn evidence 只记录可核验的 token 数、采样 token SHA、Critic 数值、A/Z、response hash 等；没有虚构逐 token log-prob/weight 行，缺失字段显式标 `NOT_SAVED`。
