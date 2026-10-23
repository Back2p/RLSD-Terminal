# Task153｜真实 CPU Docker Verifier 闭环

执行代码冻结提交：`c4854ab7ce5167f08510d0bc94c97671fff9443e`。

## 结论

状态：`PRECLAIM_BLOCKED / REMOTE_EXECUTION_CONTEXT_UNAVAILABLE`。当前会话无法访问授权服务器上的 Docker daemon 或 `/mnt/data/ywj`，因此没有启动 Task153 容器，也没有创建 `RUN_STARTED`。Task153 的服务器 one-shot 尚未消耗。

本地完成了 Task153 独立执行入口、Docker 命名空间隔离、pytest 元数据探针、真实执行回执 schema 和 CPU 合同回归；这些是工程准备，不是 Docker 端到端证据。

## 已完成的本地工程工作

- Task153 使用固定的新运行身份 `task153-canary-001`、独立容器标签和独立运行根目录；不会调用 Task152 `run-001` 至 `run-003` 的 runner，也不会放宽 Task152 的旧运行限制。
- Task152 Docker adapter 保持默认 `task152` 命名及行为；仅增加显式 Task153 namespace 选项。Task153 wrapper 强制启用容器内 pytest 预检和固定无害 action。
- Task153 容器启动后、action 之前，以与 Verifier 相同的 `python3 -S`、环境变量和依赖挂载检查 Python 版本、pytest 导入、pytest `.dist-info` 版本及路径。仅传入环境变量不再被当成通过。
- 新回执区分合成工程记录、未认证真实执行、认证观察记录；SHA256 只作完整性检查，无签名能力。没有独立 signer 时拒绝 `OBSERVED_AUTHENTICATED`。
- 新回执能表达未来 preliminary 的 Claim、模型/Tokenizer 身份、GPU 使用和 UUID、Task/seed/slot 及独立 Verifier 结果；preliminary slot 必须由调用方绑定到 Task151 冻结的 24-key schedule。

## 测试结果

- Task153 合同测试：本机 Python 3.12.13 下 13/13 PASS；Python 3.14.6 下 13/13 PASS。
- Task150/151/152 相关回归：本机 Python 3.12.13 下 30/30 PASS。
- 合计本机 Python 3.12.13 定向回归：43/43 PASS；语法编译检查通过。
- 这些不是服务器要求的 Python 3.12.14 回归，也不包含真实 Docker E2E。

Task153 两项新增回归分别检查：运行器拒绝非专用 Task153 run root（且在 preflight 前不创建目录），以及最终回执拒绝 Capture 与 artifact event-log SHA 不一致。

## 真实链路状态

| 环节 | 状态 |
|---|---|
| 合成生成响应 → Stage0A → action parser | 生产入口已接入；Task153 新 runner 尚未执行 |
| TermiGen → Docker action → observation | 生产适配器已接入；Task153 容器未启动 |
| 容器内 pytest metadata/import 探针 | 代码已接入；未在服务器容器执行 |
| 冻结 Task132 Verifier / pytest / reward | 未运行；无 reward |
| Task150 capture / 最终回执 | 合同与回读调用已接入；本次未生成 capture |
| Task153 容器清理 | 没有创建容器；服务器 Task152 残留容器状态未能查询 |

本机 Docker context 为 `desktop-linux`，daemon 不可达；本机没有 `/mnt/data` 挂载，且本机 Python 为 3.12.13。没有把本机 Docker 或历史服务器快照当成服务器证据。

## 下一步解除阻断所需条件

需要在授权服务器执行端点上运行同一干净提交，并先只读核查 Task152 自有容器、Docker 根盘、镜像和依赖目录。之后才可执行 Task153 的服务器 preflight 和唯一一次 CPU Docker canary。不得直接在本机 Docker 上替代。
