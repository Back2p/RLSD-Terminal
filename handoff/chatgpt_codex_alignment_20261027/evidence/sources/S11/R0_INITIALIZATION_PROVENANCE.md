# R0 初始化身份溯源

## 裁定

**R0 身份等级：B（来源可追溯，实际载入副本的字节级身份未证实）。**
**R0 是否是历史扩展 SFT 的同一权重：`UNPROVEN`。**
**能否把 Step3 28/40 归因于 Hindsight+RLSD：不能。**

## 来源链

| 阶段 | 可核实事实 | 身份结论 |
|---|---|---|
| M0 输入 | Task117 merge receipt 记录 M0 路径 `/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17`、tree SHA256 `54d03d…e43db`，M0 receipt SHA256 `14760d…601402`。 | 输入来源有收据与 tree hash；名称 M0 不代表原始 Base。 |
| Task115 adapter | 路径 `/mnt/data/ywj/task115_sft_only_20261021/attempt_01/run/adapter`，tree SHA256 `7588c5…0733b`，adapter weights SHA256 `aa3973…678c6`。Task115 是 `FAILED / ONE_SHOT_CONSUMED`，原始成功 completion receipt 缺失；Task116 只裁定 artifact candidate verified。 | 可以证明使用了一个已保存 adapter 候选；不能把 Task115 表述成成功完成的标准 SFT 训练。 |
| Task117 后处理输出 | Task117 merge receipt 记录 CPU merge、source commit `57738d48…a91b6`、runner SHA `a59b46…810ed`；merge 输出原目录为 `/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE`。14 文件 tree SHA `56cf8b…075e`，4 个 safetensors 分片、399 个 BF16 tensor、8,190,735,360 个元素；receipt 明确 0 次训练更新、0 次评估、0 次前向/生成。 | 这是**历史 Task117 merge artifact** 的 A 级内容身份，不是 v12 实际载入重建副本的 hash。 |
| v12 重建 R0 | v12 resolved config 的 model path 为 `/dev/shm/rlsd_task117_rebuild`，identity schema 为 `task117_cpu_rebuild_metadata_v1`；重建脚本 SHA `721de4…d2bec`；元数据 `byte_identical_to_historical_task117 = NOT_CLAIMED`、`tree_sha256 = null`。v12 启动日志记录同一路径作为模型加载路径，配置与 manifest 均绑定 commit `bfd37407…6e357`。 | 生产入口配置和模型加载路径可追溯；没有 v12 开始时的 R0 完整 tree hash，不能证明运行时副本与历史 Task117 merge artifact 字节相同，也不能证明等于历史扩展 SFT 70% 模型。 |
| R0 当前可用性 | Task35 的一次只读服务器元数据盘点（2026-10-26 03:26:07 UTC）观察到该 `/dev/shm` 目录存在，属主 `ywj`、mode 700、14 文件、16,397,433,728 bytes；4 个权重分片和配置/tokenizer/index 文件存在，`/dev/shm` 当时剩余 253,991,550,976 bytes。该盘点仅读目录元数据，没有重新哈希权重。后续 live refresh 的 SSH 连接被远端关闭，故不能确认当前仍存在。 | **曾在盘点时存在，当前状态 UNKNOWN；易失 tmpfs，不是可依赖的长期保存。** 盘点不是运行时内容身份。 |
| Step3 global_step_3 | 导出后的 Step3 权重 SHA256 `2f4e6e…c88a8`；CPU HF 导出及加载验证报告 399/399 张量成功。 | 这是 C3 三次更新后的模型身份，不是 R0。 |

## 历史 70% 的身份关系

Step3 R4 在固定 Task86 DEV40 得到 28/40；历史扩展 SFT 的公开记录同为 28/40，旧 M3 为 24/40。相同分数不是相同模型的证据。R4 报告明确保留 `INIT_IDENTITY_UNPROVEN`；Task158 复核也说明 Task115 无成功 SFT completion receipt、Task116/117 验证的是候选 artifact 与合并，不是完整 SFT 训练成功。R4 是被重复观察的开发集，并有 18 次 4096-token length/parser failure，不是盲测。

因此当前结论只能写成：**Step3 模型在已反复使用的 DEV40 上取得 28/40；历史扩展 SFT 也有 28/40 的历史报告。两者初始化字节身份未证实，不能把差值解释为提升或无提升，更不能作 Hindsight+RLSD 的因果结论。**

## R0 是否可独立评估？

- **技术上曾可加载**：v12 使用该路径完成了 Student/vLLM 初始化和真实训练；但当前路径只确认过某时点存在，后续状态未知。
- **作为本任务操作**：Issue #35 明确不授权 GPU、推理、DEV40 或新 Claim；本轮没有评估 R0。
- **作为 C3 因果基线**：目前不合格。最低缺口是 v12 开始训练时实际 R0 的内容寻址身份（逐文件 tree hash 或等价的不可变 snapshot manifest），以及将该身份和同一初始化的历史 70% SFT/Step3 训练记录绑定的证据。

现有 M0+adapter+merge recipe 提供可追溯的重建路线，但重建一个同名模型不能自动证明它与 v12 当时载入的文件逐字节相同。若 `/dev/shm` 副本仍在，应先将其通过受控的内容寻址快照固定，并记录从原 R0 到快照的证据；若已丢失，则不能把后来重建的 R0冒称为旧 C3 的起点。

## 关键源证据

- `evidence/raw/TASK117_MERGE_RECEIPT.json` SHA256 `09d53f…9bb3a`：M0、adapter、历史 Task117 merge 输出与操作计数。
- `evidence/raw/TASK117_REBUILD_C_HIERARCHICAL_SEED17_RESOLVED_V12.json` SHA256 `061214…b0a5b`：实际 run ID、执行 commit、模型路径与身份字段、schedule/data、训练参数。
- `evidence/raw/TASK117_REBUILD_C_V12_CONFIG_MANIFEST.json` SHA256 `cc7dc4…24d10`：配置和生产源文件 SHA 清单。
- `evidence/raw/TASK117_V12_GPU_TRAINING_CLAIM.json` SHA256 `60e05d…b1adb`：run/commit/config/manifest 绑定与 one-shot 消费状态。
- v12 trainer log SHA256 `311d38…11e29`，物理 LF 行 1 记录上下文预算，845–872 行记录 vLLM worker 开始从 `/dev/shm/rlsd_task117_rebuild` 加载，2708–2715 行记录 global_step_3 checkpoint；完整日志未复制到 handoff，避免带入无关进程信息。精确源路径见 `derived/trainer_metrics_extract.json`。
