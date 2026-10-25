# Task117 v11 显存诊断与运行身份准备复盘

- 日期：2026-10-25（Asia/Shanghai）
- 项目：RLSD-Terminal / Task117-Rebuild-C v10→v11
- 状态：CPU 与生产 startup-check 通过；GPU 未运行
- 故障层：运行可观测性与实验执行身份

## 结论

Supervisor 复审指出两个可在训练前修复的缺口：成功 Student chunk 没有阶段显存记录，且 v11 没有独立 launcher/config。v11 现在为每个真实或 dummy chunk 记录 forward 前、forward 后、backward 后和引用释放后的显存状态；独立配置绑定 v11 run ID、执行 commit 和配置 SHA。服务器生产 startup-check 返回 PASS，但 CUDA、Ray、模型加载均未发生，因此尚不能确认真实 OOM 已解决。

## 证据与修复

- v10 OOM 仍只保留为既有失败；其 rank 快照显示 Student peak allocated 17.613 GiB，日志还记录并发进程占用约 1.79 GiB。证据支持分块优化方向，但不证明单一根因。
- v11 每个 chunk 单独重置 CUDA peak 计数，保存阶段快照与 Turn/padding 信息；本批 summary 聚合各 chunk 的最大 allocated/reserved peak。失败事件仍带阶段、异常及释放后快照；日志写入错误不会覆盖原始训练异常。
- 新 launcher/config 由冻结 v9 config 派生，使用独立 run ID、runtime/IPC/TMP 路径和 source bindings。执行 commit `691253f93c84a144f4bb782d8389b7091f492aa3`，resolved config SHA `27a4036cb6f137a18028ae458c47614a107dec7f40b8bb994aaf4421bfbebd5e`。
- 服务器相关 CPU 回归 24 项通过。生产 startup-check 报告 `cuda_initialized=false`、`ray_initialized=false`、`model_loaded=false`、`trainer_instantiated=false`、`task86_production_process_configured=true`。
- v11 没有 Claim、RUN_STARTED、消费标记或训练进程；startup-check 只创建了 UID 1002、权限 0700 的独立空运行目录。

## 可迁移原则

1. 诊断不能只记录失败分支：成功分块也要能回答峰值在哪一块、forward/backward 哪一阶段出现。
2. 一次性训练前应有独立运行身份、resolved config 和真实生产入口检查；不要借用旧 run 的目录或命令。
3. CPU/Gloo 等价性和 Trainer startup-check 只验证各自边界；不能替代 FSDP/NCCL、CUDA 显存或真实 optimizer 证据。

## 面试表达

**30 秒版：** 大模型训练一次在 Student backward OOM，复核发现失败日志有整体峰值，但没有成功 chunk 的阶段记录；同时新版本缺少独立运行配置。我把 Student 按原始 TurnRecord 分块，保持 token-mean loss 与 KL 的数学归一化，补上每块阶段显存事件，并建立独立 launcher/config。CPU 等价和服务器 production startup-check 通过，但我明确把 FSDP/NCCL 和真实 GPU 结果留作未验证。

**STAR 提纲：** Situation：v10 在 backward OOM，one-shot 已消费。Task：不改训练方法，修正可观测性并为新 run 建立独立启动路径。Action：增加逐 chunk 成功/失败阶段日志、独立 v11 config/manifest/launcher，并在生产 Python/cwd/PYTHONPATH 下执行启动检查。Result：24 项 CPU 回归通过，真实 Trainer startup-check PASS，且 CUDA/Ray/模型均未初始化。Reflection：先冻结身份并把确定性错误留在启动前；同时不把启动成功或 CPU 等价误报为 GPU 更新成功。
