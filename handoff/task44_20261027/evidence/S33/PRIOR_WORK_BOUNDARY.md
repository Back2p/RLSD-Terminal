# 相关工作｜独立非零项已经存在，差异必须落在信号来源与可靠性

核查日期2026-10-27；以下是原论文指定版本的公式级对照及本报告的条件推论，不是代码复现或跨论文跑分。未核查每篇官方实现与公式是否一致，代码等价性均NEED_VERIFY。GRPO原论文还讨论过程监督；这里比较的是项目采用的outcome-only版本。

| 方法与冻结版本 | Actor信号来源 / 公式位置 | Episode A=0时能否存在独立项 | 合法性前提、风险与成本 |
|---|---|---|---|
| [GRPO / DeepSeekMath v3](https://arxiv.org/html/2402.03300v3) §4.1、式21及outcome supervision | 同任务组终局reward中心化/归一化，另有KL | outcome-only策略项无；KL不能当任务改进证据 | 奖励可比较；全同组无相对方向；G次rollout及Verifier |
| [RLSD v1](https://arxiv.org/html/2604.03128v1) 式13–15、Algorithm1、§4.2 | $A_k=A_E[(1-\lambda)+\lambda\operatorname{clip}(\exp(\operatorname{sign}(A_E)\Delta_k))]$ | 无；正倍率保留零点 | Teacher与Student同token；合法特权输入；风险是教师不准/泄漏与重权；额外Teacher forward |
| [HCAPO v1](https://arxiv.org/html/2603.08754v1) 式5、8 | $Q^H=\rho G$，$A_{it}=A_i^{GRPO}+\omega\operatorname{norm}(Q^H_{it})$ | 条件性可以；**稀疏终局全0且无其他奖励时$G=0$，Q也全0，不自动救全失败组** | 后见估计可信、归一化保护；额外LLM后见评分；不能等同本地乘法Hindsight |
| [FACTOR v1](https://arxiv.org/html/2608.07118v1) 式4–6、§3.2 | TD动作credit $A_t^*=r_t+\widetilde V_{t+1}-\widetilde V_t$，和为$A_E$；再作token分配 | 条件性可以：总和0不强制每步0；非零系数也不保证总参数梯度非零 | 需可恢复中间状态、校准value；短continuation/价值训练成本；错误value产生错credit；action-mean与本地token-mean不可混比 |
| [ECPO v1，Evidence-Calibrated](https://arxiv.org/html/2606.05885v1) 式11–19 | $A=A_E+\omega\rho_{VG}A_{act}$，action收缩和方差门控 | 单条A为0时可有anchor项；**所有相关anchor return都0时项也0** | 重复可比状态、动作规范化与支持数；没有新教师答案；锚点构造/统计成本；不解决完全无区分反馈 |
| [OPSD v3](https://arxiv.org/html/2601.18734v3) 式6、8、§4.1 | Student自身rollout上最小化Teacher–Student分布散度，梯度只流Student；实验固定初始Teacher | 可以，不依赖outcome A；分布相同/clip饱和时仍可无梯度 | 需要合法参考解/轨迹，教师能利用信息；方向错误/风格偏差；full-vocab logits显存与forward成本 |
| [SIPO v1](https://arxiv.org/html/2609.36742v1) §3.2、附录A.1–A.2 | $A_{ik}=(r_i-\bar r)+\kappa\operatorname{clip}(e_{ik},-\delta,\delta)$，正负上下文Teacher logp差 | 有参考答案且可构成有效负上下文时，全失败仍可有信号；**无参考答案的代码设定缺成功/失败sibling对时不加Teacher项** | 两次Teacher forward；无有效判定答案/截断样本跳过；正负上下文可比性与误信号风险 |

这里的“可以”指公式允许非零Actor系数或辅助梯度，不是保证正确更新、非零总梯度或泛化提升。HCAPO/ECPO中的归一化零方差需epsilon/显式处理。ECPO缩写另有推荐和排序论文，本表仅指2606.05885，不能串引。RLSD对应2604.03128《Self-Distilled RLVR》；2601.20802题为《Reinforcement Learning via Self-Distillation》，方法称SDPO，不能混成RLSD。

## 对选题的约束

“多粒度”“加法独立信号”“全失败仍学习”本身均不是可直接宣称的新意。SIPO尤其要求收紧问题：数学题有参考答案的结论，不能直接搬到没有合法参考解、只见工具反馈的交互环境。FACTOR已研究动作/Token与长度效应；ECPO已研究局部credit可靠性。未来必须与这些条件匹配的强基线比较。

可能尚需验证的差异是：**在没有参考答案、工具反馈不完整且局部执行有副作用的交互任务中，哪些可核验反馈足以支持独立更新，哪些情况应弃权？** 本报告未穷尽文献，不能宣称该差异首次或无人解决。候选路线可以是反馈证据筛选、支持度校准和分层分配；工程观测合同只是研究前提。

## 文献核验层级

七篇已核对身份、上述节/公式与适用前提。未进行官方仓库逐行审计、复现实验、可比预算重算，也没有验证它们在当前Terminal环境有效。论文报告分数不移植成本项目结果。P1后续需要补官方实现commit、exact loss reduction、全同组边界以及与本地配置的逐项映射；不阻断P0问题论证。
