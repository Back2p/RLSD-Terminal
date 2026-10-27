# 实验目录、模型谱系与测量口径

本表是已有结果的身份登记，不是新一次实验综合或方法排名。证据 ID 对应 [EVIDENCE_INDEX.md](EVIDENCE_INDEX.md)。百分比所在任务池、分母和模型身份必须一起引用。

## 1. 已有实验结果

| 实验 / 模型 | 初始化与训练预算 | 已有结果 | 测量对象与边界 | 证据 |
|---|---|---|---|---|
| Formal v1 / Task11 | 五个训练 seed；GRPO vs token-only Terminal-RLSD；各 20 updates | GRPO 35.31%，RLSD 30.94% | 共 640 条评估轨迹；早期独立协议，不能与 DEV40 混排；未支持正收益 | S25 |
| Turn pilot / Task14 | GRPO、NLL-turn、Hindsight-turn；两 seed、各 5U | 28.125%、31.25%、37.5% | 小型方向性 pilot；本轮来源为已有审查引用，不重新认证全部旧原始字节 | L01；原报告 `docs/31_TURN_CREDIT_GATING_PILOT_REPORT.md` |
| Hierarchical pilot / Task16 | 三臂×两 seed（17、41），每次 5U | GRPO 18/48；Hindsight 21/48；组合 23/48 | 总 144 槽、6 题×4 评估 seed×6 checkpoints；组合对 Hindsight 只多 2/48，`PROMOTE_HIERARCHICAL` 不是显著优越 | S23/S24 |
| 标准 Qwen3-8B | Task102 本地标准 checkpoint；上游 revision 未固定 | 16/40（40%） | 固定 DEV40；不能等同 Task20 未执行的 raw-base 实验，也不能写成 Qwen3-8B-Base | S04/S05 |
| M0 | Task83 merged-SFT candidate；Task86 新增训练 0 | 20/40（50%） | 项目冻结起点，已有 SFT 来源；不是 raw pretrained base | S01/S02 |
| 旧 M2 | M0 → 成功轨迹 SFT；24 轨迹、135 Action 样本、17 updates | 9/40（22.5%） | 固定 DEV40；只说明此路线结果 | S01–S03 |
| 旧 M3 | 旧 M2 → GRPO 5U / 80 rollouts | 24/40（60%） | 同 DEV40；较 M0 净多 4 槽，但没有同预算 M0→GRPO 对照隔离 SFT 贡献 | S01–S05 |
| Task88 B-v3 | M0 → GRPO 20U / 320 rollouts | 15/40（37.5%） | 预算与旧 M3 不匹配 | S01–S03 |
| Task89 | M3 → GRPO 5U / 80 rollouts；LR 3e-7 | 17/40（42.5%） | 与 M3 同成12、M3-only12、Task89-only5、同败11 | S03；S01 文字有笔误，见下文 |
| Task90 | 同 M3，parser-recovery 包装器 | 24/40（60%） | 恢复回调 0；11 个 parser events，M3 原评估为10；不是新训练模型或提升 | S01/S03 |
| Task96 有效 Hindsight-only | 旧 M2 → Hindsight 5U / 80 rollouts | 8/40（20%） | 合法负面结果；不包括 Task95 无效配置，不能据此否定全部 Hindsight 方法 | S01–S03 |
| Task98 expanded SFT→GRPO | 三次 one-shot attempt；02/03 各 SFT 34/34；仅02完成 merge；GRPO 0 | `NOT_EVALUATED` | 不记 0/40；不是后来的 Task115/120 被“自动恢复成功” | S01/S02 |
| 历史扩展 SFT 候选 | 项目 M0 + Task115 LoRA；265 Action 样本、26,654 Action tokens、34 Trainer global steps；后处理核验/merge | 28/40（70%） | Task120 合同 `FAILED / ONE_SHOT_CONSUMED`，Task121 `POSTHOC_EVAL_DATA_ACCEPTED`；172 calls、7 parser events | S29–S31；L01/L02 |
| Rebuild v12 / U1–U4 | 历史重建 R0 → C 组合；计划5U/80；完成3U/48，另采样 U4 的16条 | TRAIN reward 11、11、9、0 | 31/48 是前三批训练成功，不是 DEV 分数；U4 16条0奖励，无第4次更新 | S09/S10/S20–S22 |
| v12 Step3 / R4 | 上述三次更新 checkpoint 的冻结导出 | 28/40（70%） | DEV40 R4 完成；153 calls、18 length/parser events、0 runtime/timeout | S08 |
| DeepSeek Flash | Task102 API alias | 31/40（77.5%） | 262 requests；同40键，端点版本与完整协议等价性仍有限；不等于蒸馏可达成绩 | S04/S05 |
| DeepSeek V4 Pro | Task102 API alias | 36/40（90%） | 168 requests；同上，外部参照 | S04/S05 |
| Task39 A | Task36 R0 → GRPO；seed17、3U/48 | 训练正例28/48（10、10、8） | 三更新/四rank收据、退出0、HF索引399keys/7shards；新池评估 `NOT_EVALUATED` | L01/L02；LIVE_STATUS |
| Task39 C | 同 R0 → GRPO+Hindsight+RLSD；同预算 | 训练正例37/48（11、15、11） | 有真实 Teacher 调用和非恒等 RLSD 诊断；训练reward差不是方法评估收益；新池评估 `NOT_EVALUATED` | L01/L02；LIVE_STATUS |

S01 有两处需要收窄：表述“每题4槽、seed17”中的17是训练种子，DEV 的实际 `eval_seed` 是311/313、各slot0/1；Task89 段落“各有12个单方成功槽”与同段后文和 S03 不一致，正确是 M3-only12、Task89-only5。本轮按逐槽 CSV 复核，不继承文字笔误。

## 2. 两份 70% 的身份对照

| 维度 | 扩展 SFT 70% | Step3 R4 70% | 判定 |
|---|---|---|---|
| 模型 | `M2_POSTHOC_CANDIDATE` | v12 三次组合更新后的 Step3 | 不是同一模型 |
| 来源 | M0 + Task115 adapter，独立 posthoc merge | 重建初始化 + v12 C 三次更新 | 历史 v12 启动时 R0 字节身份未封存，不能声称在左模型上严格净增益 |
| 已知树 / 权重身份 | model tree SHA `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` | 报告的权重文件 SHA `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`，导出 manifest `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e` | tree hash 与单文件 hash 不是同一对象；不能直接比较判同 |
| 数据 / 预算 | 265 Action 样本、34 SFT global steps | TRAIN10 轮转；48条已更新轨迹，另16条U4；3次RL更新 | 训练预算与目标不同 |
| evaluation manifest SHA | `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` | `2f51bf2ff5cc17ba27eac5a9834395e9e3c700fa8a04ff835ce9201acb073f5c` | manifest 文件字节不同；已有报告核对同40个有序键 |
| 任务 / 槽位 | 10题，eval seed311/313，各slot0/1 | 同40键及顺序 | 可作结果配对；不是40道独立题 |
| 环境 / 判分 | Task86 固定开发池；历史独立 Verifier | 同 Task86 开发池、冻结 R4 runner | 本轮未重哈希全部历史 SIF/每槽判分源码；完整字节/运行条件等价 `PARTIAL` |
| 运行情况 | 172 calls，7 parser，0runtime/timeout；Task120最终身份容器比较失败 | 153 calls，18 length/parser，0runtime/timeout；R4 exit0、完整完成 | 原合同状态不同，事后数据可接受不改变旧失败 |
| 原始结果摘要 SHA | `3df59334316ab3397569a388a06cc0f6350955741a1717972d62d374b18e2e91` | `d2ac9ff9e23e5f5c523b9dd9061b2580f828391136b3d100473dac15c6971100` | 分别保留 |
| 原始轨迹 SHA | `4ef9b5f54ee1d889ca9b0b6b8126a8daec3726de78e3c8c148cfc3c382084e56` | `4080b718ac4444e403b6eb5c608a6fb4f30c2855302772978e34344ace9f8b06` | 本轮由固定报告引用，未重读整份远端轨迹 |

共同成功20、SFT-only8、Step3-only8、共同失败4。Step3 的任务结果全部为0/4或4/4，所以可由冻结报告的任务级数值唯一推出逐槽0/1；这属于**可追溯派生**，不是本轮重新读取 Step3 原始逐槽轨迹。汇报生成器正是使用这个派生方式。

## 3. 当前训练谱系

```text
项目 M0（已有 merged-SFT 来源）
  → Task115 LoRA（训练发生；原执行合同失败）
  → Task117 posthoc merge / 重建 → Task36 持久 R0
                                      ├→ Task39 A：GRPO，3U
                                      └→ Task39 C：GRPO+Turn缩放+Token缩放，3U

旧 v12 Step3：另一条历史组合训练分支；其启动 R0 的字节同一性仍未补证。
```

Hindsight 和 RLSD 在 C 的一次更新中共同作用，不是“先训练 Hindsight 模型、再训练 RLSD 模型”的两个串行阶段。Task39 两臂首批尚未更新前就有10/16与11/16差别，相同 seed 不保证在线轨迹逐条一致。

## 4. “奖励系数”实际分属不同层

| 层次 | 当前 v12 / Task39 机制或配置 | 精确定位与解释 |
|---|---|---|
| 终局 reward | 独立任务 Verifier 的二元0/1；工程失败到reward的映射需区分来源 | Task43 S22、S32及其源代码目录；0不自动说明是能力不足 |
| GRPO Episode advantage | 同任务 G=4，$A_i=(r_i-\bar r_g)/(s_g+10^{-6})$；固定 SkyRL 默认标准差归一化 | S32 `compute_grpo_outcome_advantage`；原实现用 `torch.std`，不是 S21 描述性总体方差列。全同组分子0 |
| Hindsight Turn credit | 同任务 group 所有有效 Turn 的 score 标准化，epsilon1e-6，$z\in[-1,1]$；$A_{it}=A_i(1+0.5z_{it})$ | 生产 `scripts/turn_credit_pilot_train.py` `_apply_task86_turn_credit`；commit6941a1a，约2150–2165行；倍率0.5–1.5。独立 helper 的逐轨迹归一化不能替代生产路径 |
| RLSD Token refinement | $\Delta=\operatorname{sg}(\log p_T-\log p_S)$；$m=(1-\lambda)+\lambda\operatorname{clip}(e^{\operatorname{sign}(A_{it})\Delta},1-c,1+c)$；$A_{itk}=A_{it}m$ | S27 `build_terminal_rlsd_advantages`；lambda0.5、clip range0.2，倍率0.9–1.1；原始指数尾部不等于实际缩放强度 |
| PPO clip | eps_clip_low/high0.2，regular PPO | S28 `trainer.algorithm`；不是 RLSD clip，尽管数值都0.2 |
| KL | `use_kl_loss=true`、k3、`kl_loss_coef=0.001`、`use_kl_in_reward=false` | S28；不是给终局reward乘0.001。policy项零不说明总loss/总gradient零 |
| loss mask / reduction | 仅原始采样 Action target；Observation不作target；`token_mean`，生产每 microbatch 1 Episode、逐Turn分块、gradient accumulation | `src/terminal_rlsd/task86_turnwise.py`、生产trainer；L01。整体更接近Episode等权、Episode内token加权，不能解释成整批所有token统一分母 |
| 参数与采样 | policy LR1e-6、max_grad_norm1；temperature0.7、top_p0.95、最多8turn；Student max output4096；Critic output1024、temperature0 | S28 / L01；1024解决输出预算，不取消 Critic输入 task4000/action2400/obs2400字符裁剪 |

Teacher 是获得合法 TRAIN guideline 的即时 Actor no-grad 评分，同一原始 Action IDs 对齐。它不是训练出的独立 Critic，也不是独立的 OPSD 蒸馏 loss。`uncertainty` 虽记录，当前不参与 Turn 公式。三次训练闭环和非零诊断不等于同池评估收益；已有 CPU 负向探针暴露的有限值检查/optimizer计数缺口，也不等于它们已在 Task39 实际触发。
