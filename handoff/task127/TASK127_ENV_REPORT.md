# Task127｜单任务 Docker 环境资格运行报告

## 最终状态

`TASK127_FAILED / ONE_SHOT_CONSUMED`。真实 Docker 装配探针通过；正式运行在 Pristine 的 Verifier 阶段超过 600 秒上限后被终止。Reference 与 Reset 未运行，环境未取得资格。Task125、Task126 的历史现场未修改；Task127 不恢复、不重试。

本次没有运行模型、GPU、训练或正式评估。

## 阶段结果

| 阶段 | 结果 | 可支持的结论 |
|---|---|---|
| 冻结输入与镜像核验 | PASS | 8 个任务源文件及任务树身份匹配；Task125 的 13 项受控证据哈希匹配；镜像 ID 与批准值一致。 |
| 固定 Python CPU 回归 | PASS | 服务器 Python 3.12.14 下 Task126 22/22、Task127 21/21，共 43 项通过。 |
| 真实 Docker 装配探针 | PASS | 真实生产挂载构造器生成参数；容器内运行时文件、测试文件、解释器、导入、语法、SHA 和 0600 参考脚本可读性通过。容器退出并移除。探针未运行任务快照、参考解或 Verifier。 |
| Pristine 初态快照 | PASS | 独立快照文件产生，快照脚本返回成功。 |
| Pristine 初态测试 | PASS | pytest 命令返回码为 0。 |
| Pristine Verifier | TIMEOUT | Verifier 启动后未得到可解析的结束状态；约 600 秒时阶段超时，容器返回 -9。没有有效 reward。 |
| Reference-positive | NOT_RUN | 因 Pristine 阶段失败而 fail-closed。 |
| Reset 两实例 | NOT_RUN | 因 Pristine 阶段失败而 fail-closed。 |

**不可将本次结果记为 Pristine reward=0。** 没有完整 Verifier pytest summary、脚本退出码或 reward 文件；这不是 Verifier 正常执行后给出的负例结果。

## 失败证据与边界

失败回执记录 `container phase failed: pristine, rc=-9, stop=phase-timeout`，时间为 `2026-10-22T04:44:01Z`。运行期间只读进程检查看到 `curl` 进程持续等待，Pristine 容器在 600 秒阶段上限后由 runner 停止。现有证据不能确认 curl 等待的根因；网络、端点或 Verifier 包装器原因都不能仅凭进程名断言。

另发现一个运行记录错误：事件 JSON 将 Pristine 网络模式记作 `none`，而实际容器参数/运行时只读检查显示是 `bridge`（与冻结 Task126 Pristine/Reference 网络合同一致）。该错误仅限阶段事件的记录字段；原始事件文件没有修改。后续 runner 已改为从同一阶段映射函数生成容器参数和事件字段，并增加回归测试。该修复没有重跑 Task127。

## 资源与资产

- 复用镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`，`linux/amd64`；未 build、pull 或删除镜像/缓存。
- Docker 根目录可用空间：正式运行前约 `50,992,902,144` bytes；最终只读核验为 `50,992,836,608` bytes，仍高于 40 GiB 硬门槛。装配探针报告自身增长 4,096 bytes。
- 任务容器：最终核验 Task127 标签容器为 0；没有残留本任务容器。
- 约束：容器限制 1 CPU、2 GiB 内存、256 PIDs；未请求 GPU，未挂载 Docker socket，未使用 privileged。
- 运行用户：真实探针显示容器内 UID 为 0。虽未使用 privileged、未挂载 Docker socket，且挂载范围限于本任务 runtime/tests/evidence/logs，仍应将 rootful Docker 下的容器内 root 视为需披露的风险，不把容器当作宿主机安全边界。
- Task125 原始资产：13 项哈希复核一致；没有修改 Task125/126 现场。

## 身份与证据

- 执行代码提交：`1afa576839e6c3dec2a1fe52ea5576c5a0d9bfa6`；Task127 的后续日志字段修复是结案后的代码改进，不属于此次运行代码。
- 任务树 SHA256：`354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245`。
- 运行时 bundle manifest SHA256：`f19ebc120f25659b2315f0db2eecb1c81d4f57610face1089d2aa671b4c9cc74`。
- 可公开的 CPU 与 Docker 装配探针日志随本交付保存；原始快照、Verifier stdout/stderr、完整 RUN_STARTED/FAILURE 和 Docker 现场留在受控服务器，仅登记 SHA256，不上传可能包含任务原文的文件。

## 结论

Task127 证明了：修正后的挂载与文件接线可以在真实 Docker 容器里被预检，避免了 Task126 的路径错接问题。但它没有证明 Pristine Verifier 能完成，更没有完成 Reference-positive 或 Reset。因此本任务不得标记 `TASK127_SINGLE_ENV_QUALIFIED`；该任务环境仍为 `ENV_NOT_QUALIFIED`。

下一步不是重跑本任务。应先单独查明 Verifier 内 curl 长时间等待的具体调用与网络依赖，再由 Supervisor 决定是否另立新的一次性任务。
