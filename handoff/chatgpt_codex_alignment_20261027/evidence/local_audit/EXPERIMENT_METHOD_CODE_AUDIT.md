# RLSD-Terminal：实验沿革、方法与生产代码核对

审查日期：2026-10-27。性质：只读研究审查，不是新一次训练准入。

## 先给结论

1. **不是只做了 RLSD，也不是依次训练四个独立模型“SFT→GRPO→Hindsight→RLSD”。** 当前 Task39 从同一 R0 分叉：A 使用普通 GRPO；C 在 GRPO 的优势上加入 Hindsight 轮级缩放，再加入 RLSD token 级缩放。
2. **训练闭环已经真实跑通。** Task39 两臂均有 48 条训练 Episode、四个 Policy rank 各 3 次完成记录、退出码 0 和最终 HF 导出。C 有真实 Teacher 调用和非零 RLSD 指标。不能继续说“optimizer 还是 0 次”。
3. **方法收益尚未由当前配对实验回答。** Task39 正式 64+64 评估尚无成绩；旧 Step3 的 DEV40 28/40 不构成相对同一 R0 的因果增益证据。
4. **当前实现是 Terminal 迁移变体，不是原论文实验的逐项复现。** 核心 RLSD 公式相符，但 Teacher 同步、混合系数日程、KL、任务、模型、采样和规模都存在明确差异。Hindsight 是项目自行设计的组合模块。
5. **还有具体问题值得处理。** Critic 输入字符截断、评分方向语义、两套轮级归一化实现、非有限 Teacher 分数处理、optimizer 计数与状态收尾、指标汇总口径等。它们的证据强度不同，不能全部称为已经破坏本次训练的 bug。

## 1. 本次看了什么，没做什么

核对了本地生产源码、历史报告、实际服务器 Task39 A/C 日志/配置/状态/索引/分 rank 更新回执，以及 Task115 SFT 原始日志与执行器。对原论文和官方迁移来源作了方法核对，另用服务器固定 Python 做两项 CPU 负向探针。

- 审查 checkout HEAD：`6b82e6903902f600a903e7dd1c6215858cfb987a`。
- Task39 实际执行代码：`6941a1a4a1def9086b0f82c2a52829a7da2f993d`。
- 本地与服务器 `turn_credit_pilot_train.py` SHA256 相同：`95d605befc29f77175541803f687e1dcd32d8779b0ebc6bbc6faff649d67aabf`。
- 本次服务器快照时间见 [server_training_snapshot.json](server_training_snapshot.json)。没有重新哈希大模型、启动 CUDA/Ray、运行任务/Verifier、删除文件或修改生产代码。
- 没有读取新留出任务的隐藏答案。5/16 SIF 和 snapshot 502/503 是此前已交付的构建状态，本次没有重新发起构建或验证软件源恢复。
- 历史结果按对应报告整理，没有重新执行每个历史实验；因此本报告不是“所有历史字节与所有运行均完全复审”的认证。

## 2. 从最初到现在：几条路线不能混成一条曲线

| 阶段 | 实际做了什么 | 结果与证据边界 |
|---|---|---|
| 迁移与初始 PoC，2026-09 | 将官方 RLSD 的 token 优势变换移植到 SkyRL + Endless Terminal；保留 Action mask，增加 TRAIN-only 特权 Teacher 输入 | 先解决容器、模型与环境，再做 GRPO/RLSD 比较；不等于原论文规模复现 |
| Formal v1 / Task11 | 5 个 seed，GRPO 对纯 Terminal-RLSD，每次 20 更新；640 条评估轨迹 | GRPO 35.31%，RLSD 30.94%；配对差 −4.375pp，报告的 95% CI 包含 0。没有支持正收益。与今天 R0/DEV40 不是同一实验 |
| Task12 机制分析 | 分析已有 token 权重与有效优势 | 信号非零但多数权重靠近 1；提出轮级信用分配方向。不是证明 Hindsight 必然有效 |
| Task14 轮级 pilot | GRPO、NLL-turn、Hindsight-turn，2 seeds、每次 5 更新 | 均值 28.125%、31.25%、37.5%；极小评估池，只是方向性 pilot |
| Task16 组合 pilot | GRPO、Hindsight、Hindsight+RLSD，2 seeds、每次 5 更新 | 37.5%、43.75%、47.92%。组合相对 Hindsight 仅多 2/48 成功槽；不足以证明稳定优势 |
| 扩大环境池与后续生产路径 | 环境资格验证、任务池筛选、Verifier 与采样上下文合同修复 | 许多属于基础设施和数据合同工作，不能累计为模型能力提升；早期结果也不能自动认证后来改写的 Worker |
| M0、旧 M3、扩展 SFT 候选 | 建立后续模型基线；Task115 保存 LoRA，Task117 后处理合并 | 旧 M3 DEV40 24/40，扩展 SFT 候选历史 28/40。M0 是项目别名，不能直接写成未经微调的官方 Base |
| Task159–162、Rebuild v1–v11 | 依次修复启动、原始 Token 绑定、Teacher/Generator 接口、Critic 输出预算、显存和 SP entropy 等 | 多次失败属于训练尚未闭环；不能当作算法负面分数。已消费历史保持原样 |
| Rebuild v12 / Step3 | 真正完成前三次 Hindsight+RLSD 更新；第四批 reward 全零，未产生第四次更新 | 保存了 Step3；零 Episode advantage 经乘法仍为零，暴露信号局限 |
| Step3 导出与 DEV40 R4 | FSDP→HF、CPU 加载、运行时修复后完成正式 40 槽 | 28/40。R1–R3 是 NOT_RUN，不是 0/40；R4 有 18 次 length/parser failure，不能称“无截断的能力测量” |
| Task35/36 | 溯源与信用信号审查；保存易失 R0 到持久化存储 | 当前 R0 与历史 merge tree 匹配；不能倒推补证 v12 启动当时的加载字节 |
| Task37/38 | 计划同 R0 对照，但旧冻结 SIF 无法恢复 | 未训练，未产生 A/C 分数；不应记实验失败率 |
| Task39 | 新环境协议，同 R0 训练 A=GRPO、C=Hindsight+RLSD，各 3 更新/48 Episode | 两臂训练已完成；评估集曾隔离，当前替代 16 项继续保留；等待环境构建后各 64 槽配对评估 |

历史证据：`docs/24_FORMAL_MULTI_SEED_POC_REPORT.md`、`docs/26_TASK12_POSTHOC_NEGATIVE_RESULT_DIAGNOSIS.md`、`docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md`、`docs/36_TASK15_HIERARCHICAL_GATING_PILOT_REPORT.md`、`docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md`。

**不能把不同任务集、seed、预算、初始化和实现版本的上述百分比画成同一条“持续提升曲线”。** 历史 Flash/Pro 的成绩也应回到各自冻结评估协议，不能替代当前新 16 题上的基线。

## 3. SFT 到当前两臂的真实模型谱系

```text
项目 M0（已有 sft_candidate1...merged 工件；不是仅凭名称可认定的原始 Base）
  + Task115 LoRA adapter
  → Task117 CPU posthoc merge / 后续重建
  → Task36 持久化 R0 快照
       ├─ A：GRPO，3 updates → A 最终 HF
       └─ C：GRPO + Hindsight + RLSD，3 updates → C 最终 HF

旧 v12 Step3 是另一条历史训练分支，保留作参考。
```

### SFT 状态需要更准确地描述

本次读取 Task115 原始 `torchrun.stdout_stderr.log`，观察到 epoch=1.0 的训练日志及汇总：runtime 120.8521 秒、train_loss≈0.08120。随后异常是 `Task98 SFT-only completion receipt mismatch: grpo`，来自保存后的 completion receipt 校验。

所以：**确有 SFT 训练过程与已保存 adapter；正式执行合同失败。** 不能说“SFT 根本没训练”，也不能补写成功 receipt 或宣布整次 SFT 已按原合同验收。训练损失低不等于泛化好，更不能仅据汇总证明每个 rank 的所有原始更新细节。

生产执行器使用 BF16 M0 + LoRA（r=8、alpha=16、q/k/v/o projection），仅 LoRA 参数可训练；lr=5e-5、constant schedule，Action collator/自定义 Trainer。Task158 记录的数据集为 265 个例子、26,654 个 Action tokens、10 个训练任务。这里的数据规模与 RL 在线 Episode 数是不同单位。

进一步需要保留的溯源边界：M0 的路径本身指向更早的 merged SFT candidate。本次查明了它作为 Task115 输入的身份，但没有把更早全部 SFT 数据与每次模型导出的历史逐字节重演。报告中应沿用“项目 M0”，不要偷换为“官方 Qwen3-8B Base”。

## 4. 当前代码实际上怎样训练

对每个任务采样 G=4 条轨迹，由独立 Verifier 给终局奖励；GRPO 计算同任务组内相对优势 `A_episode`。

### A 臂

原始采样 Action tokens → 当前策略 log-probs → GRPO/PPO policy objective + KL → 分块 backward → optimizer。

### C 臂

1. 冻结 Critic 查看完成后的轨迹及终局奖励，给每轮分数。
2. 实际 Task86 路径按同任务 group 的所有轮共同标准化，得到裁剪到 [-1,1] 的 `z_turn`。
3. `A_turn = A_episode × (1 + 0.5 × z_turn)`。
4. 同一个 Actor 在 no-grad BF16 下，获得 TRAIN-only guideline，给**同一批原始 Action IDs**计算 Teacher log-probs；Teacher 逐 Turn 局部 padding，先于 Student 执行。
5. `delta = stop_grad(logp_teacher - logp_student)`；`w = exp(sign(A_turn) × delta)`。
6. `m = 0.5 + 0.5 × clip(w, 0.8, 1.2)`；`A_final = A_turn × m`。
7. Student 逐 Turn 带梯度 forward/backward，按既定分母累积，完成 optimizer。Observation 不作为 Action target 训练。

因此 Hindsight 缩放范围为 0.5–1.5；RLSD 缩放范围为 0.9–1.1；二者联合为 0.45–1.65，**不改变原优势的正负号，也不能把零优势变成非零**。

这解释了第四批全零为何不是“Critic 没工作”：即使 Critic 全部返回有效 JSON，也无法突破当前乘法结构的零信号边界。

## 5. 和原论文相符与不同的地方

原始依据：[Self-Distilled RLVR，arXiv 2604.03128v1](https://arxiv.org/html/2604.03128v1)、[官方 RLSD 仓库](https://github.com/iie-ycx/RLSD)。项目迁移记录固定官方代码 `aca313b978de4fb3a509ddf1831bf61fe597a2eb`，见 `docs/05_TERMINAL_RLSD_IMPLEMENTATION_REPORT.md`。

| 项目 | 论文主要设置 | 当前 Task39 | 判断 |
|---|---|---|---|
| 核心信用变换 | 特权 Teacher/Student log-prob 差、按优势符号重加权、裁剪/混合 | 同一机制，作用于 Action target | 核心思想保留 |
| 模型和领域 | Qwen3-VL-8B-Instruct，多模态推理 | Qwen3-8B 系项目 SFT 候选，Terminal 多轮 | 迁移实验 |
| Teacher 信息 | 真实最终答案 | TRAIN-only oracle guideline | 特权信息内容不同 |
| Teacher 更新 | 每 10 步同步，间隔内冻结 | 当前 Actor 即时 no-grad 评分 | 时间尺度不同 |
| λ | 从 0.5 向 0 衰减，前 50 步 | 固定 0.5，只有 3 更新 | 不同日程 |
| KL | 无 KL penalty | k3 KL，系数 0.001 | 不同正则 |
| 采样与规模 | G=8，temperature=1，200 更新 | G=4，temperature=0.7，3 更新 | 很小规模试验 |
| 轮级模块 | 不含本项目 Hindsight 组合 | 额外 Critic 与轮级缩放 | 自定义研究部分 |

这些差异不能统一判为代码 bug，但必须在论文/汇报中明确。尤其不能把 Terminal 结果直接用来否定或复现原论文结论。当前 Teacher 即时复用 Actor 的路线从早期迁移设计就存在，不是 v10 显存修复才突然改出来的。

Hindsight 的直接设计依据是项目 `docs/29_SUPERVISOR_TASK13_REVIEW_AND_TURN_CREDIT_PILOT_DECISIONS.md`；本次没有找到其作为某一篇独立 Hindsight 论文忠实复现的依据。准确名称是“本项目的事后轮级信用分配”。

## 6. 已证实的代码/记录问题

### P1：Critic 输入仍然截断，和“完整轨迹”表述不符

生产 `_critic_prompt()`，`scripts/turn_credit_pilot_train.py:1324`：Action 和 Observation 各 `[:2400]` 字符，任务描述 `[:4000]` 字符。保留了全部轮的列表，不代表保留了每轮全部内容。

影响：长命令尾部、错误堆栈或关键环境反馈可能对评分不可见；1024 输出预算只解决 JSON 截断，不解决输入缺失。当前没有保存明确的每字段截断率。

应对：先用已有 TRAIN 记录统计实际截断比例/丢失位置；未来协议明确完整输入或可审查压缩方式。不能在已经完成的 Task39 上悄悄换训练目标后重跑。

### P1：Teacher 非有限值没有在进入目标前直接拒绝

`_task86_teacher_forward_chunked()` 检查形状和 target，但没有 finite 检查；`compute_turnwise_actor_objective()` 检查 Student/old/A 的有限值，却没有等价检查 Teacher；`advantages.py` 用 `nan_to_num(nan=1)` 处理权重。

本次 CPU 探针复现：Teacher=[NaN] 时函数接受，返回有效优势 1.0，delta 指标为非有限值。详见 [cpu_negative_probes.json](cpu_negative_probes.json)。**后续 RLSD 信号门禁会拒绝非有限的相关汇总指标，但错误应在 backward/optimizer 前就拦截。** 不能把后验拒绝当作输入正确。

未发现 Task39 的真实 Teacher 记录发生此故障；这是已复现的负控缺口，不是判定现有模型无效。

### P1：optimizer “完成”计数并不直接钩住实际参数更新

`_task159_install_optimizer_step_guard()` 包装的是 `worker.strategy.optimizer_step`。固定 SkyRL 的该函数遇到非有限 grad_norm，会清梯度并正常返回，**不会调用 optimizer.step**；`ExactOptimizerStepGuard` 将所有正常返回计作 COMPLETED。

CPU 探针证实 guard 可在实际 optimizer 调用 0 次时记录 completed=1。未来应记录底层 step applied/明确 skip，而不单看 wrapper 返回。

Task39 三次日志中的 grad_norm 有限；本次没有证据证明两臂少更新。该发现也不否定已有 3 次更新结论，只说明“精确计数器”单独不是充分证据。

### P2：同名 Hindsight 存在两种归一化实现

`src/terminal_rlsd/hindsight_credit.py` 的 helper 按单轨迹标准化；实际生产 `_apply_task86_turn_credit()`（约 2079–2205 行）按同任务 group 的所有轨迹之轮共同标准化。

影响：同一轮的权重取决于同组其他轨迹，轨迹长度也影响组内均值/方差。单独测试 helper 不能证明生产公式；不能在文档里混称两者等价。

应对：为实际生产路径写唯一公式与极小数值例子，测试绑定它；决定未来是否改算法须另定协议。

### P2：已结束任务仍写 RUN_STARTED，A 的不适用 Critic 状态也不够清楚

本次实时读回：A/C 都 exit_code=0，但两份 `task39_run_state.json` 仍为 RUN_STARTED。A 禁用 Critic，却有诊断以 INVALID 表示，而整体 invalid_ratio 为 0。应该区分“不适用”和“解析失败”。

影响是监控/验收/交接误判，不是训练目标本身错误。补结案收据应引用旧记录，不覆盖原始证据。

## 7. 尚未解决的科学/统计风险：不能冒充确定代码错误

### 7.1 Hindsight 分数到底表示“有帮助”，还是“对结果责任大”？

当前 Prompt 只要求 bounded relative credit，没有为失败轨迹定义分数方向。

例如 `A_episode=-1`，若某轮比较有帮助且 `z=+1`，当前公式得到 `A_turn=-1.5`，它反而受到更强负向更新；`z=-1` 则只有 -0.5。如果 score 定义为“对失败责任大”，这个方向又可能成立。

**已证实的是公式效果和语义未明确；尚未证实的是每条真实评分是否错误。** 应使用已经公开的 TRAIN 轨迹做小规模人工语义标注，核对失败中的正确步骤、真正错误步骤和恢复步骤。不要用未见评估答案校准 Critic。

`uncertainty` 当前只记录，不参与权重或拒绝规则；不能宣传“已经使用不确定性门控”。JSON 合法、分数有差异不等于信用正确。

### 7.2 组内全对/全错的零优势是结构限制

同组 G=4 的二值 reward 全一样时，GRPO advantage 为零，后续乘法均无用。历史 v12 的 U1/U2/U3 只有 1/4、2/4、3/4 任务组存在混合奖励，U4 全零。

因此有效样本量远小于 Episode 数，不能把 48 条轨迹等同于 48 条有效学习信号。增加更新数未必解决，需先统计混合组比例；增加 G、调整训练任务难度或引入额外信号属于未来实验设计，不可偷偷改当前协议。

### 7.3 归一化口径要按真实 microbatch 解释

Student chunk policy loss 先乘 `active_tokens/total_action_tokens`，再除 accumulation_steps；KL 则按每 Episode 的 token 数归一化。目前生产每个 microbatch 为 1 Episode，因此整体更接近“Episode 等权，Episode 内按 token 加权”。

这**不是把整个 16 Episode 所有 token 一次全局取平均**。Task35 中由 token_mean 推出“长 Episode 必然在整个 batch 占更大权重”的表述需要收窄：长 Turn 在同 Episode 中更重，但整个 Episode 的分母已经归一化。未来改变 microbatch 划分时，要检查数学目标是否随划分改变。

同理，Worker 的变化比例是按 microbatch/rank 汇总的统计，不能直接当作全体唯一 token 的分子/分母。SP=2 的 rank 记录还有副本，不能直接相加。

### 7.4 相同 seed 不保证两臂逐轨迹一致

两臂首批、参数更新前 reward 已分别为 10/16 和 11/16。后续训练总 reward 不可直接当作算法增益；其中可能有环境时序、采样执行或运行非确定性。

这不自动破坏独立在线训练的 A/C 比较，但必须承认单 seed 方差，并以同条件最终评估作主要终点，不能选取训练高峰当成绩。

### 7.5 目前只能比较组合，不足以分解模块贡献

A/C 回答“组合相对 GRPO 的差异”；不能分别证明 Hindsight、RLSD 各自有效。新池上也尚无同 R0 基线成绩，因此不能回答 A、C 是否都比 R0 更好。旧 pilot 的模块结果不能代替新初始化/新任务上的消融。

### 7.6 评估槽位不是同等数量的独立题目

64 槽是 16 题×4 次，不是 64 道独立题。应按任务报告 paired 差异和聚类不确定性，列出 C-only/A-only/both/neither；单训练 seed 只支持这次运行的对照，不支持跨 seed 稳定优越性。

DEV40 可以继续作为开发回归集；问题不是“禁止用 DEV40”，而是它已被反复看过，不适合作为新的独立确认性终点。新环境成绩也不能直接与历史 DEV40 的 70% 或闭源模型成绩相减。

## 8. 当前设置核对与真实训练结果

| 设置 | 实际 Task39 值 | 解释 |
|---|---|---|
| 初始化 | Task36 R0，相同 tree `56cf8bc1…fd075e` | 两臂共同起点可追溯 |
| 训练源 / schedule | TRAIN10；前三更新实际涉及 8 个不同任务 ID | 不能说 3 更新已遍历 TRAIN10 |
| 预算 | 各 3 更新、每次 4 prompts×4 samples，共 48 Episode | 小预算方向性实验 |
| 训练 | FSDP2、BF16、SP=2、4 Policy ranks/DP=2；chunk=1 Turn | 不能套用 FSDP1 的限制直接判错 |
| 学习率 / KL | 1e-6；k3 KL=0.001 | 不同于原论文无 KL 设置 |
| 采样 | temperature .7，top_p .95，最多 8 turns | 同两臂冻结 |
| Student | input 36608、output 4096、vLLM util .40 | 上下文近上限；不代表任何长输出均可完整容纳 |
| Critic（仅 C） | output 1024、temperature 0、TP2、util .50 | 输出充足不等于输入无截断 |
| RLSD（仅 C） | λ=.5、clip=.2、即时 Actor Teacher | 有界轻量重加权 |

| 真实指标 | A：GRPO | C：Hindsight+RLSD |
|---|---:|---:|
| 训练 Episode | 48 | 48 |
| 训练 reward 正例 | 28/48：10、10、8 | 37/48：11、15、11 |
| Turn 数 | 235 | 275 |
| Action token 数 | 377,675 | 438,789 |
| 四个 Policy rank 的 completed | 各 3 | 各 3 |
| Teacher real forward，按 rank | 0、0、0、0 | 139、139、136、136 |
| Teacher dummy forward，按 rank | 0、0、0、0 | 27、27、30、30 |
| C Critic | 不适用 | 48 轨迹有效，275 Turn，0 fallback |
| 最后更新 RLSD delta_abs_mean | 不适用 | 约 0.15060 |
| 最后更新 effective_advantage_changed_ratio | 不适用 | 约 0.44996，Worker 汇总口径 |
| Trainer exit | 0 | 0 |
| 最终 HF | 399 keys，7 shards | 399 keys，7 shards |
| 新 64 槽成绩 | 尚无 | 尚无 |

Teacher 的四个 rank 数字含 SP 副本；唯一训练 Turn 是 275，不能把 550 次 rank-local 调用当作 550 个不同 Turn。dummy 是集体通信协调，不是额外训练样本。

A 的 policy loss 接近 0 不等于没有梯度：同组零均值优势和初始 ratio≈1 可以使标量 loss 抵消，梯度仍不为零。C 巨大的 raw exp-weight 均值也不等于实际巨大更新；进入优势的是裁剪后 0.9–1.1 的 multiplier。应报告 bounded multiplier、裁剪率和有效优势，而非用原始尾部均值夸大机制。

## 9. 代码和服务器产物地图

服务器：`lh4090-node031`。以下是来源/用途清单，不是删除授权；本次没有全盘扫描。

| 资产 | 位置 | 用途/状态 |
|---|---|---|
| 实际 SkyRL 工作区 | `/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train` | 固定 Actor/FSDP/PolicyLoss 接口；本次读取策略实现 |
| 固定 Python | `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python` | 本次 CPU 探针 torch 2.7.0+cu128，未初始化 CUDA |
| M0 | `/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17` | Task115 的模型输入；不是名称即可认定的官方 Base |
| Task115 adapter/日志 | `/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run` | 保留 SFT 候选来源和失败原因 |
| 历史 Task117 merge | `/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE` | 历史 I/O 阻塞资产；本次不读权重 |
| 易失重建模型 | `/dev/shm/rlsd_task117_rebuild` | 曾用于 v12；不能依赖其永久存在 |
| 持久 R0 | `/mnt/data/ywj/task36_r0_preservation_20261026/model` | 约 16.40 GB、14 files、BF16；当前对照基点，应保留 |
| Task39 总目录 | `/mnt/data/ywj/task39_rebuilt_environment_20261026` | 两臂配置、claims、训练及新环境构建记录 |
| A run | 上述目录下 `runs/task39-a-grpo-seed17-three-updates/run` | logs、metrics、exports、状态、exit |
| C run | 上述目录下 `runs/task39-c-hindsight-rlsd-seed17-three-updates/run` | 同上，另含 Critic/Teacher/RLSD 证据 |
| A/C HF | 各 run 的 `exports/global_step_4/policy` | 每份 32,762,987,240 bytes 权重分片、399 keys；不能因编号 4 认定做了 4 更新 |
| A/C checkpoint | 各 run 的 `checkpoints/global_step_4` | 终止保存命名；与 HF 用途不同。仅本次读取目录与索引元数据 |
| Step3 历史评估 | `/mnt/data/ywj/task117_v12_step3_dev40_r4_20261026` | 28/40、轨迹与解析失败证据 |

最小长期保留集合：R0、A/C 最终可评估模型、关键 adapter/merge 来源、实际 resolved config、代码身份、任务/环境 manifest、Claim、完整更新/评分/采样 provenance、最终评估轨迹及 Verifier 结果。优化器恢复状态是否保留取决于是否需要恢复训练；不能仅因为存在 HF 就在本轮审查中自动删除。

历史数百 GB 占用主要来自完整模型/optimizer checkpoint 和 FP32 导出，不只是缓存。FP32 HF 约 32.76 GB 对 BF16 R0 约 16.4 GB 的差异本身正常，不能据此推断模型翻倍或损坏。以后是否保留 BF16 评估导出应有明确数值与精度合同。

核心代码定位：

- `scripts/turn_credit_pilot_train.py`：实际 Generator、Teacher/Student Worker、轮级优势、诊断与更新门禁；也是最需要减少平行实现和死路径误认的文件。
- `src/terminal_rlsd/task86_turnwise.py`：采样 TurnRecord、Teacher context、packing、Action-only objective。
- `src/terminal_rlsd/advantages.py`：真正调用的 RLSD token 变换。
- `src/terminal_rlsd/hindsight_credit.py`：独立轮级 helper，与 Task86 实际归一化不完全相同。
- `src/terminal_rlsd/task159_smoke.py`、`task160_training.py`：信号和预算验收；文件名历史化，不代表只适用于旧 run。
- Task39 执行配置必须以 `training_protocol_locked_v2` 与 run-state 绑定为准，不使用旧 v1 草案。

## 10. 建议下一步：先兑现已有对照，修复与研究改动分开

**第一优先：完成已经训练好的 A/C 配对评估。** 当前训练不是未完成，没理由因本次审查直接推倒重训。按冻结 snapshot 和替代池续建剩余 SIF；无法获得冻结依赖时再讨论明确的协议修订。评估前锁定模型/槽位；不得依结果挑选或重试。

**第二优先：补三个小型可靠性修复，供后续运行使用。** Teacher finite 输入检查；底层 optimizer applied/skip 计数；结案状态与不适用指标。保留负控，并确认修复不改变正常输入下的损失/梯度。当前审查未实施这些改动。

**第三优先：在已有 TRAIN 数据上回答 Hindsight 语义。** 统计实际输入截断、标注失败轨迹中正确/错误/恢复步骤、核验 score 方向；明确 group 与 trajectory 归一化选择。这里需要形成方法定义，而不是不断增加启动门禁。

**第四优先：看 A/C 结果再决定研究投入。**

- 若 C 优于 A：报告任务级净胜、代价和不确定性；再用相同 R0/协议扩充 seed，必要时补 Hindsight-only、RLSD-only。
- 若二者相近：优先分析有效混合奖励组不足、Hindsight 方向、RLSD 乘数接近 1 和训练步数小，不先堆大消融矩阵。
- 若 C 明显更差：沿已保存的优势/Token/失败轨迹定位，不能靠改评估集或挑 checkpoint 修饰结果。
- 无论哪种结果，都需要同池 R0 评估才能讨论“相对初始化的提升”；该新增评估应另行预先确定，不冒充现有 A/C 已授权终点。

现在能够成立的研究表述是：**我们完成了 Terminal 场景中基于 GRPO 的轮级与 token 级信用分配迁移，并获得同初始化两臂的真实训练产物；历史结果有正负信号，当前方法的独立配对收益仍待评估，同时存在需要明确的信用语义与测量合同。**

## 附：本次可复查证据

- [服务器训练快照](server_training_snapshot.json)：记录时间、run-state、退出码、逐更新 reward/turn/token、分 rank 摘要、HF 分片大小及日志 SHA；不含评估答案。
- [CPU 负向探针](cpu_negative_probes.json)：NaN Teacher、未实际 step 的 guard 正常返回、负优势缩放代数例子。
- [只读采集脚本](collect_readonly.py)：只访问列出的训练记录；CPU 探针提取实际源码函数，不声称是完整 FSDP replay。
- `handoff/task35_20261026/R0_INITIALIZATION_PROVENANCE.md`、`C3_CREDIT_SIGNAL_AUDIT.md`：旧 Step3 来源及信号分析；部分全局 token-mean 解释应按本报告收窄。

本次不修改 A/C 权重、训练协议、原有失败记录、SIF 或任何他人容器。所有未来方法修改与当前模型的评估解释必须分开。
