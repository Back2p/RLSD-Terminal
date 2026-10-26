# 下一步实验决策（一页）

## 现在知道什么

1. **能力分数没有显示 C3 超过历史扩展 SFT**：Step3 R4 是 28/40（70%），历史扩展 SFT 也是 28/40，M3 历史为 24/40。Step3 与历史扩展 SFT 初始化字节关系未证实，DEV40 已反复观察，R4 还有 18 个 length/parser failures。当前不能判断方法的因果收益。
2. **C3 真实跑过三次更新**：48 个训练 rollout、31 个成功；24/48 Episode advantage 非零；118/272 Turn advantage 非零，覆盖 199,929/430,085 Action token；Critic 没有 fallback；Trainer 日志显示 RLSD 指标非恒等、每步完成一个 optimizer update。它证明“链路运行并产生信号”，不证明梯度相对 GRPO 方向更好。
3. **主要信号瓶颈是组内 reward 同质**：每任务每步仅 4 个 rollout，U1/U2/U3 分别有 3/2/1 个全同 reward group。第四批 16/16 reward=0 时，outcome GRPO advantage 全零；乘法型 Hindsight/RLSD 都无法从零创造信号。这个不是简单的 Critic JSON 或生成截断问题。
4. **Hindsight 公式需补充语义定义**：当前仅按相对 Critic z 缩放 Episode A，不翻转方向；失败轨迹的 `score=0,z>0` 会增大负 A，成功轨迹低 z 会减小正 A。动作语义证据缺失，不能现在改公式，但下一轮必须记录 Critic 输入/证据理由并定义正负分含义。
5. **RLSD 的效果归因还不够**：每个已记录 batch delta 非零约 59–61%，effective-change 日志为 15.03%/32.49%/43.20%，但 U2 的后者大于逐 Turn 非零 A 的 29.97% token share，无法由保存记录解释。需下一轮以整数分子/分母、全局 reduce 后指标及 per-rank 校验解决；未保存逐 token权重，不能讲“RLSD 改了某类 shell token”。

## 决策

### 当前：`A3_OLD_C3_MATCHED_GO = NO_GO`

不建议只从一个新重建目录启动 A3，再拿它和旧 Step3 比。当前没有证明 A3 能复用和 C3 相同的 v12 R0 bytes；也没有证明存在全新、未参与讨论/调参的独立评估任务池。仅有 DEV40 时，最多能做描述性比较，不能回答盲测泛化。

### 下一项值得批准的路径

1. 若可以安全保存并证明旧 v12 R0 的 exact bytes，同时找到未用过的 held-out task pool：做**一次 3-update、48 on-policy rollout 的 GRPO A3**，以旧 Step3 为 C3 匹配对象，并在同一新任务槽位上配对评估。冻结 A3 前不要看结果；不复用 C3 轨迹。
2. 若旧 R0 exact identity 找不回，但还想回答方法问题：选一个可长期保存、一次性完整哈希且来源清楚的新 R0，**同时新跑 A3 与 C3**，两臂从同一 bytes 独立初始化，3 updates、48 rollouts/臂；在新 held-out task pool 配对评估。不要仅重跑 A3。
3. 若目前找不到未使用评估池：先不投 GPU 做“性能胜负”实验。要么获得/构建新 held-out 任务与封存 verifier，要么把后续实验明确降格为训练机制研究，DEV40 只作次要开发集观测。不得从 DEV40 失败题反向构造 TRAIN 或 Critic 提示。

## 是否值得先做消融？

现在立刻做 GRPO/Hindsight/RLSD 三个独立消融，收益有限：R0 未锁定、C3 只有单 seed/3 步、训练任务小且组方差稀疏、无可信新评估集，且当前 RLSD 汇总分母还有未解不一致。合理顺序是先形成一个可识别的 A vs C 配对；若组合有效或机制信号出现矛盾，再追加 Hindsight-only B，分开归因。单看当前 28/40 与 28/40 不能得出“C 没用”或“C 有用”。

## 明确边界

- 这是研究建议，不是新 GPU/训练/评估授权。
- v12 已完成 global_step_3；U4 已尝试但没有第 4 次 optimizer update；原 claim、日志和历史评估不动。
- `31/48` 是 TRAIN verifier reward，`28/40` 是 DEV40 Step3 R4，二者不能横比。
- 需要为下一轮新 Claim、模型身份、资源和评估另行授权。
