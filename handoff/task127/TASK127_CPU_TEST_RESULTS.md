# Task127｜CPU 测试与后运行日志修正

## Claim 前服务器回归

固定服务器 Python 3.12.14；Task126 22/22、Task127 21/21，共 43 项通过。原始服务器日志：[`TASK127_SERVER_PREFLIGHT_CPU_TESTS.log`](evidence/TASK127_SERVER_PREFLIGHT_CPU_TESTS.log)，SHA256 `85f3fdd9151fd3297b4a0331381fe6571d2eb9fe5c0357ab03741037fe5530a2`。

真实 Docker 装配探针退出码为 0，原始探针日志：[`TASK127_REAL_DOCKER_PROBE.log`](evidence/TASK127_REAL_DOCKER_PROBE.log)，SHA256 `e680f4268fce1cd3ff36028247427795ae17e6c5b04178d5bf25cc0d24fa20d8`。

## 结案后日志字段修正回归

Task127 运行事件将 Pristine 网络模式错误记录为 `none`。修正后的 runner 让 Docker argv 和事件字段共享 `network_mode_for_phase()`；新增未知阶段拒绝测试。这个修改仅用于后续代码，未回写 Task127 服务器现场，也没有重新执行资格阶段。

在本机 Python 3.14.6 下重新运行：

- Task126 回归：22/22 PASS。
- Task127 回归：22/22 PASS。

此后运行测试只验证日志字段修复及既有 CPU 合同，不构成服务器 Python 重跑，也不提升 Task127 的运行状态。
