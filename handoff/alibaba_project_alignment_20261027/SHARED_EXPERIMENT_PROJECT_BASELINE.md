# 阿里项目共同实验事实基线

版本：2026-10-27 / alignment-response-v1。输入请求 commit：`b01b1c59779def51948d83a40219770b9e96c768`。

**当前工作流是阿里项目的原有实验、代码、环境和资产交接。实验推进已按用户最新指令暂停；本包交付后等待 ChatGPT/Supervisor 审阅。** 本文件不授权恢复实验，也不替代 Issue #46 的独立论文开题工作流。

## 1. 边界和证据规则

阿里项目负责 Terminal Agent 实验是否真实执行、效果与机制、代码/模型/数据/环境身份、失败原因、资产及安全接续。论文开题负责研究问题、文献定位与开题论证。两者可以引用同一份原始实验报告，但不能共享推定结论或互相代签执行授权。

本文件引用的 S00–S26 均可在 [SOURCE_INDEX.md](SOURCE_INDEX.md) 找到**完整 commit、精确路径、SHA256 和不可变链接**。服务器观测见 [SERVER_READ_ONLY_METADATA.json](evidence/SERVER_READ_ONLY_METADATA.json)。

| 标签 | 含义与限制 |
|---|---|
| R：仓库核验 | 本轮读取固定 commit 的文件/Issue；证明其内容与来源，不自动证明历史实验每个环节正确 |
| H：历史回执 | Claim、日志、ledger、训练或构建 receipt 描述的过去执行；本轮读回不使过去资源状态变成实时状态 |
| S：实时观测 | 本轮直接读取指定服务器状态，严格限于时间和路径范围 |
| U：用户/管理员报告 | 例如管理员确认旧 SIF 无法恢复；不冒充 Codex 独立读盘结论 |
| D：推导 | 由公式、源码、日志或计数计算出的解释，注明前提 |
| X：UNKNOWN | 没有保存、未访问或无法核实；不以猜测填补 |

状态使用 `CONFIRMED / PARTIAL / OUTDATED / UNKNOWN`。UNKNOWN 是证据结论，不是自动授权补跑。既有 one-shot Claim 不修改、不续跑、不重用；NOT_RUN 不能写成 0/N。

## 2. 原始目标与实际方法

初始迁移文档在 2026-09-14 定义：将 RLSD 从单轮回答迁移到多轮 Terminal Agent，保持终局 Verifier reward，研究特权 Teacher 对 Student 原始 sampled Action tokens 的概率差是否改善信用分配。关键合同：Observation 进入因果上下文但不进入 Action loss；Teacher guideline 不进入 Student；原始采样 IDs、上下文和 loss mask 一致。[S01]

当前实验不是四段依次训练“SFT→GRPO→Hindsight→RLSD”。Task39 的关系为：

```text
项目 M0（Task83 merged-SFT 初始化，不是 raw Qwen3）
  + Task115 LoRA adapter → Task117 后处理合并/重建候选
  → Task36 保存的 R0
       ├─ A：普通 GRPO，3 updates / 48 Episode
       └─ C：GRPO + Hindsight turn 缩放 + RLSD token 缩放，3 / 48
```

Hindsight 是项目自定义的事后轮级缩放；RLSD 是保留核心变换的 Terminal 迁移。代码存在不能等同于原论文实验设置完全复现。C 的乘法结构保留原优势符号与零点；合法 JSON/不同数值评分不等于已验证的动作贡献标签。

## 3. 已完成、被替代和未完成的实验

| 实验阶段 | 可核实事实 | 当前解释 |
|---|---|---|
| Formal v1 | 每臂 5 seeds×20 updates；GRPO 35.31%、direct RLSD 30.94%；640 评估轨迹；差 −4.375pp，CI [−14.375,+3.438] | 执行完成，未支持正收益。原报告一处 total 100/100 与 10×20 不一致；每臂100、合计200为算术推导，勿复制成总共100 [S02] |
| Task14 / Task16 | 小型轮级、组合 pilot 完成；Task16 GRPO 37.5%、Hindsight43.75%、组合47.92% | gating signal；不能与后续任务池串成同一增长曲线 [S03] |
| Formal v2 | 0/36 通过修正数据门；0 optimizer、0 正式评估 | CLOSED_DATA_GATE_FAILED，非模型能力负结果 [S04] |
| v2.1 | 48×8=384 次筛选，5 success；仅1任务符合门槛、需6；256-token预算下大量不闭合输出 | 真实筛选；未形成合格训练池，不能记成正式RL完成 [S05] |
| v2.2 | thinking on/off 4096-token DEV 格式实验96轨迹、0更新；Endless fresh runtime9/10合格 | 工程/数据校准，不是训练效果 [S06] |
| v2.3 Phase A | 封存 primary16、alternate8、training-screen96，120项资格记录；该阶段model/optimizer0 | 环境池成果，不能等同于正式A/C完成 [S07] |
| Task86 | M0 20/40；M2 17次SFT更新后9/40；M3 5次GRPO、80 rollout后24/40 | 已反复观察DEV40，M0是项目已有SFT初始化 [S08] |
| Task88/89/90 | 88：20U/320→15/40；89：5U/80→17/40；90：固定M3换parser→24/40 | 不支持“更多更新或parser一定提升”；不同起点/预算不能单因素归因 [S09–S11] |
| Task91–98 | 91为CPU可行性；92–94评估启动失败；96 Hindsight-only5U/80→8/40；97数据门过、训练未启；98三次chain Claim消耗，02/03 SFT34U，GRPO和DEV未完成 | 不能漏掉已完成SFT，也不能把NOT_EVALUATED写成0/40 [S08,S12a–S15] |
| Task115/117 | Task115有adapter候选、正式completion失败；Task117CPU合并不新增训练更新 | merge不是SFT成功回执。旧v12启动时R0字节身份仍未补证 [S16] |
| Rebuild v12 | U1–U3共3次真实更新、48 Episode、31 reward success；U4 16 reward0，未发生第4更新 | 保留Step3，不是0更新。第4批失败上游原因未唯一确定 [S16,S21] |
| Step3 R1–R4 | R1属性、R2JSON身份、R3UUID运行时失败；R4完成DEV40，28/40、153调用、18 length/parser事件 | R1–R3 NOT_RUN；R4不是干净独立盲测。运行时资格验证不计任务评估成绩 [S24] |
| Task35/36 | 信号审查完成；R0保全14文件、16,397,433,728 bytes、tree56cf…075e | 当前可证明共同R0，不倒推认证旧v12内存加载 [S16,S17] |
| Task37/38 | 旧SIF字节未获得；训练/评估未开始；管理员后续报告不可恢复 | 旧协议停止，被明确的新Task39协议替代 [S18,S19,U,Issue39] |
| Task39 | 新同R0 A/C均3更新/48Episode，正式新池评估仍未开始 | 训练与导出存在；完整模型字节验收尚有缺项，见下节 |
| Task40 / Task41 / Task43 | 存储Task40曾0删除；论文Task40/Issue42属于另工作流；Task41定向删除完成；Task43阶段报告已交付 | 名称按日期+Issue+commit区分，不能因同名混同完成状态 |

未在本轮读取的每个历史子attempt精确计数仍为 X；本表是主实验事实，不自称覆盖所有 Task159–178 子运行的完整原始登记。

## 4. Task39：训练证据与导出身份

本轮在 `lh4090-node031` 于 **2026-10-27 08:30:19 UTC / 16:30:19 CST** 只读核对指定记录。[S：本包metadata]

| 项目 | A | C |
|---|---|---|
| run ID | task39-a-grpo-seed17-three-updates | task39-c-hindsight-rlsd-seed17-three-updates |
| 实际代码 | `6941a1a4a1def9086b0f82c2a52829a7da2f993d` | 同左 |
| config SHA | `9a6e0b9f73f52729376229ed1e1f691667ad8b02caf235e221a5b0139483c405` | `7c509635dfa17a5bb00638bbcc303fc7a9c32750c378a7026b0e8338ea5aa482` |
| 逐更新Episode / 正reward | 16/10、16/10、16/8 | 16/11、16/15、16/11 |
| 四个rank completed / update gate | 各3 / 各3 | 各3 / 各3 |
| raw_grad_norm | .200669、.328157、.350401 | .229202、.081732、.284172 |
| HF元数据 | 7 shards、399 keys、32,762,987,240 bytes | 同结构/大小 |
| exit / 状态文件 | 0 / RUN_STARTED | 0 / RUN_STARTED |

C：48个Critic有效轨迹、275 Turn、0 fallback；四个rank Teacher real139/139/136/136，dummy27/27/30/30；SP副本不能相加当成唯一Turn。真实RLSD delta_abs_mean约.16604/.14841/.15060，effective_advantage_changed_ratio约.47160/.12310/.44996，为Worker汇总而非全局唯一token分数。

**步数对应的证据已比原交接更充分。** C日志LF2834保存global_step_3，LF2863结束保存global_step_4，LF2874成功导出HF；固定SkyRL trainer.py SHA `504a125a…94bdf`，LF358在循环末尾增加global_step，LF367–374在退出后再save。四个rank只有3次更新。因此编号4可由结束保存解释，未发现第4次optimizer。此为H+源码D支持，不是两份权重逐参数等价检查。

两个HF index SHA相同 `22264021…0877` 只证明参数名到分片映射相同，**不证明A/C权重相同**。本轮没有读取大权重、重新hash模型或加载checkpoint。尚缺：两臂全部权重shard的受验收内容身份、与既有冻结输出的对应、完整export/checkpoint验收收据、状态结案补记。训练证据可提升为已核验，最终模型完整验收仍为PARTIAL。

原始根：`/mnt/data/ywj/task39_rebuilt_environment_20261026/runs/<run ID>/run`；主要证据在 `logs/trainer.log`、`metrics/provenance.jsonl`、`metrics/terminal_rlsd_evidence/optimizer_step_events/rank_??_summary.json`、`trainer.exit_code`、`exports/global_step_4/policy`。本包保存其精确来源路径和小文件哈希。

## 5. Task39：环境、暴露边界与评估

旧Phase-A primary16已因答案暴露隔离。replacement16从另外TRAINING_SCREEN96中排除4个TRAIN10、2个旧DEV40身份后，在90个候选上按冻结哈希排序选取。旧暴露记录不自动污染新池；Issue39评论6431151415已裁定保留当前replacement16，不换17–32、不重训。

新SIF是Task39新协议产物，不是Task37旧SIF的字节恢复。结果标签仍需注明结果未见、非严格身份盲测；不能与旧DEV40跨环境混比。

本轮只读小receipt和文件stat，未读取任何SIF内容或隔离资产：

- lock SHA：`0fd8b6a4188c4d93e9d27f8a49580d2dda50dabeea898a9feceea2864899256f`。
- primary manifest SHA：`936227f07f9b0d5fcf4094527a1120b4a1562270fd4970b685575799e247a6cb`，与lock声明一致。
- 5份BUILD_PASS receipt及对应文件存在、字节数一致；receipt内SHA见metadata。**未重新计算SIF内容SHA**，当前字节未变不因此获证。
- #6为 `task_000000_5099beb6`，续建attempt `replacement_pool_20261027_v2_cont11_20261027a`，returncode255。现存失败日志SHA `b4789ee7b375840510b896257a997a317dfa9bc6389971b589c6c12fbdebd65d`，其中8处503、0处502、含冻结时间20261026T000000Z；此前Issue“502/503”描述更宽，不能冒充此份日志逐字内容。
- #7–16无成功构建receipt；#6失败+其余10项，合计11项未完成。没有本轮snapshot服务健康探测，服务**当前**是否恢复是UNKNOWN。
- 已核对Task39批准的 `/claims` 命名空间，仅有A/C训练Claim；无评估Claim。此为限定目录观测，不是全服务器不存在任意未知Claim的证明。没有正式64+64结果，状态NOT_STARTED/NOT_RUN。

## 6. 实时资源与权限不是同一事实

同一08:30:19UTC观测：八卡显存0MiB，无compute apps；GPU7瞬时2% util；`/mnt/data` free461,493,792,768 bytes；`/dev/shm` free253,986,349,056 bytes；MemAvailable498,160,764 kB。`docker ps`只读列出 `c1635be4f670 verl Up 2 weeks`；未进入、停止、修改容器。tmux仍有两个历史服务名称，不等同于Task39在跑。

用户此前确认独占是U类授权事实；当前无负载是S类资源观测。二者不能互相替代，也不表示已通过未来GPU门禁。时间变化后必须重新读取。**最新暂停指令优先于Issue39既有条件GO，本轮不得恢复构建或评估。**

## 7. Task41与Task43：必须保留的修正

Task41 commit `24e5edd212aef7147aecb1defdfc95624ea184cd`：删除Task03 step5/10的28个FSDP恢复文件，包含**模型分片、optimizer、extra state、trainer/data state**，不只是optimizer state。不可逆失去这两个节点的训练恢复能力；保留step5/10/20 HF、step20 checkpoint、R0、A/C、配置/日志/Claim/SIF及他人资产。共享df净增196,583,628,800 bytes，不等于每字节都能精确归因，原unlink stdout遗失需保留限制。[S20]

Task43最新报告 `90dddff0a0a93fd66952ee8e36c60da0e4a37e9c`，新增证据 `b4ae36ed62f7cc44e759355f45d5a93a9dcec1ec`：

- U4四任务：4ad2b6d1、99eebca3、ed4f1aa3、cc48ff40；16个reward文件均0、14份journal。
- 前两题在U3分别1/4、2/4，U4均0/4；后两题是本次运行首次出现。因此“全是新难题”不成立，“更新导致崩溃”仍未获因果证明。
- 16个组中5全成功、5全失败、6混合；all-same reward使outcome advantage归零，不能由此推出总loss必零。
- 缺逐请求finish/parser、工具输出/rc、reset/SIF绑定、Verifier终态/receipt和可靠局部贡献标签。难度、采样、参数变化、执行/判分故障份额仍不可区分。
- 状态 `RCA_PARTIAL_UPSTREAM_UNKNOWN`；阶段性交付完成，唯一根因未查明。论文用途与阿里实验事实引用分开。[S21]

## 8. 当前三个待验收事项与停止点

1. 完成认知对齐审阅：20题答复、来源分级、旧状态差异与本基线接受；Issue44项目master大包仍有独立未完成范围，不能因本包交付擅自关Issue。
2. Task39验收缺口：训练证据已核对；完整模型字节/导出验收与SIF5/16账本仍须在允许范围内补齐。本轮仅发布已有小receipt与身份信息，不消耗运行机会。
3. Task43未知边界：保留已查明reward/任务事实；历史未持久化的上下游字段不能靠理论填补，也不能偷偷重跑来补证。

用户决定项：何时恢复实验；若冻结源长期不可用是否修改获取路径；是否新增需要模型/Verifier/环境执行的补证。Codex当前可自主事项：修正文档、校验链接/计数、索引已授权历史小receipt。后续实验顺序只能作为建议，不是执行计划：恢复同一冻结源→补SIF→模型/槽位验收→资源/授权→独立配对评估。

**文档交付后暂停。无新实验已由本文件授权。**
