# Task148｜index138 环境资格结案

**终态：FAILED / ONE_SHOT_CONSUMED**  
目标：index138 / task_000000_164fd07b  
正式执行代码提交：71825fecbe82e1555d810d2da79fd5e8d3f94904

## 结果

Claim 前身份与工程门禁通过，正式 Claim 已消费。Pristine 初态检查 5/5 通过；随后真实冻结 Verifier 的 pytest 启动/收集链路异常。JUnit 记录 3 个测试，其中 2 failures、1 error、0 skipped；pytest 返回码为 3，call-report 只记录到 2 个用例。Adapter 因计数不一致返回 INVALID，没有写入 reward。

Reference、Reset-01、Reset-02 均为 NOT_RUN。本任务没有取得环境资格结果。

## 根因与后续工程修复

生产 pytest hook 假设每个参数化 testcase 只有一个参数索引。index138 的冻结测试由一个多参数参数化表展开；固定 pytest 实际提供多个参数名对应的索引（同一数据行索引），旧 hook 因此未能记录完整 testcase 集合。

工程修复提交 b8d52e3f74061b01b273ac8ccf9c7388ff5c3bac 为单一参数化行显式读取并校验共同 ordinal，并拒绝冻结合同无法表示的 stacked Cartesian 参数轴。测试使用真实 pytest、两个参数列覆盖此路径。该修复仅用于未来独立执行身份；没有恢复、重放或改写 Task148 Claim。

固定服务器上的后续回归在修复后的代码提交 5d1f75ad7ae977725dd4a620f62e6b02759cf29a 下通过。它不改变 Task148 的正式失败结论。

## 状态边界

- Claim：已消费并封存。
- 正式 Pristine reward：未取得。
- Reference / Reset：未运行。
- 模型/GPU：未使用。
- 不得把后续 pytest-hook 回归说成 Task148 的 Verifier 结果。

受控服务器原始证据仅以 SHA256 索引引用；冻结测试内容和原始输出未复制到此报告。
