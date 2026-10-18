# Task87 数据供给审计

日期：2026-10-18（服务器快照 2026-10-18 05:39 UTC）  
授权依据：GitHub Issue #2；本轮只读/CPU-only，不加载模型、不调用 GPU、不生成 rollout、不训练、不评估，不修改 Task86 资产。  
GitHub 基线：main `c4071aa808081a857a6b645006bb60e68add0d0e`；Issue #2 创建于 2026-10-18，晚于该 main 快照，是本轮补充授权。  
判定：**历史成功轨迹盘点 PASS；“≥100 条且覆盖 ≥30 个任务”的可用 SFT 数据集 BLOCKED；新任务身份池已找到，但现有 SIF 字节缺失，不能视为可运行。**

## 1. 结论先行

当前已通过 Task86 数据预检、可直接复用的规模仍是 **24 条 verifier-positive 轨迹 / 9 个任务 / 135 个 Action 样本**。另从五份历史 provenance 中找到 **127 条额外的正例候选**。五份合计为 151 条正例、10 个独立训练任务；按 task ID + 有序逐 turn action/observation token IDs 的精确序列哈希去重后，得到 130 个不同序列哈希。因而，原始轨迹数达到 100，不等于已得到 100 条可直接训练的数据，更不等于达到 30 个任务覆盖。

现有正例集中在 5 个既有 primary family。其任务覆盖仍是旧 Task86 十个训练任务；正例轨迹的重复采样和不同策略版本来源使其不适合作为“扩展到 30 个任务”的替代品。127 条额外正例尚未用 Task86 同一套 Action-target、模板、截断、tokenizer 和 hash 规则重新构建数据集，因此在本报告中记为 **CANDIDATE_PENDING_COMMON_SFT_PREFLIGHT**，不记作已认证 SFT 数据。

## 2. 证据来源与可复核计数

| 来源 | provenance SHA256 | 该来源在旧十个训练任务内的 reward=1 轨迹 | 独立任务数 | 原始 action-token 长度 min / median / max |
|---|---|---:|---:|---:|
| Task83 V2：`/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_run_v2/metrics/provenance.jsonl` | `2c8b1f89edaec6b4a8437261bd6f1dd8ef14c1586e617c05fd172d22b40e6b30` | 24 | 9 | 99 / 454 / 1,706 |
| Task83 run02 candidate：`/mnt/data/ywj/task83_grpo_kl_fix_candidate_20261016_run02_sourcegate/metrics/provenance.jsonl` | `dd12ce410e5182303398e9ae336071ff42674ffb1d89f92694373161abec7b20` | 25 | 9 | 99 / 604 / 4,735 |
| Task36：`/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z/train/metrics/provenance.jsonl` | `3a74c6db838e08b6c2d770b7a3554cfa81a1caa0c21ea89213dea55b9ea559ea` | 48 | 9 | 61 / 434 / 5,473 |
| Task53：`/mnt/data/ywj/formal_v23_task53_grpo_u10_20261011/train/metrics/provenance.jsonl` | `938c1f549b48656452cd1239a4dcf843daa2362584ab2a0da9313d01cd856438` | 1 | 1 | 570 / 570 / 570 |
| Task86 M3：`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/metrics/provenance.jsonl` | `84a846973b38ffd93d2325cafdf348491b67cc8ecbead9a9a2371e53fb28bb3c` | 53 | 9 | 61 / 321 / 2,068 |
| **合计** | — | **151** | **10 个任务并集** | **61 / 418 / 5,473；99,277 action tokens** |

以上是只读复核的历史记录；不意味着这些来源属于同一策略版本。Task36、Task83 两次 run、Task53 和 Task86 M3 的模型/训练阶段不同。151 个 rollout ID 均不重复；精确 action+observation 序列哈希为 130 个，存在 21 次额外重复。序列哈希只识别逐 token 完全相同的轨迹，不代表语义近重复已经全部排除。

历史正例并集按 Task36 冻结的 primary-family 标签分布如下：

| Primary family | 正例候选数 | 任务覆盖 |
|---|---:|---:|
| DATA_PROCESSING | 68 | 4 |
| SCRIPTING_AUTOMATION | 47 | 2 |
| TEXT_PROCESSING | 20 | 2 |
| DATABASE_OPERATIONS | 14 | 1 |
| ARCHIVE_COMPRESSION | 2 | 1 |

## 3. 已认证 SFT 数据与额外候选的边界

Task86 当前数据文件：

| 文件 | SHA256 | 说明 |
|---|---|---|
| `/mnt/data/ywj/task86_sft_grpo_20261018/data/task86_sft_data_manifest.json` | `9e1c44d6820ef2279496c43b767577b2be5ad95b2e6359e2a5d0e9a12b75e3ab` | `MODEL_FREE_SFT_DATA_PREFLIGHT_PASS`；24 条成功轨迹、9 个任务、135 个 Action 样本；truncation=false，model calls/model loads/optimizer/evaluation=0 |
| `/mnt/data/ywj/task86_sft_grpo_20261018/data/task86_sft_examples.jsonl` | `11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563` | 2,613,750 bytes；135 examples |
| Task86 M0/M2 evaluation manifest | `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` | 原 10 个留出任务、40 slots；按 Issue #2 已改作 DEV 回归参照，不再是 blind |
| Task86 split manifest | `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e` | 历史 train/eval split 身份 |

已认证 135 个样本的 sequence length 为 626 / 1,189 / 4,377（min/median/max）；每样本 Action token 数为 8 / 75 / 360，总计 14,424。SFT manifest 的来源预检记录了 117 个 Action body IDs 与 117 个 journal command turns 核验、140 个 raw turns、5 个 invalid turns 未监督、18 个 done turns 中 17 个 legacy span exact；这些历史计数必须保留，不能用汇总数抹掉边界。

额外 127 条候选正例在各自运行证据中均可找到 assistant transcript、terminal journal 和 reward=1 verifier receipt；但没有被纳入上述 135-example 文件，也没有证明与该文件完全相同的样本构造、EOS/Action span、tokenizer 版本和截断语义。必须另做一次统一的 model-free 数据审计，生成新 manifest 与逐样本 provenance 后，才能计入新 SFT 训练集。不要覆盖 Task86 文件。

## 4. 独立训练任务供给

服务器上有一份历史 clean-pool proposal：数据集 `obiwan96/endless-terminals`，revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`；ordered universe SHA256 `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc`；qualification runner source commit `99f4c74b75faacf21e53d3dc01df170902e924cb`。proposal 文件 SHA256：blind proposal `648ad93ead27bd846792441ca7c784faacb22e3a853d7aa1ac65df320a469c2a`，training proposal `24962d2f6a036d3acb88a37b7a9fa3cc867e8ff72ab8af0ec4c801f9dfe6932d`。

Qualification evidence 共 86 行：82 条 `RUNTIME_QUALIFIED`、3 条 task-specific runtime failure、1 条 external-verifier dependency blocker；model calls、Qwen screening、optimizer、critic、teacher、formal evaluation 均为 0。Training proposal 原含 96 个 task candidate，实际只尝试前 62 个，其中 58 个通过 model-free runtime qualification；其余未尝试，不能当作 PASS。对本次确定的 58 个任务，重算的 source tree hash 与逐任务 evidence 中冻结 SHA 全部一致；这些 task.toml 的广义 category 是 `programming`，proposal 中没有可供核验的细粒度 primary-family 标签，故不声称它们覆盖了 58 个不同任务族。

按已冻结 ordered_index 升序、只在 model-free runtime-qualified 行中分配：前 8 个作 DEV，接下来的 40 个作 TRAIN，最后 10 个作预留。该规则不读取 reward，也不根据任何模型表现挑任务。三组均与旧 Task36/Task86 的 20-task pool 不重叠；与新 blind primary/alternate 也不重叠。完整逐任务身份及 tree/SIF hash 在 `TASK87_HELDOUT_PLAN.md`。

**执行阻断：** 58 个训练候选和 24 个 blind 候选记录的历史 SIF SHA256 都存在，但在每条 evidence 记录所指向的 SIF 路径上，当前文件均不存在（0/58、0/24）。本轮没有扫描/删除/恢复其他路径资产，也没有重建镜像。源任务树与 hash 可复核，不等于可直接启动环境。按 Issue #2，本轮不得重新物化冻结镜像；后续必须由独立授权决定如何取得可执行环境，并用新的 runtime/SIF identity 封存。

`/mnt/data/ywj/rlsd_terminal_runtime08/venv` 中没有 `terminal-bench` Python module 或匹配 distribution。该事实只说明当前项目 venv 没装包，不证明服务器其他路径不可用；目前不能将 Terminal-Bench mini 记为已准备的 blind evaluator。外部 benchmark 的正式 repo/version/commit、subset、verifier 和污染边界仍需单独核验。

## 5. 工作量与最终判定

- 完成的只读盘点：5 份 canonical provenance、1 份 SFT manifest/135-example 文件、Task86 split/eval manifest、clean-pool proposal 与 86 行资格记录；只读访问服务器，文件未改。
- 新的成功轨迹/模型调用/rollout/optimizer update/critic/teacher/evaluation：**全部 0**。
- 现有轨迹的统一重处理：未执行；不得将候选 127 条自动写入新 SFT 文件。
- “≥100 条正例、≥30 个独立训练任务”：**BLOCKED / NOT MET**。正例候选数量够，但任务覆盖只有 10；已发现的 40 个可训练任务身份还没有任何新策略成功轨迹。
- 下一次数据供给建议：在获得新 GPU/data-collection 授权后，对冻结的 40 个 TRAIN task 等额采集；预注册最多 16 次 M0 rollout/task（640 个初始尝试），若仍未达到 ≥100 条成功且覆盖 ≥30 任务，再按预注册顺序启用 10 个 reserve、每个最多 8 次（总上限 720）。成功必须由独立 verifier 通过；若达到上限仍不满足目标，就停止并寻找新的合法任务池，不重复扩采旧十题。

## 6. 可复核的服务器证据路径

- Task86 SFT root：`/mnt/data/ywj/task86_sft_grpo_20261018`
- Task83 V2 provenance：`/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_run_v2/metrics/provenance.jsonl`
- Task83 run02 provenance：`/mnt/data/ywj/task83_grpo_kl_fix_candidate_20261016_run02_sourcegate/metrics/provenance.jsonl`
- Task36 provenance：`/mnt/data/ywj/formal_v23_task36_same_temperature_20261008T150239Z/train/metrics/provenance.jsonl`
- Task53 provenance：`/mnt/data/ywj/formal_v23_task53_grpo_u10_20261011/train/metrics/provenance.jsonl`
- Task86 M3 provenance：`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/metrics/provenance.jsonl`
- clean-pool qualification root：`/mnt/data/ywj/formal_v23_clean_pool_qualification_20260921`

本报告没有包含模型权重、SIF、完整轨迹、任务指令或 solution 内容。

## 7. Task86 M0→M2 的 11 个 lost-success slots（只读补充）

按冻结评估槽的复合键`(task_id, eval_seed, eval_slot)`配对，M0/M2各40条且键集合相同。11条M0成功、M2失败集中在3个task，而不是11个独立任务：`952b8148`有4槽（seed311/313×slot0/1），`3e3b1919`有4槽，`4b4baeb2`有3槽。此结果仍是本轮已观察DEV，不参与Task87训练或blind选择。

| 任务短ID | lost slots | M0→M2 turn范围 | Parser / timeout / runtime | 可见的动作级线索 | 证据边界 |
|---|---:|---|---|---|---|
| `952b8148` | 4 | M0 4 turns；M2 7 turns | 两侧这些槽均parser=0、timeout=0、runtime failure=0；终止均记为`environment_done` | journal保存的assistant动作显示两侧都从`yq`修改YAML开始；M0随后转为`apt`/`sed`路线，M2多次在`yq`与`sed`编辑间切换。M2动作链更长、重复编辑更多 | journal有命令和raw assistant文本，但没有命令stdout/stderr、逐轮observation或verifier receipt；不能确认最终文件内容及失败判据 |
| `3e3b1919` | 4 | M0 6 turns；M2 5 turns | M0每个lost槽在turn2有一次parser failure（4096-token输出）；M2这些槽parser=0；均无timeout/runtime failure，终止均为`environment_done` | 两侧都有rsync与文件大小/完成标记检查；日志显示M0有后续重试式复制，M2也有多轮同步/检查 | M2在消除parser failure后仍未通过verifier，因此parser错误不是这4个配对退化的充分解释；缺stdout/stderr、状态快照和receipt，不能判是复制目标、内容还是验收条件失败 |
| `4b4baeb2` | 3 | M0 4–8 turns；M2 4–5 turns | M0三槽中一槽有parser failure，M2三槽均无parser failure；均无timeout/runtime failure，终止均为`environment_done` | command journal围绕生成SSH key、设置权限并写审计信息；M2另有成功槽，因此该任务不是全局失效 | 缺少工具输出和verifier receipt，无法确认密钥文件、权限、日志内容是否满足测试 |

原始证据可恢复性：M0/M2的`trajectories.jsonl`各有40条canonical结果；`assistant_outputs.jsonl`对这11个槽分别能找到所有生成turn文本（M0合计57条、M2合计61条）；两侧各11/11个对应`terminal_env_journal.jsonl`存在，包含42/50条command事件。canonical记录提供turn级return code、invalid-action、timeout、finish reason、生成长度及最终reward标量，但journal字段没有stdout、stderr、observation或verifier receipt。故行为链可部分重建，最终失败机制仍为UNKNOWN。

一个较强但仍有限的观察是：M2全体评估parser failure从19降至5，然而成功率从20/40降至9/40；11个lost slots中M2全部没有parser failure。因而“格式解析改善即可解释整体成功率下降”不受这组记录支持。动作序列差异与任务状态转移/最终验证失败可能相关，但无工具输出与独立receipt，不能断定为根因。不要据这三类任务对模型能力或Task87新数据的优劣做筛选。
