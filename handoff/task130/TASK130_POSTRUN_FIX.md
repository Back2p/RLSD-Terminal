# Task130 Post-run 阶段校验修正

修正对象：宿主侧 `validate_stage()`。正式运行提交 `fd789195db9e5c93db5f27a65ab10dab7ce2c052` 将 Task130 新合同结果校验后，又调用旧 Task126 helper；helper 调用了 Task130 合同不存在的 `parse_pytest_summary()`，导致 Pristine 阶段终止。

当前分支的后续改动让 Task130 阶段校验直接使用其 `parse_console_summary()` 与 `validate_structured_verifier()`，并验证：

- Pristine/Reference 初态 pytest 为 3 项通过，且无失败、错误、跳过或 xfail/xpass；warning 允许存在。
- Pristine adapter 正常结束且结构化结果为合法负例。
- Reference 操作回执的退出码、冻结 SHA 和受保护文件权限匹配，然后结构化结果为合法正例。
- Reset 快照满足冻结规范化合同。

新增 3 项 runner 单测。Task130 套件现为 50/50；Task126–129 共 111/111；合计本地 161/161，Python 3.14.6。Task130 固定服务器 Python 3.12.14 上已有的先前验证是五个套件全部退出码 0，但不包含本次新增的三个后续修复测试。

重要：此修正未用于已消费的 Task130 正式运行；未在固定服务器环境复测；未创建新 Claim、RUN_STARTED 或正式资格运行。Task130 仍为 `FAILED / ONE_SHOT_CONSUMED`，本文件不构成重试授权或资格成功声明。
