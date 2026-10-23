# Task156｜Capture Identity 修复说明

Task150 生产合同要求 Capture identity 恰好 11 个字段。Task155 原 runner 将 `execution_commit` 额外放入该 identity，导致 Stage0A 初始化调用 Task150 校验器时被拒绝。

修复后，`_capture_identity()` 只创建 11 个冻结字段。执行提交 SHA 保留在 Stage0A `source_commit`、运行授权记录和最终 execution receipt，不进入 Capture identity。preflight 生成的 Stage0A extras 是唯一对象：先经真实 Task150 `create()`/`open()` 写入临时目录并回读，后在正式路径原样交给共享 Stage0A 执行函数。临时目录退出时删除。

one-shot 之前再次校验这同一对象及 adapter config。Task155 旧错误通过重新注入额外字段复现，并在两条入口分别拒绝：生产 preflight 初始化门禁；`run_canary()` 消费边界的最终绑定校验。测试确认两条路径均未创建消费 marker、RUN_STARTED 或正式 run root。

Task153 的冻结 reward 字符串仍由 Task154 bridge 按原始 adapter JSON、reward 文件、JUnit、console 和退出码完成证据核验后规范化。Task155 receipt、Capture manifest 与 bridge 的身份及哈希由同一组生产绑定函数交叉验证。Task153/155 历史文件未修改。

固定执行代码：`1972503e364f0a8b1b3a0509537551c536838d7f`。
