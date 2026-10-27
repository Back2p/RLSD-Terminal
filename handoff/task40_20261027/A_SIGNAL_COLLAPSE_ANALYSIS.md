# A｜当前乘法链不能从全同奖励组中恢复策略信号

证据等级：VERIFIED=本包冻结行/源码直接支持；PARTIAL=聚合或有限行为佐证；UNKNOWN=无法识别；HYPOTHESIS=待验证；REFUTED=与现有证据不符。所有数字来自 [证据索引](EVIDENCE_INDEX.md)，本轮只用本地 CPU 解析，没有远程访问实验资产。

## 1. 先区分已训练与尝试批次

| 批次 | reward=1 / Episode | 混合/全同任务组 | 非零 Episode A | 非零 Turn A / Turn | 活跃 Action tokens / 全部 | optimizer |
|---|---:|---:|---:|---:|---:|---:|
| U1 | 11/16 | 1/3 | 4/16 | 25/101 | 37,017/142,221 | 1 |
| U2 | 11/16 | 2/2 | 8/16 | 28/89 | 42,490/141,764 | 1 |
| U3 | 9/16 | 3/1 | 12/16 | 65/82 | 120,422/146,100 | 1 |
| U4 attempted | 0/16，聚合证据 | 0/4，聚合推断 | 0/16 | 0/101 | 0/150,394 | 0 |

U1–U3：24/48 Episode（50%）、118/272 Turn（43.38%）、199,929/430,085 Action tokens（46.49%）承载非零策略优势。训练 reward 成功31/48是另一指标。计入U4尝试后：24/64 Episode（37.5%）、118/373 Turn（31.64%）、199,929/580,479 tokens（34.44%）。不能混用分母。

16个四轨迹组中6个混合、10个全同；U1–U3为12组、涉及8个不同任务，部分任务重复出现，不能作12个独立任务。U4逐Episode reward行缺失，仅由二元非负奖励、16条均值0和旧closeout推出全失败，不补造4组身份或16行reward。[SIGNAL_COVERAGE.csv](SIGNAL_COVERAGE.csv)保留12个可重建组和4个update汇总；按scope筛选，不能将两种scope相加。

CSV中group奖励方差为组内总体方差；update行的方差为16条批内总体方差。U1/U2批内都有0.21484375的方差，仍分别有3/2个零方差任务组。因此“批内reward有变化”不能保证“每个同任务组有信号”。U1–U3具体模式见原始CSV第1–3记录；本脚本按原Episode顺序重算，模式排列可能不同、成功个数相同。

## 2. 生产公式与停点

生产文件冻结于 `f694c604f30d70866f85400df57b33d5e3a2528e`；与v12 manifest绑定的3份文件SHA均复核。执行记录中的execution_commit另为`bfd37407f2a6e9772f55cb83cb52cbdb6796e357`，不能把这两个身份当成相同commit；文件级哈希是本次公式核对依据。

对同任务组的二元终局奖励，组相对优势为：

$$
A_i^{E}=\frac{r_i-\bar r}{s_r+\epsilon}.
$$

生产训练脚本从父级GRPO结果读取Episode优势（2065–2093行），本包未独立冻结SkyRL父级实现。CPU按样本标准差、$\epsilon=10^{-6}$重建U1–U3的48条优势并与记录比对（容差$10^{-5}$）；总体/样本标准差都作负控。**该归一化约定属于记录一致性复核，不冒充父级源码审计。** 对$G=4$且全同的有限reward，分子严格为0；加epsilon或显式置0得到零，未经保护的$0/0$则未定义，不能直接写成0。

生产Hindsight（2114–2163行）在同任务组的已评分Turn上算相对score并clip：

$$
A_{i,t}^{T}=A_i^{E}(1+0.5z_{i,t}),\qquad z_{i,t}\in[-1,1].
$$

乘数在$[0.5,1.5]$，只改变既有优势幅度，保留其符号和零点。这里的本地“Hindsight”并非完整HCAPO论文公式，详见[相关工作](PRIOR_WORK_BOUNDARY.md)。

生产RLSD（`advantages.py` 55–72行）：

$$
\Delta_{i,t,k}=\operatorname{stopgrad}(\log p_T-\log p_S),\quad
w=0.5+0.5\operatorname{clip}(\exp(\operatorname{sign}(A^T)\Delta),0.8,1.2),
$$

$$
A_{i,t,k}^{K}=A_{i,t}^{T}w,\qquad w\in[0.9,1.1].
$$

Teacher对同一Student采样Action token评分、额外使用合法TRAIN guideline；它不是独立训练教师。对于有限输入，$A^E=0\Rightarrow A^T=0\Rightarrow A^K=0$，与Critic数值是否有变化无关。该乘法链不生成独立学习方向。

策略代理目标可写为（$\rho=p_\theta/p_{old}$；$M$仅选Action token）：

$$
L_{PG}=-\frac{1}{\sum M}\sum M\min(\rho A^K,\operatorname{clip}(\rho,1-\eta,1+\eta)A^K).
$$

固定、detach的优势全0时，该**策略项**及其梯度为0。真实chunk目标为$L_{PG}+0.001L_{KL}$（训练脚本1000–1023行、冻结config `trainer.algorithm.use_kl_loss=true`），entropy只作detach诊断（1025–1044行），未作为该目标独立项。因此不能声称总loss梯度严格为零。

U4有16/16 Critic valid、101个numeric score（-1:81，0:19，0.5:1），0非零Turn优势。`task159_smoke.py` 485–486行拒绝`all_advantages_zero`，训练脚本2287–2295行调用它。原trainer log在3540–3541、3673–3677行记录拒绝；未进行U4 backward/optimizer。诊断文件里的`quality_gate_status=PASS`只检查Critic无效比例，不能理解为所有训练门禁通过。

## 3. CPU可复核结果和负控

[分析脚本](scripts/analyze.py)不导入torch、Ray、模型或环境，校验输入哈希、373条Turn公式、48条Episode归一化和240个模型槽位键。纯数学测试覆盖0000/1111、1000、两种std、任意有界z及极端有限delta；污染Turn值和文件哈希必须失败。命令、测试数见[VALIDATION.md](VALIDATION.md)。

还需保留两个反例：48条已训练Episode中，“失败且正score、正z从而放大惩罚”的Turn数为0，原具体猜测REFUTED；但失败Episode有9个score=0、z>0的Turn（20,562 tokens）被增强负优势。没有输入动作/观察与语义标注，不能判断后者是错配。Critic可解析不等于语义可靠。

## 4. 什么能推广，什么仍未知

在给定任务、采样条件独立且同一成功概率$p$的示意模型中：

$$
P(\text{组内全同})=p^G+(1-p)^G.
$$

$G=4$时，$p=0.5$为12.5%，$p=0.1$或0.9为65.62%，$p=0$或1为100%。这是数学示意，不是对当前10/16全同组的拟合；相关采样、任务难度混合、策略随更新变化都会破坏直接预测。增加组大小可能帮助，但改变成本；不能替代等预算对照。

这个退化发生于同组比较，不是多轮独有，也不是本研究首次发现。多轮问题在于零终局区分度下局部进展是否仍可验证，以及有信号时是否分给正确动作。现有小样本不支持“长程导致退化”的因果。

Token_mean令长Action在目标中占更多权重；不能把46.49%视为独立样本比例或有效学习效果。U2日志effective-change=32.49%高于Turn活跃token份额29.97%，原记录缺rank/chunk全局分子分母，口径尚未澄清，不能合并比较。Step3 R4与历史SFT都28/40，但初始化同字节未证、DEV反复观察，不能据此判断算法增益。
