# Task126｜单任务 Docker 环境恢复结案

状态：`ENV_NOT_QUALIFIED`；运行记录为 `FAILED / ONE_SHOT_CONSUMED`。

Task126 复用了 Task125 的修复版镜像，没有重新构建或拉取镜像。最终 preflight 确认冻结源树、8 个任务文件、镜像身份及 13 项 Task125 受控证据哈希匹配，Docker 根盘可用空间高于门槛。

## 执行结果

| 阶段 | 结果 |
|---|---|
| Preflight | PASS；独立 Task126 run root 创建前完成 |
| Pristine | 容器启动，但在初态快照前退出，容器 runner 返回 21 |
| 初态检查 | 未运行 |
| Pristine Verifier | 未调用；无 reward |
| Reference-positive | 未启动，fail-closed |
| Reset | 0 个实例启动，fail-closed |

真实错误为：容器入口脚本尝试打开 `/task126/snapshot_initial_state.py`，但装配到只读 runtime bundle 的文件名是 `task126_snapshot_initial_state.py`。这是 Task126 runner 的文件名接线错误；不是任务初态、Verifier、参考操作或 Docker 镜像失败的证据。

由于已经存在 `RUN_STARTED.json` 和 `FAILURE.json`，本次 Task126 不恢复、不重启、不补跑。没有完成环境资格验证，也不能报告 Verifier 的正反例结果。Task125 的两个目标修复——warnings 汇总识别和以 `bash` 启动 0600 参考脚本——均未到达真实容器验证阶段。

## 资源与资产

- 镜像：`sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334`，与 Task125 repair1 完全一致。
- Docker 根盘：执行前 `50,993,029,120` bytes 可用，执行后 `50,993,012,736` bytes 可用；下降 `16,384` bytes，仍高于 40 GiB 硬底线与 44 GiB 预警线。
- Task126 容器：0 个残留。未启动模型、GPU、训练或评估；没有 Docker build/pull。
- Task125 受控证据：13 项复核哈希全部不变；Task125 现场未修改。
- 原始 Task126 日志和容器证据保留在服务器 `/mnt/data/ywj/task126_f592bd63_20261022/`，仅上传摘要及 SHA，不上传私有参考解或原始 verifier/action 输出。

另有一个执行前发现并修正的清单录入问题：Task125 两份记录将 `tests/test.sh` 的独立 SHA 写为 `...3294`，而服务器冻结源文件实测为 `...3298`。Task126 的第一次 preflight 因此正确地拒绝启动；完整源树 SHA 与冻结值匹配后才修正新 runner 的单文件常量并重新通过 preflight。Task125 文件保持原样，细节见 `evidence/TASK126_PREFLIGHT_ATTEMPT_01.md`。

## 后续代码修正（不代表本次真实执行）

失败后发现的快照文件名不一致已在 Task126 分支修正，并由 22/22 CPU 测试及语法检查验证。修正代码没有重新进入 Docker，也没有改变本次 `RUN_STARTED`、`FAILURE` 或失败状态。真实容器资格仍未通过；未来如需继续，必须另行授权新的独立运行，不得复用本次 run root。

Task125 仍为 `ENV_NOT_QUALIFIED`，Task122 独立测试池仍为 `INDEPENDENT_POOL_NOT_READY`。本次结果不构成模型评估或任何任务成功率结论。
