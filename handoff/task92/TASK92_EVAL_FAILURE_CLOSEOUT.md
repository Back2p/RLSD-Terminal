# Task92 固定 DEV 评估启动失败封存

日期：2026-10-19（Asia/Shanghai）  
判定：`ENGINEERING BLOCK / ONE-SHOT CONSUMED / NO EVALUATION RESULT`

## 结论

Task92 的 CPU 插值、候选结构加载及评估前资源门已通过。唯一一次 GPU 评估启动在调用冻结 N20 evaluator 的前置检查处失败。Task92 适配器按 Issue #7 使用 64 GiB 磁盘 guard，但被调用的冻结 evaluator 仍执行 1.1 TB guard；服务器当时可用空间低于后者，因此 evaluator fail-closed。

这是工程兼容阻断，不是插值模型的能力负结果。Task92 没有得到 endpoint 数字；不得记作 `0/40`，也不得与 M0/M3 做能力比较。

## 运行证据

- Host：`lh4090-node031`。
- Task92 claim 创建时间：`2026-10-19 05:02:12.973 UTC`（`13:02:12.973 Asia/Shanghai`）。
- Claim SHA256：`cb7c6657ba97dea4f12c5ecaae861e71efd9d29adb2ea912c8f5904796795e0e`。
- Claim 状态：`TASK92_EVAL_CLAIM_CONSUMED_NO_RETRY_OR_RESUME`；`no_retry_or_resume=true`；目标 40 条、请求上限 320。
- Claim 记载 optimizer updates、critic calls、teacher forwards 均为 0。
- `TASK92_RESOURCE_BEFORE_CLAIM.json` SHA256：`2de9728d04c3db6fca307cb9f49ff8eb1352b482d42a8da8fcf9c8cad15ea554`。
- 该快照：可用磁盘 `780,532,981,760` bytes；Task92 guard `68,719,476,736` bytes；reservation `137,438,953,472` bytes；扣除 reservation 后 projected `643,094,028,288` bytes。Task92 自身资源门通过。
- 冻结 evaluator `n20_hindsight_rlsd_final_checkpoint_eval_20260928.py::run_base()` 随后比较记录及实时 `free_bytes` 与 `DISK_GUARD_BYTES`。它仍要求 1.1 TB，并在创建运行目录、写入 `RUN_STARTED`、加载模型及发出生成请求之前抛出：`N20 preflight or current disk space is below the frozen 1.1 TB guard`。
- Task92 run root 不存在；`RUN_STARTED` 不存在；没有 summary 或 trajectory 输出。因错误发生在模型初始化/生成路径之前，实际 generation requests 与 completed trajectories 均为 0。
- 失败后只读快照：8 张 GPU 均为 `0 MiB`，compute PID 为空；GPU 7 曾显示 2% 利用率但无显存/PID。Docker 容器未进入、停止或修改。

## one-shot 与科学边界

Claim 已落盘，故这次 Task92 评估机会已经消耗。未修改 guard、代码、资源或候选模型，也未再次启动。不得 resume、重试或复用该 claim。任何后续评估都需要一项新的独立授权。

插值候选及其 CPU 验收证据保持不变。Task92 结果为 `NOT EVALUATED`，不是 `0/40`；M3 的 `24/40` 仍是当前已完成的最佳结果，但 Task92 没有提供新的能力证据。
