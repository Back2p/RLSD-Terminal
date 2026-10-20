# Task106｜TRAIN-only 真实环境与交互证据最小验证

日期：2026-10-20
最终判定：**`BLOCKED / ONE_SHOT_CONSUMED`**

## 摘要

Task106 在固定 TRAIN10 中选择 `task_000000_1ae11682`（冻结顺序 2/10），通过了只读身份/资源预检及 pinned SkyRL 源码资格装配。随后唯一执行机会启动：pristine negative control 完成，真实 Verifier reward 为 0.0；执行器转入认证参考 positive control 时发生 `FileExistsError` 并退出。正控制没有完整 receipt 或结果文件，故真实动作反馈的端到端一致性仍未验证。one-shot claim 已消费，不重跑。

## 验收矩阵

| 要求 | 结果 |
|---|---|
| 冻结 TRAIN 任务及 SIF 身份 | PASS：任务、source tree、Verifier tree、SIF SHA/大小均匹配冻结记录 |
| 隔离装配 pinned SkyRL 与 Task104/105 补丁 | PASS：固定源码 SHA 与 Task106 commit 绑定；资格步骤未启动实例 |
| Pristine negative control | 局部 PASS：实际 reward 0.0；receipt 7 事件、链有效、完成事件有效 |
| 认证参考 positive control | BLOCKED：抛出 `FileExistsError`；无完整 receipt/结果 |
| stdout/stderr、返回码、observation 与下一请求完整闭环 | BLOCKED：负控制无工具命令；正控制没有可核验结果 |
| 两控制均符合任务契约 | FAIL/BLOCKED：仅负控制有结果 |
| 未运行模型/API/GPU/训练/DEV40 | PASS：真实模型加载 0、真实推理 0、API 0、GPU 0、更新 0、DEV40 0 |
| 现场与失败证据保留 | PASS：run root、claim、failure marker、私有运行副本及 receipt 均留在受控服务器 |

## 失败证据与边界

- 运行根：`/mnt/data/ywj/task106_real_train_env_smoke_20261020`
- 资格根：`/mnt/data/ywj/task106_real_train_env_smoke_20261020_qualification`
- claim：`TASK106_EXECUTION_CLAIM.json`，状态 `CONSUMED`；SHA256 `27748d01413a1334c00178ee072573e5279032adca25be3843d8a37c6da8ff19`
- failure marker：`TASK106_FAILURE.json`；类型 `FileExistsError`，失败时刻 `2026-10-20T14:42:12.557652Z`，SHA256 `ce65c12af8c3167a9a7a2d3509a53724555df8832549a6e2dbdcd23b43ab570d`
- 运行器有意没有把异常原文写入 marker；异常消息 SHA256 为 `ad82137b03712d0c7b900b494096dbc0c33eb01fa46e3c19564122e1f368faaa`。现有证据不足以确认 FileExistsError 的具体触发路径，根因标为 `UNKNOWN`，不猜测。
- `TASK106_SUMMARY.json` 不存在；因此没有两控制完整结果。
- 最终只读检查时，未发现 Task106 runner 进程或同任务名的活动 Apptainer instance。不得据此推断其他用户资源状态。
- 运行后 `/mnt/data/ywj` 可用空间约 730.073 GB，`MemAvailable` 约 490 GiB。没有清理或改变历史资产。

原始 episode receipt、参考操作原文和完整 stdout/stderr 保存在受控服务器，不上传 GitHub。报告只给出必要的非敏感计数与摘要哈希。

## CPU 与集成范围

固定 Python 3.12.14 下的 Task104/105 回归与 Task106 合成测试最终显示 `39 passed in 0.50s`；真实 pinned `agent_loop()` 在 CPU fake-inference 路径中可运行。源码资格步骤绑定到 pinned SkyRL `fc591709e31e215c0147db748cb03208bb1c9e8b`。这些证据不等于真实 Ray 子进程、生产 tokenizer、模型推理或训练验证。

## 对研究与后续工作的含义

本次只证明 pristine 环境的真实 verifier 负控制未被误判成功，并保存了一条完整的 generator completion receipt。核心正向验证没有完成，所以目前仍不能断言真实 TermiGen 多轮工具反馈已被记录器完整持久化，Task103 的总体实验准入仍维持 `BLOCKED`。

如需继续，必须由 Supervisor 单独决定是否给新的、独立身份绑定的环境资格任务授权；本次 claim 不可恢复、不可重试。本报告不授权训练、模型/API 调用或独立评估。
