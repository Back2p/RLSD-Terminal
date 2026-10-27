# Codex 对阿里项目实验主线的对齐答复

答复日期：2026-10-27。对应请求：`b01b1c59779def51948d83a40219770b9e96c768`；本次交付在该commit上新增文档，不修改原提问、实验代码或资产。

**我的理解：本项目要接续并完善已有Terminal Agent实验，查清做过什么、结果及资产是否可信、失败在哪里、哪些条件下可以安全继续。论文开题可以引用这些事实，但不决定本项目的原始目标或当前执行权限。** 当前实验推进已暂停，本轮终点是提交本答复与共同基线、在Issue44回帖，然后等待审阅。

阅读配套：[共同事实基线](SHARED_EXPERIMENT_PROJECT_BASELINE.md)、[不可变来源索引](SOURCE_INDEX.md)、[实时只读元数据](evidence/SERVER_READ_ONLY_METADATA.json)。Sxx引用在索引中展开为完整commit、路径、SHA及链接；不依赖某个可移动分支恰好含所有最新文件。

证据标记：**R**=固定仓库/Issue核验；**H**=原始历史receipt/log；**S**=本轮服务器直接读取；**U**=用户/管理员报告；**D**=推导；**X**=UNKNOWN。高置信度只针对所述事实，不能跨越到未证明的因果解释。

## Q1. 阿里实验主线与硕士论文工作流如何区分？

- **答案：** 阿里项目负责原有实验的技术路线、执行状态、方法效果、环境与模型身份、失败和资产交接。硕士论文工作流负责从证据提出研究问题、文献定位与开题论证；Issue46是后者入口。本轮以本专用文档和Issue44为对齐入口。模型、日志、源代码、训练/评估报告可共同引用，但要分别注明用途、版本、证据时点；训练授权、论文主张、任务验收和交付清单分别管理。
- **状态：CONFIRMED。证据类：R+用户本轮明确指令。置信度：HIGH。**
- **证据：** S00；Issue44评论[6437055829](https://github.com/Back2p/RLSD-Terminal/issues/44#issuecomment-6437055829)。本轮没有以Issue46批准或触发任何工作。
- **未解决项：** 本包审阅后，两个工作流各自的后续决策由用户确定。
- **对ChatGPT理解的修正：** 专用文档的范围划分正确；Task43的原任务虽有论文标签，其历史TRAIN事实可以引用，但不能把其论文论证部分提升为阿里项目已选定的新算法。

## Q2. 项目原始工程与实验目标是什么？

- **答案：** 初始目标是保持RLSD核心信用重加权机制，将单轮response换成多轮Terminal轨迹：Observation留在因果上下文，Actor只训练真实采样Action tokens；Teacher在不泄漏给Student的条件下使用TRAIN特权guideline；依托SkyRL/Endless、明确GRPO，比较相同终局Verifier目标下是否有收益。初期明确需要可运行环境、原始Token/上下文/mask对齐及独立评估，而非只有公式或CPU测试。Hindsight轮级缩放是后续直接RLSD结果不佳后发展的项目模块，不是最初已证实的方案。
- **状态：CONFIRMED。证据类：R。置信度：HIGH。**
- **证据：** S01三份初始设计/审计/实现报告；S02机制分析与S03轮级/组合pilot；Task39执行源S22。初始设计修订说明明确采用官方实现的λ插值。
- **未解决项：** 当前迁移实现不能自称原论文完整实验复现；本轮不重新提出论文方法或改变训练目标。
- **修正：** ChatGPT对原始Action/Observation合同的概括正确。应补充“项目M0不是raw Base”和“Hindsight是后续路线”，避免用后来的叙事回写历史。

## Q3. 哪些目标完成、被替代、阻断或未完成？

| 原有目标/阶段 | 状态 | 精确依据与边界 |
|---|---|---|
| SkyRL/Terminal迁移、真实训练闭环 | 已完成过 | S01、S02、S03及本轮Task39 H/S；不等于每次历史attempt成功 |
| 直接RLSD正收益 | 未被支持 | S02：平均低于GRPO，CI跨0 |
| 轮级与组合可行性 | pilot完成 | S03正向小信号，尚非稳定效果认证 |
| Formal v2原任务源 | 关闭/被后续路线替代 | S04：0/36数据门，不是0成功率实验 |
| v2.1/v2.2任务与格式/环境校准 | 具体子任务完成，正式学习目标未因此完成 | S05/S06 |
| v2.3 Phase-A环境池 | 资格池封存完成 | S07，模型/optimizer0 |
| 旧Task86–98模型路线 | 部分完成、部分失败 | Q5分列；不能统一写“无训练”或“都跑完” |
| 旧v12五更新目标 | 未完成；前三更新有效保存 | S16，U4门禁后停止 |
| Step3可评估模型/DEV40 | 已完成 | S24，R4=28/40 |
| R0保全 | 已完成 | S17；不能补证旧v12运行时字节 |
| Task37旧SIF恢复/旧配对 | 阻断后停止 | S18/S19；管理员不可恢复属U；Task39是新协议 |
| Task39新A/C训练 | 已核实完成3/48各一臂 | 本包H/S；模型完整导出验收仍PARTIAL |
| Task39新池正式配对评估 | 未完成 | 5个成功SIF receipt、#6构建失败、无已知评估Claim |
| Task43唯一上游根因 | 未完成 | S21为阶段性RCA，不是无报告 |
| Issue44全项目master包 | 仍未完整交付 | 此次两文档是该Issue的范围对齐子交付，不擅自宣告全部清单完成 |

- **状态：PARTIAL（项目级目标混合状态）。证据类：R/H/S/U。置信度：HIGH，对未读取子运行保持X。**
- **未解决项：** 模型字节验收、新环境/评估、RCA未知项、master包覆盖缺项。
- **修正：** 已完成训练、工程门禁、方法收益、交接完成是四件事，不能互相代替。

## Q4. 当前应从哪些Issue和分支核验状态？

- **答案：** Issue44+本专用分支负责阿里项目认知/交接；Issue39负责原配对实验授权与变更历史；Issue43+其独立结果分支负责旧v12 RCA；Issue41负责已执行定向清理边界。Issue35/36/37/38保留各自完成/停止记录。Issue42中的论文Task40与本项目同名存储Task40分开标识。
- **状态：CONFIRMED。证据类：R。置信度：HIGH。**
- **证据入口：**
  - `supervisor/alibaba-experiment-handoff-alignment-20261027` / 输入`b01b1c5`，Issue44；本次答复提交在该输入基础上。
  - Task39 `codex/task39-paired-eval-20261027`：`6b82e690…`是旧本地准备快照；实际训练`6941a1a4…`。不能将6b82的“未选出替代池”当作当前服务器状态。[S22,S23]
  - Task43 `codex/task43-u4-reward-homogeneity-rca-20261027` / `90dddff0…`。[S21]
  - Task36 `codex/task36-r0-preservation-heldout-20261026` / `e2b62e0f…`。[S17]
  - Task41 `codex/task41-intermediate-prune-20261026` / `24e5edd2…`。[S20]
- **未解决项：** main与任务分支不自动聚合全部最新报告；需要维护来源索引，而非随意认定某一HEAD是全项目真相。
- **修正：** Issue44正文“Task43未报完成”应被其后续6436695686评论与S21更新；旧正文保留但标OUTDATED。

## Q5. 核对主要历史运行、更新、rollout、结果与身份限制

| 家族/运行 | 更新 / 轨迹或资格记录 | 结果/状态 | 来源与限制 |
|---|---|---|---|
| Formal v1 | 每臂5×20U；640 held-out评估轨迹 | GRPO35.31%，directRLSD30.94%，差−4.375pp，CI[−14.375,+3.438] | S02；报告一处“100/100 total”与10runs×20矛盾。每臂100、合计200是D，不照抄成总100；本轮未复查全部原始计数器 |
| Task14 | 3臂×2seed×5U；各16槽endpoint | Hindsight37.5% vs GRPO28.125% | S03，小pilot |
| Task16 | 3臂×2seed×5U；总144评估轨迹 | GRPO37.5%，H43.75%，H+R47.92% | S03，组合仅比H多2/48成功，不能夸大 |
| Formal v2 | 36候选、0/36合格；optimizer0、正式评估0 | CLOSED_DATA_GATE_FAILED | S04 |
| v2.1 | 48题×8筛选=384，5成功；optimizer/正式比较未完成 | 仅1/6要求的中等难度任务；parser/truncation问题 | S05；不是正式训练成功率 |
| v2.2 | on/off96 DEV轨迹、0U；fresh runtime9/10合格 | 校准与环境成果 | S06；不代表credit有效 |
| v2.3 Phase A | 120项资格记录，primary16+alternate8+screen96；该阶段0U/0模型 | 资格池封存 | S07；本次不把后续screen混入PhaseA计数 |
| Task86 M0/M2/M3 | M0本轮0新增；M2 SFT17U/24成功轨迹/135Action样本；M3 GRPO5U/80 rollout | DEV20/40、9/40、24/40 | S08及其原始证据索引；M0原为Task83 mergedSFT候选 |
| Task87 | 只读数据/Verifier RCA，未启动新的诊断Claim | 原始失败断言UNKNOWN；bootstrap/日志保全风险 | S26；不得由shell rc0宣称pytest成功 |
| Task88 B-v3 | 20U/320 fresh rollout | DEV15/40 | S09；导出hash有单独勘误，不修改原closeout |
| Task89 | M3起点，lr3e-7，5U/80 | DEV17/40 | S10，非同起点同预算的纯消融 |
| Task90 | 固定M3、0训练更新 | parser版DEV24/40，恢复回调0 | S11，无新训练收益 |
| Task91 | CPU反馈可行性任务 | 非新效果结果 | S08历史索引；本轮未逐项复核所有fixture，细节PARTIAL |
| Task92/93/94 | 没有完成模型评估轨迹 | 92 core1.1TB门；93空CUDA_VISIBLE_DEVICES；94外层与core磁盘门不一致；Claim已消耗 | S12a/b/c，均NOT_EVALUATED，不是0/40 |
| Task95/96 | 95历次准备/启动不等于有效Hindsight训练；96有方法身份合同并完成5U/80 | Task96 H-only DEV8/40、Critic80有效、Teacher0 | S13；本轮未穷尽95每子attempt的更新数，保留X |
| Task97 | 48成功轨迹、265Action样本、26654token的数据门通过；训练Claim未建 | NO_GO，runtime未就绪 | S14，数据不是新SFT更新 |
| Task98 production | attempt01首batch前失败；02 SFT34U+merge；03 SFT34U、merge前失败 | 三chain Claim耗尽；GRPO0、DEV未评估 | S15，02/03是真实SFT，不可省略 |
| Task115→117 | adapter候选→CPU合并；Task115正式completion失败；merge本身0更新 | M2_POSTHOC_CANDIDATE | S16；不与Task98成功SFT stage混同 |
| Task159–162 / Rebuild v1–v11 | 逐次推进到rollout、Critic、Teacher、backward前后；未形成该C路线首个optimizer更新 | 多个启动/绑定/接口/显存/SP entropy失败已封存 | S16及执行commit链；本轮未重建每个子attempt完整计数，逐运行UNKNOWN不填补 |
| Rebuild v12 | U1–U3真3U、48Episode、31正reward；U4另16Episode全0、0新增U | 三更新Step3保存，五更新目标未完成 | S16/S21；U4未进入provenance成功批次不代表没发生 |
| Step3导出 | CPU-only适配/导出/加载；0新训练U | 399张量FP32可加载；导出不是第四更新 | S24/S25及Issue26历史 |
| Step3 R1/R2/R3 | 完成评估轨迹0 | 属性名/JSON键类型/UUID启动问题；旧Claim封存 | S24+Issue26/28/30历史；R3曾将file_created误计1需勘误 |
| GPU qualifications | 模型加载/worker配置验证，不是任务推理 | 有成功加载也有后验收或preclaim失败 | 不算DEV分数；未在本轮逐Claim复核Q1–Q4所有原始文件 |
| Step3 R4 | 40槽，153模型调用、18 length/parser事件 | 28/40，DEV40_COMPLETE | S24；非严格独立盲测，INIT_IDENTITY_UNPROVEN |
| Task35/36 | 只读信号/来源审查；R0 14文件保全 | 已交付，无新GPU | S16/S17 |
| Task37/38 | 新训练/评估0，相关Claim未消费 | 原SIF不可证明获得，旧协议未运行 | S18/S19；管理员不可恢复为U |
| 存储Task40/41 | 40无安全回收0删除；41指定28文件已删除 | C磁盘门得以恢复，随后C启动 | S20+Issue39；论文Task40/Issue42另列 |
| Task43 | 64历史reward核对，U4原始16零reward、14journal | RCA_PARTIAL_UPSTREAM_UNKNOWN | S21；不产生新optimizer |
| Task39 | A/C各3U/48；C机制记录非零 | 新池正式评估NOT_STARTED | 本包H/S，Q10–12详述 |

- **状态：PARTIAL（主家族有据，未认证全部子attempt）。置信度：HIGH针对有来源数字；其余明确X。**
- **未解决项：** 完整逐run registry仍属Issue44主包后续清单；本轮不为了填表执行任何模型、任务或Claim。
- **修正：** 文档给出的主要数字大体正确；补足早期真实训练、Task98部分成功stage和report计数矛盾，避免把所有工程失败统称“从未训练”。

## Q6. 哪些有真实更新证据，哪些只是工程阶段？

- **答案：** Formal v1、Task14/16、Task86 M2/M3、Task88/89、Task96、Task98成功SFT stage、v12 U1–U3以及Task39 A/C有训练日志/计数或封存报告。Task39本轮已直接读回四rank摘要+三次有限grad_norm+三批provenance+exit0，训练完成证据不再仅来自用户转述。
- CPU测试/startup-check、环境资格、SIF BUILD_PASS、Teacher/Student模型加载、完整rollout/Verifier、CPU merge/export都不能替代optimizer证据；评估期间optimizer应为0。Task39训练reward正例A28/48、C37/48也不是64槽评估结果。
- **状态：CONFIRMED，历史全子attempt覆盖仍PARTIAL。证据：S02/S03/S08–S16、本包metadata `arms.*.rank_summaries/worker_update_metrics/updates`。置信度：HIGH。**
- **未解决项：** wrapper正常返回和真正底层applied的潜在边界仍应依完整证据判断；不能仅看进度条。本轮未改计数实现，也无证据表明Task39跳过了实际step。
- **修正：** “首个optimizer待完成/仍0次”已过时；“CPU通过即GPU可靠”始终不成立。

## Q7. Step3与历史扩展SFT同为28/40，能说明什么？

- **答案：** 两者在旧DEV40数值相同，后者是历史候选模型成绩，Step3是三更新模型的独立实测。没有本轮同R0配对，没有证明v12启动加载的`/dev/shm`字节就是历史70%模型。Task36后来保存的R0与历史merge tree相同，不能倒推旧运行内存身份。
- DEV40反复观察，10题×4槽不是40道独立题；Step3还存在18次4096-token截断/parser事件。相同总分可能隐藏逐题迁移，不能仅据28=28宣布RLSD无效或有效。
- **状态：CONFIRMED（比较限制），初始化对应UNKNOWN。证据：S16/S17/S24。置信度：HIGH。**
- **未解决项：** 历史初始化启动身份缺口可能不可逆；不能用后来hash补造。新Task39同R0设计用于向前解决可解释对照，非修补旧因果结论。
- **修正：** ChatGPT保留INIT_IDENTITY_UNPROVEN正确；不应再把旧扩展SFT70%自动叫作旧v12精确R0 baseline。

## Q8. Task41究竟删了什么？

- **答案：** 删除Task03 run的`checkpoints/global_step_5`和`global_step_10`中28个精确恢复文件，包含模型分片、optimizer分片、extra state、trainer/data state；相应根也经删除后检查不再存在。失去这两个step的完整训练恢复能力。保留step5/10/20 HF、step20训练checkpoint、配置、日志、Claim及R0、A/C、SIF和他人资产。
- `df`净增196,583,628,800 bytes，候选allocated196,583,612,416 bytes，差16384；共享盘且原unlink stdout丢失，不能声称每字节净增完全由删除贡献或编造逐文件完成时间。
- **状态：CONFIRMED（历史执行及边界）。证据类：R/H。置信度：HIGH。**
- **证据：** S20 `PROOF_RECEIPTS_AND_SCIENTIFIC_LIMITS.md`、`DELETION_LEDGER.jsonl`、`PRESERVE_CORE_ASSETS.md`；commit`24e5edd2…`。
- **未解决项：** 本轮不重新扫描或清理磁盘；旧文件不能恢复。保留HF不等于保留optimizer resume能力。
- **修正：** 专用文档“28个FSDP optimizer-state恢复文件”范围过窄，应改为“28个FSDP训练恢复文件”。

## Q9. Task39的几种任务池和SIF协议怎样区分？

- **答案/时间线：**
  1. Task37要求Phase-A原primary16的旧SIF字节；Task38未找到，管理员后续U报告不可恢复。停止旧协议，不把新构建当恢复。
  2. 2026-10-26 Issue39[6411533130](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6411533130)批准新环境协议：同源任务树、新SIF身份、同R0 A/C各3U/48。
  3. A/C训练完成后，旧primary16发生答案输出事故。[6423913752](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6423913752)、[6428370184](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6428370184)隔离整批，不能用于正式主成绩；本轮不访问隔离资产。
  4. replacement16来自另96候选，排除4个TRAIN、2个DEV身份，90项按原hash排序取前16；与旧primary16 ID/tree不重叠。
  5. [6431151415](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6431151415)确认旧泄露记录不是新池泄露证据，保留当前16和5SIF，不转17–32。
  6. 新池第6构建发生冻结snapshot获取错误，未进入评估。[6431705375](https://github.com/Back2p/RLSD-Terminal/issues/39#issuecomment-6431705375)
- **状态：CONFIRMED（记录与当前receipt），历史事件范围裁定依R；旧字节不可恢复含U。置信度：HIGH。**
- **未解决项：** 当前新16环境未齐；身份曾公开，所以称结果未见留出，不能称严格身份盲测。
- **修正：** 不得把旧primary16暴露扩大为replacement16污染，不得因历史事故反复换题；也不得把替代池SIF叫旧冻结SIF。

## Q10. A/C训练、模型导出和机制有哪些原始证据，缺什么？

- **答案：** 本轮服务器小元数据读取直接补上了此前用户报告之外的证据。精确源路径、SHA和观测时间保存在本包metadata的`arms`。

| 证据 | A | C |
|---|---|---|
| run root | `/mnt/data/ywj/task39_rebuilt_environment_20261026/runs/task39-a-grpo-seed17-three-updates/run` | 同父目录`task39-c-hindsight-rlsd-seed17-three-updates/run` |
| Claim | 各自attempt01，文件存在并含原绑定 | 各自独立，未修改 |
| 训练provenance | steps1/2/3各16 Episode；reward10/10/8 | steps1/2/3各16；reward11/15/11 |
| Policy摘要 | rank00–03均completed3、gate3 | 同左；Teacher-scored microbatch各24 |
| Teacher | 未启用 | real139/139/136/136、dummy27/27/30/30；SP重复不直接相加 |
| Critic/Turn/RLSD | 不适用 | 48有效、275Turn、fallback0；实际delta及重加权指标非零 |
| log/exit | 三次有限grad_norm、exit0 | 三次有限grad_norm、exit0 |
| HF | `exports/global_step_4/policy`，399keys/7shards | 同结构；不能凭同index hash认定同权重 |

执行代码`6941a1a4…`；A配置SHA`9a6e0b9f…c405`，C`7c509635…a482`，本轮重算配置小文件hash与startup identity一致。

**step3→export4对应：** 固定SkyRL `trainer.py` SHA`504a125a…94bdf`，LF358每轮末尾`global_step+=1`；LF367–374退出循环后最后保存。因此3次更新后目录编号4有源码解释；C日志LF2834保存step3，LF2863保存step4、LF2874导出，rank guard只有3次。A也有相同模式。旧step3 checkpoint已由训练自带保留策略清理，只剩step4；本轮没有执行删除。

**缺口：** 全部HF权重分片的新鲜内容hash或已有完整验收收据核对、checkpoint/export逐参数对应证明、完整结束receipt，以及RUN_STARTED状态的结案补记。本轮未读取大权重，不能将结构/大小/hash(index)提升为权重完整性。两份HF权重各32,762,987,240 bytes仅为stat总和。

- **状态：PARTIAL（训练完成CONFIRMED，完整模型字节验收未完成）。证据类：H/S+源码D。置信度：HIGH针对更新/退出/结构，MEDIUM针对未经参数比对的导出对应。**
- **未解决项：** 上述完整权重身份、checkpoint/export对应验收和结案receipt；本轮不以大文件读取或模型加载替代文档边界。
- **修正：** 原“仅用户报告”描述有其旧证据时点，现在训练证据已提升；但不能一口气升级为模型全部验收PASS。

## Q11. replacement16、前5、#6和其余10项有什么证据？

- **答案：** 现在有直接服务器metadata，不再只有Issue转述；本轮仅读lock/manifest/build receipt和stat，不读任务内容、SIF字节或任何隔离文件。
- 根：`/mnt/data/ywj/task39_rebuilt_environment_20261026/replacement_eval_20261027_v2`。
- lock完整SHA`0fd8b6a4188c4d93e9d27f8a49580d2dda50dabeea898a9feceea2864899256f`；manifest`936227f07f9b0d5fcf4094527a1120b4a1562270fd4970b685575799e247a6cb`，与lock声明相同。16个ID/源树hash/rank/顺序保存在metadata `replacement16.task_order`。

| 顺序 | task后缀 | 已保存成功receipt bytes | receipt SHA256（非本轮SIF重hash） |
|---:|---|---:|---|
| 1 | 7ef80422 | 108711936 | ab81ff370734680b74f9030369593fbc3ac053ac5a1086eccdb6b2a9a4eef7c3 |
| 2 | cfe02312 | 49577984 | f46084972991a12d40d867870aa0f0564b8c4a92e7a56fe1a92a78655bb567de |
| 3 | 5664908c | 105721856 | 2558a3bc1ef2273b40ce7db913b44e09e4b93eee1a23c20e57528a65db5e045c |
| 4 | fc83dfaf | 139296768 | 7cb97f58745ea0c723a0b57dbeafd3d153b0fdf3d5d72967c3368e6ec3bc8cb7 |
| 5 | 55d66a27 | 148291584 | 79e15386d0cc06b014b1e01c02d3c418868d26792b6ed083edfdfa4ec7f4aa07 |

此表SHA列是receipt记录的**SIF内容摘要**，不是receipt文件本身hash。五文件本轮stat均存在且大小一致；新鲜内容一致性未重hash，因此不宣称本轮完整SHA验收。

#6=`task_000000_5099beb6`：续建attempt`replacement_pool_20261027_v2_cont11_20261027a`，`build_receipts.jsonl`记录BUILD_FAILED/returncode255，未新增有效SIF；log3926bytes，SHA`b4789ee7…d65d`，8处503、0处502，含原冻结snapshot时间。模型/rollout/Verifier调用0、tests false来自该历史receipt。本轮没有重试，也没有访问snapshot端点。

#7–16依序为1f619a68、7674ac16、8b547188、7d2d02ae、920aabd5、108c31ff、93a3581a、72541cd2、d16b7d78、9aca89bf；没有成功receipt。应表述“#6失败+其后10项待完成”，不能说只剩10，或5文件当前hash已复核。

- **状态：PARTIAL（冻结/receipt/stat确认，当前SIF字节及服务健康UNKNOWN）。证据类：H/S，源时点先前叙述U/R。置信度：HIGH。**
- **未解决项：** 原snapshot当前是否恢复、本轮SIF内容是否保持receipt身份、后续11构建未完成。不会在本轮以探测或构建补齐。
- **修正：** “502/503”是历史Issue概括，本次这一个续建attempt日志具体为503；不能以失败旧日志断言服务此刻仍坏。

## Q12. 当前Claim、GPU、磁盘/RAM、verl状态是什么？

- **答案：** 本轮S类观测时间 **2026-10-27 08:30:19 UTC / 16:30:19 CST**：
  - Task39批准的`/claims`目录只有两份A/C训练Claim，没有评估Claim；没有Task39正式评估结果。检查范围是该命名空间，不对任意未知位置作全服务器不存在证明。
  - 八GPU显存0MiB、compute apps为空；GPU7瞬时2% util，其余0。不是未来资源担保。
  - `/mnt/data` free461,493,792,768 bytes；`/dev/shm` free253,986,349,056 bytes；MemAvailable498,160,764 kB。共享df不证明个人2TB额度。
  - `docker ps`只读列出`c1635be4f670 verl Up 2 weeks`。未进入、停止或修改；其未来是否用GPU依用户授权信息，不能由当前空载推断。
  - tmux有`docker_registry_proxy_20260901`、`step3_dev40_20261026`名称；名称不是活跃Task39推理证据，也未触碰这些会话。
- **状态：CONFIRMED（限定时点/命名空间），后续状态UNKNOWN。证据类：S；独占使用权U。置信度：HIGH。**
- **证据：** 本包metadata顶层与`claim_namespace`；采集器仅执行查询命令，没有项目runtime import。
- **未解决项：** 未来GPU授权有效期、再次执行前资源状态、完整Claim路径协议；暂停期间不因空闲自动使用。
- **修正：** 专用文档的“没有SSH实时快照”描述是旧状态，现由带时间戳快照替代；不能把过去快照挪成未来实时状态。

## Q13. 既有授权下下一动作是什么，哪些需新授权？

- **答案：** **以用户最新暂停为准，现在只允许完成认知对齐、只读索引和文档交付。** Issue39先前条件GO不等于当前可以跳过暂停恢复构建/评估。
- 若后续明确恢复且沿原条件：先确认原snapshot健康与已有5SIF身份，再以新构建attempt补#6及其后10项；模型/槽位/资源及授权全过后才能创建新评估Claim。这是既有历史执行路径说明，本轮未执行。
- 需要明确新决策：解除当前暂停；改变冻结snapshot时点/URI/依赖/基础镜像；更换任务/Verifier/评估协议；新训练、额外seed、补跑模型或RCA实验；超出原额度的Claim；额外资产删除。普通文档链接、状态/字段错误可在本轮自主修正。
- **状态：CONFIRMED。证据类：当前用户指令+R。置信度：HIGH。**
- **证据：** S00权限段；Issue39评论6431705375与Issue44评论6437055829，后到的当前用户暂停约束优先。
- **未解决项：** 由用户和ChatGPT审阅后决定恢复日期与具体范围。
- **修正：** 旧“自主推进直到配对结果”的授权不能覆盖本轮明确停止边界。

## Q14. Task43确认了什么，哪些仍不能归因？

- **答案：** 报告已在`90dddff0…`交付；`b4ae36ed…`新增U4原始证据。已确认4个任务与16份数值0 reward、14份命令journal；任务轮转改变组成；4ad2b6d1和99eebca3在U3分别1/4和2/4，U4均0/4，另两题ed4f1aa3、cc48ff40为本次首次出现。全16组中5全成功、5全失败、6混合。
- 不能区分：任务难度、采样相关/随机、模型三次更新、reset/工具执行、解析/length、Verifier是否正常判分的份额；不能从“reward文件可读0”推出任务真正不正确，也不能从14journal推出14成功执行。缺Observation、工具rc、Verifier receipt/终态、实际SIF绑定、逐请求finish/parser。
- 可排除的**具体说法**：“U4全部首次新难题”“整批根本没有任何Action执行记录”“聚合器把现存非零reward文件变0”“Critic导致上游reward全0”。不能借此排除所有工程故障。
- **状态：PARTIAL，正式状态RCA_PARTIAL_UPSTREAM_UNKNOWN。证据类：R/H+有限D。置信度：HIGH针对已确认现象；因果LOW/UNKNOWN。**
- **证据：** S21五份精确源，Issue43评论[6436695018](https://github.com/Back2p/RLSD-Terminal/issues/43#issuecomment-6436695018)。本轮未再读取原始任务内容。
- **未解决项：** 关键历史字段可能从未持久化；不能通过另一次实验伪装原运行证据。
- **修正：** ChatGPT专用文档此处正确；Issue44旧正文中“Task43尚未报告”已过时，不应重复。

## Q15. reward、优势、loss、更新和能力有什么层次区别？

| 层次 | 已有直接证据 | 不能推出 |
|---|---|---|
| Episode reward | U4 16份reward.txt均数字0 | Verifier一定正确/任务没有任何进展 |
| Group outcome优势 | G=4二值reward全同，则GRPO相对优势归零 | 多轮场景独有缺陷；或总loss必为0 |
| Turn credit/advantage | Critic有101数值credit；乘法A_turn=A_episode×有界因子保零点 | 数值分数等于真实贡献；零组存在已验证可学的正确过程标签 |
| Token policy contribution | RLSD按sign(A_turn)、Teacher/Student差缩放；零优势使该policy-gradient项归零 | KL等其他loss/梯度必归零；Teacher不起作用于所有批次 |
| optimizer update | U1–U3真更新；U4门禁触发无第4次更新 | 所有梯度方向合理；更新次数等于能力提升 |
| 参数身份/导出 | checkpoint/HF是可保存模型产物 | 同目录编号即同权重，或存在文件即加载/评估通过 |
| 最终能力 | Step3 DEV40实测28/40；Task39尚无64+64 | 旧分数差等于RLSD因果效应 |

- **状态：CONFIRMED（机制和记录），信用语义与收益仍PARTIAL/UNKNOWN。证据：S01/S16/S21/S24、本包metadata。置信度：HIGH。**
- **未解决项：** 不同层的身份绑定、有效样本量与语义标签。SP rank计数与token比例不能当独立样本直接相加。
- **修正：** “Critic有效→RLSD有效→能力提升”的连跳不成立；“优势为零→所有loss必零”也不成立。

## Q16. 哪些是历史事实，哪些仍为研究假设？

- **可描述的事实：** 直接RLSD的Formal v1未给正收益；两个小pilot有方向性组合信号；旧DEV40多路线有正负结果；v12前三次更新、后续全零批次、Step3 28/40；R0快照保存；Task39两臂训练与当前构建/评估状态。
- **仍是假设：** Hindsight正确识别因果贡献；特权Teacher概率差可靠表示该动作好坏；过程信息可在零奖励组提供正确可学方向；新方法会优于GRPO/SFT、泛化到未见任务；更多updates或更大token预算必然提升分数；U4由更新退化、任务难度或bootstrap某一个原因主导。
- **状态：CONFIRMED（事实/假设边界），机制效果PARTIAL。证据：S02/S03/S08/S16/S21/S24。置信度：HIGH。**
- **未解决项：** Task39终点评估及后续必要研究论证。当前不预先指定最终论文方案。
- **修正：** 不把本项目目标收窄为证明某算法必胜；原项目允许真实负结果。

## Q17. 不开展新实验，三个最重要待验收项是什么？

1. **共同基线与交接覆盖验收。** 对齐20题、证据分级、原目标与论文分界，核对Issue44剩余master清单。此次交付不能直接替代全部项目registry。
2. **Task39训练与模型/环境验收边界。** 接受真实3U/48训练证据；明确导出编号4的源码/日志解释、完整模型hash验收仍未完成；确认5个历史SIF receipt与#6失败而非评估失败；保留Claim未开始状态。
3. **Task43阶段结论与未知项验收。** 承认已交付和新找回U4证据；确认上游不可唯一归因，标出缺失字段及不可恢复可能性，不重复公式替代RCA。

- **状态：CONFIRMED（建议优先次序），实际验收等待ChatGPT。证据：S00、Issue44、Q10–15。置信度：HIGH。**
- **未解决项：** 是否允许未来只读补齐大模型字节验收及是否恢复实验，均由审阅后决定。
- **修正：** 现阶段终点是共同认知与交接，不是自动启动下一个算法或论文分析任务。

## Q18. 哪些能从GitHub证明，哪些依赖实时服务器/用户？

| 来源 | 可证明范围 | 不能替代 |
|---|---|---|
| 固定commit文件 | 初始设计、源码、报告内容、保存的Claim/receipt身份、历史数字和勘误 | 当前资产仍存在、当前GPU空闲、未保存的因果事实 |
| Issue评论 | 授权范围、裁定、来源为用户报告的当时状态 | 评论发布不执行训练，也不证明署名者登录过服务器 |
| 本轮服务器metadata | 当时exit/summary/config/index/stat、5build receipt、失败log、资源与批准Claim目录 | 模型/SIF大文件内容未变、未来资源、所有未知路径无Claim |
| 用户/管理员 | 独占使用许可；旧SIF不可恢复；历史日志已同步的事实 | 独立字节恢复或运行时读数 |
| 公式/代码推导 | 零优势乘法保零；step目录编号解释 | 评分语义、能力提升、唯一RCA |
| UNKNOWN | 缺raw输出/终态、历史v12启动字节、当前snapshot服务可用性 | 不由未来实验或合理猜测补写 |

- **状态：CONFIRMED。证据：本包SOURCE_INDEX与metadata。置信度：HIGH。**
- **未解决项：** 主动保持时点和路径范围限定。
- **修正：** 原文谨慎写“用户报告”是当时正确的来源说明；本轮增加S/H证据后应更新，不应指责原文伪造。

## Q19. ChatGPT现有理解最重要的三处错误或遗漏是什么？

1. **Task41删除对象描述错误/过窄。** 不只是optimizer-state；包括模型和trainer/data等恢复状态。S20直接纠正。损失是step5/10训练恢复能力，不能用HF存在掩盖。
2. **Task39训练与导出对应的证据没有更新。** 原文“用户报告、对应待核”是合理旧边界；本轮已经有四rank3更新、48Episode、有限grad_norm和退出0，以及源码+日志解释最终save编号4。应更新为“训练已核验、导出完整字节验收PARTIAL”，既不继续停在全UNKNOWN，也不越级宣告全PASS。[本包metadata]
3. **任务完成状态的旧文字和编号混淆。** Issue44正文“Task43尚未报告”已被90dddff/后续评论替代；Task43是阶段报告完成但RCA未知。存储Task40（Issue40）与论文Task40（Issue42）不能只按Task号混用；Issue46不代表阿里项目主线。[S21、Issue43/44]

另需登记：Formal v1报告的100 total算术矛盾；M0实际为Task83 mergedSFT起点；旧v12初始化未证明；“1024-token Critic完整输出”等工程成功不证明语义信用正确。本次未借对齐任务扩展成新的算法审计。

- **状态：CONFIRMED（具体错误/过时/缺项），未发现原专用文档整体方向错误。证据类：R/H/S。置信度：HIGH。**
- **未解决项：** ChatGPT审阅这些修正后共同确认；不迎合也不为制造分歧而把谨慎的旧表述当错误。

## Q20. 哪些需要用户决定，哪些Codex能自主补齐？

- **用户/ChatGPT决定：** 接受或修订本基线；何时解除暂停；若原snapshot无法恢复是否调整获取路径或协议；是否允许新增模型/环境/Verifier/RCA实验；是否需要额外GPU/Claim/清理权限；论文工作流是否继续。没有默认批准新方法或下一轮训练。
- **Codex当前自主完成：** 修正文档普通路径/字段/计数错误；从固定Git与Issue索引来源；读指定历史小receipt并保留原始不确定性；校验文档链接/JSON/20题覆盖；在指定分支提交并在Issue44回帖。以上可连续完成，不逐项请示。
- **本次实际执行：** 已读47个固定Git来源路径、Issue39/43/44相关评论，并在指定服务器读回命名训练/构建metadata和资源；未读取大模型/SIF、隐藏答案/隔离资产，未启动任何实验，未消耗Claim，未修改状态文件或mentor容器。
- **状态：CONFIRMED。证据：S00、本轮用户指令、本包来源索引/采集脚本/metadata。置信度：HIGH。**
- **未解决项：** 完成本次发布后停止，由ChatGPT审查答复后共同决定。Issue44保持open，文档交付不宣布全项目完成。
- **修正：** 自主工程能力服务于当前授权终点；暂停后不能按旧任务惯性继续推进实验或论文。

## 本次交付与审阅门槛

必交两文档已提供；小型来源索引与只读服务器metadata补充来源。请审阅：20题是否逐一有答案/状态/证据/置信度/未知项；上述Task39训练证据提升与模型字节验收保留是否准确；Task41范围修正；Task43阶段交付与上游未知边界；暂停权限是否保持。

**提交Issue44回帖后暂停，不自动进入构建、评估、实验修复或论文分析。**
