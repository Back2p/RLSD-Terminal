# Task126 CPU 预检与回归

状态：`22/22 PASS`。这些测试只验证新 runner 的边界合同，不代表 Docker 容器或 Verifier 已运行。

测试运行于本机 Python 3.14.6；服务器上的实际 Task126 只读 preflight/Pristine 运行使用其固定 Python 3.10 环境。两者边界已区分。

覆盖内容：

- Verifier 汇总行允许 pytest 末尾带 `N warning(s)`，同时只接受恰好 4 项预期结果。
- Pristine 必须为 4 failed 且 reward=0；Reference 必须为 4 passed 且 reward=1。
- CPU 合成阶段验证器逐项检查 Pristine/Reference 的摘要、reward、参考文件 SHA256 与 0600 权限。
- 错误计数、混合结果、额外 pytest 状态、重复汇总行、错误 reward 均拒绝。
- 容器仅使用四个固定 Task126 名称；不含 build、pull、GPU、privileged 或 Docker socket。
- 固定运行时 bundle 文件集合及 SHA256 manifest 相互匹配。
- Reset 使用 `network=none`，并校验 2.25 GiB 增量停止线、40 GiB 磁盘底线及 10 分钟阶段超时。
- Python 编译检查和三个容器入口脚本的 Bash 语法检查通过。
- 执行后发现的快照脚本路径不一致已通过 CPU 静态回归覆盖；该修复没有在真实 Docker 容器中重跑。

首轮 CPU 测试有 2 项失败：测试夹具分别设置了 50→40 GiB（此时更早触发 2.25 GiB 增量停止线）以及 50→47 GiB（实际已超过该停止线）。这两项是输入期望不一致，不是 runner 逻辑故障。只调整测试输入后，最终完整回归为 17/17；资源阈值本身没有修改。

原始最终测试名及计数见 [`evidence/TASK126_CPU_TEST_RESULTS.log`](evidence/TASK126_CPU_TEST_RESULTS.log)。真实 Docker 阶段及 Verifier 结果另由 Task126 运行证据报告，不以本文件替代。
