# N20 五条件 endpoint 结果封存与周计划 TASK01 收口

日期：2026-09-28。服务器：`lh4090-node031`。状态：五条件历史结果已完成核数并由本文件所在 Git 提交封存；这不是本次新启动的实验。

## Canonical endpoint

| 条件 | 训练 updates / reward rollouts | endpoint rows | success | generation requests |
|---|---:|---:|---:|---:|
| BASE / pristine Qwen3-8B | 0 / 0 | 40/40 | 22/40 = 55.0% | 270 |
| GRPO | 5 / 80 | 40/40 | 25/40 = 62.5% | 243 |
| HINDSIGHT | 5 / 80 | 40/40 | 24/40 = 60.0% | 279 |
| HINDSIGHT_RLSD | 5 / 80 | 40/40 | 12/40 = 30.0% | 244 |
| PURE_RLSD | 5 / 80 | 40/40 | 24/40 = 60.0% | 262 |

总计 200 条 endpoint rows。五份 ledger 各 40 行，40 个 `(task_id, eval_seed, eval_slot)` key 在所有条件完全相同；逐 key 的 SIF/source-tree/student-prompt SHA256 在条件间一致性检查 mismatch=0。endpoint manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`；训练 Parquet SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`。完整 200 行不含 assistant 原文的结果记录见 evidence JSON。

所有 endpoint eval 的 optimizer/critic/teacher=0、blind=0、Terminal-Bench=0、runtime failure=0、timeout=0。parser_failure_count 保持原 summary 事件字段口径，不能解释成失败 trajectory 数。训练四个方法各是 5 次实际 optimizer update / 80 个 reward rollout；请求数独立统计：GRPO 528、HINDSIGHT 540、HINDSIGHT_RLSD 525、PURE_RLSD 502。训练成功 run 的 checkpoint 路径和 checkpoint-tree digest 在 result index 中；目录名 `global_step_6` 不代表 6 次 optimizer update。

## 描述性比较与边界

同一行对比 BASE：GRPO 8胜/5负/27平，HINDSIGHT 8/6/26，HINDSIGHT_RLSD 2/12/26，PURE_RLSD 8/6/26。每个 task 有两个 slot，因此必须按 task 聚类解读，不是 40 个独立任务，也不是显著性检验。BASE→GRPO 是 +3/40（+7.5pp）；HIRLSD→BASE 是 −10/40（−25pp）。

这组结果只允许称为**single-seed、N20、in-pool preliminary endpoint**。不是 held-out/generalization、blind、Terminal-Bench 或统计显著结果。Batch-3 deferred。旧 gate/失败 attempts 保留为工程证据，不并入这些五个 final endpoint。

## 已发现的可比性限制

- 实际训练脚本哈希和路径列在 `n20_hash_manifest.json`。GRPO/HIRLSD 运行脚本 SHA 为 `001068…37915`，使用 `n20_termigen_adapter:N20TermiGenSkyRLEnv`；该 wrapper 显式设置 `max_output_chars=20000`。HINDSIGHT/PURE 使用 gatefix SHA `b795…78ea`，入口为 native `terminal_rlsd.termigen_skyrl_env:TermiGenSkyRLEnv`。native 默认输出上限为 16000。因此旧训练间的环境观察容量不完全相同。
- Endpoint evaluator 都走 N20 adapter 20,000 字符上限，但 BASE+GRPO evaluator 用 Python 3.10.12，HINDSIGHT/HINDSIGHT_RLSD/PURE 用 Python 3.12.14。SkyRL 源 commit 相同（`fc591709e31e215c0147db748cb03208bb1c9e8b`）不等于完整运行时相同。
- 代码差异中，b795 文件与当前 main 同名训练脚本除文件尾空白外语义一致；001068 入口差异和 gate/instrumentation 版本均留档。没有在此将所有历史臂认证成严格同 runtime。

故这些历史数值不被覆盖，但后续对照必须从 pristine Qwen3-8B 使用冻结的**单一环境入口、相同 output cap、Python/依赖、固定 Parquet/SIF/verifier**开始。若 endpoint runtime 相对旧 BASE 改变，必须预注册并执行新的 40 条 BASE bridge；旧 22/40 仅作为旧 runtime 结果保留。

## 哈希和回放

- Survivor manifest 原始 SHA256 `6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea`，canonical SHA256 `0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f`；GitHub 现存 blob `cb57cbb71f2720fa82a7f8ba8751c5f7fe74887f`。
- Eval manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`；GitHub 现存 blob `494e78a0bebec45435d37c0471c4252cd8511bd2`。
- Train Parquet SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`，大小 95,830 bytes。
- 五个 summary 与五个 trajectories 文件逐个通过 SSH 对服务器原件重算 SHA256，见 hash manifest。四臂的 accounting/provenance SHA、训练脚本 SHA、resolved config SHA、model config、导出目录 tree digest 也都在索引/哈希文件。
- 本次没有逐 shard 重哈希 Qwen3-8B 源模型或 4 个已导出 checkpoint 的所有 safetensors；保留在服务器，未上传大权重。记录中的 checkpoint-tree hash是已有 provenance 字段，不声称本次逐 shard fresh hash。
- 学生输入中不引入 solve.sh/teacher guideline；seal JSON 不含 assistant raw response。

## 本周执行状态与下一步

本提交解决 TASK01 的旧结果对账/证据封存，不代表后续任务已执行。下一步是 TASK02：CPU-only 重建历史耗时与训练/runtime代码路径；冻结一套统一环境、复核 LR scheduler/optimizer-step 语义，再按任务包预算做 Full-FT 和原生 LoRA 小规模 profile。**在 exact runtime、配置、预期最大磁盘占用和采样顺序写入新 run manifest 并反向核验前，不启动 GPU profile。**之后才按预注册顺序进行 GRPO 长度与 LR 对照。本周总 GPU 墙钟硬上限 120h + 24h工程余量；不得清理旧资产。
