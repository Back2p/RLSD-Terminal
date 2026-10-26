# Task35 证据覆盖、引用与 UNKNOWN 边界

## 状态定义

- `OBSERVED`：在收据、manifest、原始 JSON/JSONL 或训练日志中有直接字段/记录。
- `INFERRED`：根据已观察到的字段/代码关系推导，并保留可替代解释。
- `UNAVAILABLE / NOT_OBSERVABLE`：本次可读资产没有该字段；没有以相似任务或模型输出代替。

## 覆盖矩阵

| 工作包/问题 | 状态 | 证据与定位 | 限制 |
|---|---|---|---|
| M0 + adapter 到 Task117 posthoc merge 的来源 | OBSERVED | `evidence/raw/TASK117_MERGE_RECEIPT.json`；M0/adapter/tree/runner/source commit 字段；对应文件 SHA 列 `EVIDENCE_INDEX.md` | Task115 原成功 receipt 缺失，不能称为完整成功 SFT。 |
| v12 使用的配置、代码、数据、schedule、run ID | OBSERVED | v12 resolved config + manifest + Claim；manifest 执行 commit `bfd3740…`；训练 parquet SHA `5db4ee…7f5c`；schedule SHA `85567d…5e94` | 这些能追溯路径/配置，不等于运行时权重内容 hash。 |
| v12 运行时模型路径 | OBSERVED | trainer log SHA `311d38…11e29`，LF 行 845–872 记录 worker 从 `/dev/shm/rlsd_task117_rebuild` 开始加载；配置同路径 | 只证明加载路径，不证明当时目录内容逐字节身份。 |
| v12 R0 副本完整 tree hash | UNAVAILABLE | config `model_identity.tree_sha256 = null`，`byte_identical_to_historical_task117 = NOT_CLAIMED` | 不得把旧 Task117 的 56cf… hash 借给 tmpfs 重建副本。 |
| `/dev/shm` 当前仍在与否 | UNAVAILABLE（当前）/ OBSERVED（2026-10-26 03:26Z 盘点时） | Task35 只读目录元数据盘点记录：14 files/16,397,433,728 bytes；未读取权重。后续 live refresh SSH connection closed。 | tmpfs 易失；既无结构化原始命令输出，也没有当前实时确认。 |
| C3 optimizer updates 1–3 | OBSERVED | provenance JSONL 3 records；trainer log lines 916/1752/2660 一次更新日志；update summary lines 978/1844/2783 | 只证实三个更新，不是完整 5-step run。 |
| U1–U3 Episode rewards、task groups、turn/action token counts | OBSERVED | `evidence/raw/v12_provenance.jsonl` 三行；派生表 `derived/C3_UPDATE_GROUP_METRICS.csv` | 训练 batch 指标不是 held-out evaluation。 |
| Critic raw responses 和有效数值 | OBSERVED | `v12_critic_response_diagnostics.jsonl` 64 行；SHA、stop、parse、turn credits；`v12_critic_events.jsonl` 22 start +22 complete batch events | 输出没有 rationale；有效 JSON 不等于语义正确。 |
| U4 all-zero batch、无第 4 optimizer | OBSERVED（reward 为 aggregate） | trainer log LF line 3501/3636 avg_raw_rewards 0.0 over 16；3540–3541 / 3676 ValueError；credit diagnostic JSONL 第 4 行 | row-level 16 reward vector未保存；表中不伪造。 |
| Hindsight 公式和实际配置 | OBSERVED + checked | resolved config (`critic_beta=.5`, `critic_criticality_clip=1`)、trainer源码 SHA `e99c…7d01` lines 2145–2163；CPU analyzer validates `A_turn=A_episode*(1+beta*z)` | 因果语义需动作文本/ground truth，当前不可判断。 |
| Critic uncertainty 是否调节 A | OBSERVED | production formula在 source lines 2145–2163只用 score/z，未引用 uncertainty；analyzer summary marks false | 有记录但未利用。 |
| Critic prompt逐条截断率 | NOT_OBSERVABLE | prompt builder source SHA `e99c…7d01`, lines 1317–1348 has char caps; diagnostic JSON lacks prompt/input text and per-item truncation flags | 只能报告 cap，不能报告本批实际被截断多少条。 |
| RLSD effective delta/weight aggregate | OBSERVED | trainer log SHA and metric blocks lines 916/1752/2660; config lambda `.5`, clip `.2`; code SHA `f2d2…d3ca`, `src/terminal_rlsd/advantages.py` lines 55–98 | no per-token arrays. U2 ratio vs provenance nonzero-A token share not reconcilable from saved aggregation details. |
| token类别（命令/语法/标签）分布 | NOT_SAVED | turn evidence只含 Action-token count/hash | 不能编造实际改变的 shell token。 |
| Teacher forward实际调用精确次数 | NOT_SAVED | Trainer log has per-update `teacher_forward_time` and RLSD metrics; provenance carries turn counts but no hook call count | Turn count不能直接冒充 forward call count（包含分布式/分块/dummy差异）。 |
| R4 Step3 DEV40 score | OBSERVED | `docs/TASK117_V12_STEP3_DEV40_R4_RESULT.md` lines 7, 22, 24–33 | 已重复观察的DEV开发集；18 length/parser failures；不得作盲测或因果。 |
| 历史扩展 SFT / M3 与 Step3 同初始化 | UNPROVEN | R4 report lines 28–33；Task158 report lines 19–31 | 28/40同分不是相同字节证据。 |
| 未参与调参的新 held-out task pool | NOT_VERIFIED | Task35审计没有新的数据访问/任务生成授权 | 评估池没有确认前，性能对照不应进入GPU阶段。 |

## 公式负控与 CPU 检查

只读 analyzer 读取原始快照，校验 run ID/commit/config、Critic raw-response SHA、每个 rollout/Turn 数、采样 Action token SHA 和 token count，并检查 Turn advantage 与冻结公式一致。4/4 CPU tests 通过：真实统计、Action-token SHA 破坏负控、Critic response hash 破坏负控、Turn-formula 破坏负控。测试不运行模型、GPU、Ray、Verifier或环境。

原始完整 trainer log没有复制进 handoff；派生 `trainer_metrics_extract.json` 保留原始日志路径/SHA、重要行的实际 metric block和 U4 行。其他原始证据快照位于 `evidence/raw/`，其 SHA256 在 `EVIDENCE_INDEX.md`。
