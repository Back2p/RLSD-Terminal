# A3：matched GRPO 对照预注册草案

**状态：设计完成；没有创建训练 Claim、没有启动训练或评估。**
本稿只冻结比较逻辑。真正的运行身份、内容 hash、GPU 授权和评估 Claim 必须在后续单独授权后建立。

## 研究问题与估计对象

问题：在同一初始化、相同 Task86 TRAIN10 在线任务调度、相同 3 次更新与 48 个 Student rollout 预算下，`C = Hindsight Turn credit + RLSD Token reweighting` 是否比 `A = ordinary GRPO` 带来更好的未参与训练/调参任务表现？

估计对象是 **Hindsight+RLSD 组合相对 GRPO 的总包效果**。A3 与 C3 单一对照不能分别识别 Hindsight 和 RLSD 的独立贡献；若未来要拆分，应另做预注册 B（Hindsight only），不在本轮自动扩展。

## C3 历史比较对象

C3 固定为 v12 已存在的 `global_step_3`，不是重新跑的 C3：3 次真实 optimizer updates、48 个训练 rollout、31/48 TRAIN verifier 成功；Step3 导出权重 SHA256 `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`；固定 DEV40 R4 `28/40`。C3 还实际多跑了 U4 的 16 条 episode 与 16 条 Critic 轨迹评分，但 U4 没有 optimizer update，必须作为 C3 额外计算开销披露。

R0 当前字节身份未证实。只在能把旧 C3 的实际 R0 和 A3 的初始化绑定为同一不可变模型时，A3 对旧 C3 才是严格匹配比较。不能用另一次同名重建替代这个证明。

## 冻结训练协议（未来执行版本）

1. **Common R0**：内容寻址的完整模型 tree manifest、tokenizer/config、merge 来源、运行前快照 hash；A/C 两臂都必须指向同一只读 snapshot。若找不到旧 v12 R0，就建立新 R0 并同时重跑 A/C 三更新；不要和旧 C3 拼成因果配对。
2. **On-policy**：每臂各自从当前策略在线采样；每个 update 的四个 Task86 task groups 都生成新 4-rollout group。不得把 C3 的 48 条 replay 当作 GRPO 的 on-policy 训练数据。
3. **任务顺序/预算**：严格复用 v12 冻结 schedule 的前 3 个 update：

   - U1：`86043975`, `1ae11682`, `7a8866ec`, `d4f2a584`
   - U2：`7a8866ec`, `d4f2a584`, `15ad2bda`, `f4786414`
   - U3：`15ad2bda`, `f4786414`, `4ad2b6d1`, `99eebca3`

   每 task 4 rollout，每 update 16，3 updates 共 48 Student episode。Task IDs 在完整协议/manifest 中使用全名；缩写只为可读。
4. **交互与生成**：`termigen_formal_v23_h8_screen` + `n20_termigen_adapter:N20TermiGenSkyRLEnv`，相同 SIF、Verifier、Task86 schedule；H8/max turns 8。`temperature=.7, top_p=.95, top_k=-1, min_p=0, max_generate_length=4096`，停止标记 `</command>`, `</action>`，保留相同 finish/stop reason 规则。输入/输出 token budget、action parser 和采样 Token ID 记录相同。
5. **GRPO/reward/loss**：binary Verifier reward；同 Task ID 的 4 个 rollout 为同一个 GRPO group；`advantage_estimator=grpo`, `normalize_reward=true`, `advantage_batch_normalize=false`, `gamma=1`, `lambda=1`, `use_kl_in_reward=false`；`ppo_loss_type=regular`, clip low/high `.2/.2`, `token_mean`, KL estimator K3、KL loss coefficient `.001`。两臂使用相同 Action-only mask 和 `task86_sampled_turn_v1`，episode/turn 不拆成新独立 GRPO group。
6. **Optimizer/更新**：BF16、FSDP2/sequence-parallel/同版本 SkyRL 与相同 rank/placement；Adam `lr=1e-6`, betas `(0.9,0.999)`, weight decay `.01`, max grad norm `1.0`, warmup `0`, one epoch/update；policy mini-batch 4、micro train batch/GPU 1、gradient accumulation 8。若运行时配置不能逐项对齐，先阻断并修 frozen config，不在看到结果后改参数。
7. **唯一算法差异**：A3 关闭 Critic/Hindsight turn reallocation 与 Teacher/RLSD scoring；每个真实 Action token 沿用同一 episode GRPO advantage。保持公共的 rollout carrier、采样 Token 绑定、Action mask、chunked forward/backward、loss、KL、optimizer 和出口完全一致。差异仅在 A3 不重写 `A_episode→A_turn`、不计算 Teacher delta、不改 `A→A_token`。
8. **随机数**：同 seed17 和同 task/update/rollout RNG 派生规则；每臂在线采样、独立生成。记录 vLLM generator seed/state 和实际输出 token hash。由于策略更新路径不同，不要求 token 序列完全相同，也不把 seed 相同说成 paired trajectories。
9. **Checkpoint**：预先指定 global step 3 为主 checkpoint；不得按 DEV 分数挑选。保存每 update 的参数身份、optimizer/update 回执、真实训练 rollout/reward、计时和 token 预算。

## 计算预算与开销记账

| 项 | C3 已发生 | A3 预期（严格 3-update） | 公平性解释 |
|---|---:|---:|---|
| optimizer updates | 3 | 3 | 主对照相同 |
| 被更新 batch 的 Student rollouts | 48 | 48 | 主对照相同 |
| 额外 Student episode attempts | U4 16 | 0 | C3 extra overhead；不隐藏 |
| Critic trajectory scores | U1–3 48 + U4 16 = 64 | 0 | C3 Hindsight 额外推理开销 |
| Critic batched request events | 22 组 STARTED/COMPLETED | 0 | 64 个 trajectories、总 max token ceiling 65,536；不是实际生成 token 数 |
| Teacher scoring | U1–3 有 `teacher_forward_time` 日志；精确真实 forward call 数未保存 | 0 | 需以秒、token 数、rank 数实测，不由 Turn 数估计 |
| C3 teacher-forward log time | 14.3454 + 15.2571 + 15.4546 = 45.0571 秒 | 0 | 日志 timing 字段，不等同端到端墙钟或 GPU 成本 |
| total wall-clock/GPU-hours | 本次采集证据不完整 | 需记录 | 不据以上局部数字虚构总成本 |

U4 的 16 条轨迹和 Critic 计算是零优势拒绝批次，不属于 48 条有效更新预算，但必须算入 C3 实际交互/推理 overhead。

## 评估预注册

- **主评估**：40 个 slot（或预注册、规模相等的固定槽位），来源必须是当前没有用于 TRAIN、超参选择、prompt 调试或 Task35 失败案例分析的任务池；相同 Task ID、评估 seed/slot、环境镜像、Verifier、H8、解码预算、模型服务版本，对 C3 与 A3 做配对评估。
- **盲性**：任务池及 verifier reference 对训练/方法开发可见人员保持隔离，结果在两模型与评估器全部冻结后一次性解盲。若不存在这样的任务池，主结论不得改用 DEV40 冒名；DEV40 只能做次要的已知开发集描述性比较。
- **主要度量**：每模型 `success/N`、配对新增成功/丢失成功、差值 pp；同时报告 parser failure/length truncate/runtime/timeout/未完成槽位。以 task 为 cluster 汇报区间或任务级转移，不只报单一总分。
- **零假设/判读**：不预设 C 优于 A。单 seed、3 updates 是 pilot，结果用于是否扩展多 seed/是否拆 B 臂的决策，不视为最终普适结论。
- **污染防护**：严禁从历史 DEV40 的具体失败题构建训练 prompt、Critic guideline、task schedule 或修复规则；不根据 R4 结果挑 checkpoint/更新步。

## 运行前强制一致性断言（未来任务，不在本次执行）

脚本比较两臂 resolved config，唯一允许差异是算法开关/仅相应的 Critic/Teacher 资源字段、run ID、日志/证据/checkpoint/export 路径。生成两臂完整差异清单，R0 hash、data/schedule/env/Verifier/hash、seed、每组 rollouts、generation、GRPO、optimizer、loss/mask、模型版本任一不符即 `NO_GO`。Claims 必须新建且独立；旧 v12 与 DEV40 R1–R4 记录不可覆盖。
