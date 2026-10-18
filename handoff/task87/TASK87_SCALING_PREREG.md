# Task87 扩量实验预注册草案

日期：2026-10-18。本文是 Task87 已授权的 CPU-only 预注册材料，**不是 GPU 运行授权**。所有模型、SFT/GRPO、rollout、optimizer 和评估预算均须由后续独立 authorization 绑定；当前不得执行。

## 1. 研究问题与结论边界

Task86 的真实结果是 M0=20/40（50.0%）、M2=9/40（22.5%）、M3=M2+5-update GRPO=24/40（60.0%）。M2−M0 为 −27.5 pp；M3−M0 为 +10 pp。Task86 是单 seed、池内留出；Issue #2 已裁定原 10 个留出任务/40 slots 从现在起属于已观察 DEV，不得作为新最终 blind。**80% 是下一阶段目标，不是预期保证，也不是实验停止后可挑模型的理由。**

需要区分的解释：

1. 成功轨迹 SFT 是否改善 M0；
2. 数据量/任务覆盖扩大后，SFT 是否比当前 24 条/9 任务的配置更稳定；
3. M0 上的 GRPO 是否随着 5→20 updates 改善；
4. 同一 GRPO 预算下，SFT 初始化是否相对 M0 初始化提供增量价值。

当前“过拟合到少数成功任务”只是待检验假设；Task86 的 SFT 退化也不能单凭 24 条数据就归因于过拟合。

## 2. 预冻结数据与任务

- 数据生成的固定策略：Task86 当前 M0 的精确权重与 tokenizer identity；其完整 SHA、配置及代码必须在后续 authorization 前从已封存模型工件复核并写入 manifest。未完成此绑定不得启动。
- 初始采集训练任务：`TASK87_HELDOUT_PLAN.md` 中 40 个 TRAIN identities。每任务最多 16 个 M0 rollout，全部 task×slot 按冻结次序执行；固定 seed 由 `SHA256("task87-data-v1|task_id|slot") mod (2^31-1)` 确定。最多 640 个初始采集 rollout。
- 若初始 40 个任务完成全部 16 slots 后，verified positive <100 或覆盖 <30 个训练任务，按同一固定顺序启用 10 个 reserve，每个最多 8 个额外 rollout；总采集上限 720。只有独立 verifier=PASS 的轨迹进入正例候选。达到上限仍未同时满足 ≥100 positives 与 ≥30 tasks，就停止并判定数据供给不足；不得延长旧十题或继续选择“容易成功”的任务。
- Task87 58 个 candidate source trees 的细粒度 primary-family 未在 proposal 中提供；本次分配按预先生成的 ordered_index 和 runtime qualification 状态，不据此声称 family-balanced。未来若补 family 分层，只能使用独立任务元数据，并在模型采集前版本化冻结。
- SFT 数据集的构建必须执行 Task86 同一目标规则：parser-valid terminal command/done Action only；prompt、think、observation、invalid turns 不作为 label；独立保留原始 action span、token IDs、mask、truncation、任务/rollout/turn identity、verifier receipt。不同来源轨迹不能只按 reward 合并，必须统一过 model-free preflight。
- 训练集与 DEV/blind 按 `TASK87_HELDOUT_PLAN.md` 中任务 ID 完全互斥。当前 Task86 的 24/9 数据可以作为历史小数据点；若构建严格嵌套的 24→100 dose-response，应优先从同一轮 M0 collection 生成 D24 与 D100，避免“数据量”同时被不同 teacher/checkpoint 来源混杂。D24 定义为按冻结 task_order、slot 顺序遇到的前 24 条 verified positive；D100 定义为同一有序记录的嵌套前缀，继续直到正例数 ≥100 且覆盖 ≥30 tasks。

## 3. 模型条件与主要比较

所有模型均从相同 M0 identity 出发；训练算法、tokenizer/template、prompt、optimizer、sampling、verifier、环境和 checkpoint 规则在新的运行配置中逐项 hash 冻结。本预注册不填入没有从权威配置重新读取的学习率或其他科学参数。

| 条件 | 定义 | 主要比较 |
|---|---|---|
| C0 | M0，无新增训练 | 基线 |
| C1-U5 / C1-U20 | M0→GRPO，单次 fresh 20-update run；保存并评估预先规定的 U5 与 U20 快照 | C0→C1；U5→U20 更新预算效应 |
| C2-D24 | M0→SFT，嵌套 D24，1 epoch | C0→小数据 SFT |
| C2-D100 | M0→SFT，嵌套 D100，1 epoch 为主；允许在同一固定 run 保存 E1/E2，E2 只按 DEV 规则评估 | D24→D100；E1→E2 只作预注册次级比较 |
| C3-U5 / C3-U20 | 从预选 C2-D100 SFT checkpoint 接续 GRPO 20 updates，保存 U5/U20 快照 | C2-D100→C3；同 GRPO 预算下 C1 vs C3 |

U5 是 20-update run 的嵌套中间 checkpoint，不是独立 seed 的 5-update 重跑；报告时明确这个限制。每次 GRPO update 固定 4 tasks × 4 fresh rollouts，H8；U5 最多 80 条，U20 最多 320 条。两个 GRPO 起点各跑一个 20-update run，总上限 40 optimizer updates / 640 training rollouts。不得依据训练 reward 曲线临时加训到 40 updates；40-update 需要另行预注册与授权。

SFT 以 D24、D100 各一次 1-epoch run 为主。D100 的 E2 仅作为预先规定的次级候选；若授权包含 E2，则必须先按 DEV 选 checkpoint，不能根据最终 blind 结果回选。SFT 真实 optimizer-step 数由冻结 tokenizer 后的 action-example 数和训练配置计算，不能将 24 条 rollout 当成 24 个 optimizer steps。Task86 仅作量级参考：135 examples、global batch 8、17 updates；在类似每正例 5.625 Action examples 的假设下，100 条约 563 examples、约 71 updates/epoch，但这只是估算，不是本实验预期值。

## 4. DEV、final blind 与统计

- DEV：冻结的 8 个 DEV tasks，每任务 4 个 slot，共 32 trajectories/model/checkpoint。配对条件共享同一 task/slot seeds。
- 最终 blind：冻结的 16 个 primary tasks，每任务 4 个 slot，共 64 trajectories/model。相同 64 个 task/seed slots 用于所有正式条件，最终 model/checkpoint 必须先由 DEV 规则选定，blind 只运行一次，不回流训练、不再换 checkpoint。
- Eval slot seeds 固定为 `[311, 313, 317, 331]`，对所有模型条件共享；若 verifier/runtime 在训练前发现某任务不可执行，只能在任何模型训练开始前按预先冻结的备用规则重建 manifest 并更新 SHA。训练开始后不得换题、补槽或换 seed。
- 主要 outcome：每个任务 4 slots 的 verifier success 比例，再对 16 个任务等权平均；因每题 slot 数相同，该值也等于整体 x/64。80% 对应至少 52/64，但目标不保证结果。
- 次级指标：task-level paired delta、parser/invalid-action、timeout/runtime failure、turn 数、generation requests、输出长度、verifier receipt。parser/runtime/timeout 不可静默删样本；每个槽位都保留 denominator 和 failure taxonomy。
- DEV 预注册选择：先最大化 task-macro success；并列时选更少 optimizer updates；再次并列选较少 SFT epoch。训练曲线 reward 不参与 checkpoint selection。最终 blind 不用于调参或选择。
- 单 seed、16 个 blind task 只能报告 preliminary/task-pool result；按 task 聚类的 bootstrap interval 和逐任务结果用于描述不确定性，不做跨任务独立性假设，不声称外部泛化或统计显著。
- Task86 原 40 slots 可作历史 DEV regression appendix，不与新 blind 合并，不作为新主结论。

## 5. 预算估算（未来授权上限，不是当前许可）

| 阶段 | 计划规模上限 | 说明 |
|---|---:|---|
| M0 成功轨迹采集 | 640 初始；最多加 80 reserve，合计 720 | rollout 上限；每条实际 generation-request/token 消耗须由 runner 单独设硬 cap |
| GRPO | 2 个 20-update arms；共 40 updates / 640 train rollouts | U5 快照不增加训练 rollout |
| DEV | 8 个候选 checkpoint × 32 slots，最多 256 eval trajectories | 其中含 U5/U20、E1/E2 的预注册比较 |
| Final blind | 5 个最终条件 × 64 slots，最多 320 trajectories | 对应 C0、所选 C1、C2-D24、所选 C2-D100、所选 C3；如要把 U5 和 U20 都纳入正式 blind，需在新 authorization 明确扩为最多 7×64=448 |
| SFT | D24、D100 各 1 epoch；D100 可选 E2 | 更新数随实际有效 Action examples 变化；训练前应由 exact dataset/config 确算 |

按主表，上限约为 720 data-collection + 640 GRPO + 256 DEV + 320 blind = **1,936 trajectories**；不含额外失败重试（当前方案不允许未授权重试）。Qwen3-8B 实际峰值显存、vLLM/Ray 并发、checkpoint 临时空间、日志增量、SIF 重新取得方式目前没有一份 Task87 专属实测预算；需随下一份授权重新核查，不能据当前 879.8 GB free snapshot 推断可运行。

## 6. 预先停止与解释规则

1. 现有 model-free qualification 发现 verifier dependency blocker；若新 task 的 source/verifier/SIF identity 不齐、hash 不符，停止该阶段，不能临时换任务。
2. 数据采集到 720 条仍未达 ≥100 successes 且 ≥30 tasks，判定 supply gate FAIL/BLOCKED，不启动 SFT。
3. SFT 数据 target、prompt/template、Action mask 或 checkpoint identity 不一致，保留现场，不训练 GRPO。
4. 任一 GRPO arm 出现 optimizer/runtime hard failure，保留证据，不自动重试或用其他 arm 的轨迹补齐。
5. 不论是否达到 80%，都按冻结清单报告完整结果；不改变 threshold、seed、任务集或分母。

**授权状态：** 本预注册和 80%目标均不产生任何 model-call/GPU authorization。当前累计新增 model/generation/optimizer/critic/teacher/blind/formal-evaluation 计数均为 **0**。
