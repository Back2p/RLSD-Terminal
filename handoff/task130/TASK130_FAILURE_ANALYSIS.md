# Task130 失败原因与边界

## 触发原因

正式运行所用的 Task130 runner 先用新合同核验了 Pristine 结构化 Verifier 结果，随后把相同阶段交给旧 Task126 helper 做阶段验证。旧 helper 要求合同对象实现 `parse_pytest_summary()`；Task130 合同只提供 `parse_console_summary()`，因此抛出 `AttributeError`。这是宿主编排器 API 接线错误，不是 Docker、pytest、冻结 Verifier 或任务结果失败。

异常发生在容器结束后的阶段验收期间。Pristine 容器已退出，adapter/JUnit/reward 证据已持久化；事件日志没有 `phase_validated`，而是记录 `run_failed`。Reference 和 Reset 尚未启动。

## 只读事后复核

在不启动容器、不运行冻结 Verifier、不修改 Task130 运行目录的情况下：

- 初态 pytest 摘要被 Task130 解析规则识别为 `3 passed, 1 warning`，returncode 0。
- 对既有 JUnit、控制台输出和 returncode 重新调用冻结的 Task130 判分逻辑，得到 4 个唯一测试、4 failures、0 errors、0 skipped；失败类型为两项 `AssertionError` 与两项 `FileNotFoundError`。
- 两项缺失目标均命中 Task130 预先审计的 Pristine case/path 哈希白名单，因此新合同结果为 `VALID_NEGATIVE / reward=0`。
- `FAILURE.json`、事件日志和 adapter receipt 的身份及状态一致；没有 Task130 容器残留。

这只是对已有阶段证据的只读复核，不补写 `phase_validated`，不生成 completion summary，也不改变 `FAILED / ONE_SHOT_CONSUMED`。

## 后续代码修正

当前分支上的未用于正式运行的后续修正，移除了该阶段对旧 helper 的判分委托：Task130 自己校验三项初态测试摘要、Reference 操作 SHA/权限和结构化 Verifier 结果，以及 Reset 快照合同。新增测试覆盖 Pristine、Reference 和初态用例数错误。

该修正仅在本机 Python 3.14.6 下通过相关回归；没有在固定服务器 Python 上重新验证，也没有在新 Claim 或新容器中执行。它不能复活或重试 Task130。后续是否另开任务、是否使用新的授权，需由 Supervisor 决定。
