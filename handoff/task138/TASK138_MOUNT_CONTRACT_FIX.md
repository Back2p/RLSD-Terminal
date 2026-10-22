# Task138｜Pristine 挂载合同修复与结案

## 裁定

工程门禁通过，正式资格运行已启动，但在 Pristine 阶段因判分合同与冻结策略的数据形状不兼容而失败。最终状态为 **`FAILED / ONE_SHOT_CONSUMED`**；index135 仍为 `ENV_NOT_QUALIFIED`。不重试、不恢复、不补写 reward。

## 修复内容

执行代码基于 Task137，并将 Reference 源码验证与阶段挂载解耦：

- 宿主预检核验冻结 Verifier、初态源码、Reference 脚本、Task137 V2 策略及运行时身份。
- Pristine 使用生产挂载构造器生成的实际挂载参数；不挂载、不读取 Reference 脚本。运行时源码校验仍覆盖冻结测试、初态测试、断言及路径绑定。
- Reference 探针单独要求冻结 Reference 以只读方式挂载并校验 SHA；Pristine 和其他阶段不继承该挂载。
- 增加 `--source-check-only` 路径，复用正式 Verifier adapter 的源码校验实现，不运行 pytest、不执行参考操作。
- 容器挂载权限按 mountinfo 的逐挂载 `ro/rw` 标志核验，避免误用底层文件系统的 superblock 标志。

最终执行代码提交为 `42ec5c85ef8c46b133f03d5939e4a5e38dc5c595`。固定服务器 Python 3.12.14 的 13 个相关测试套件全部返回 0；实际生产挂载的两种源码探针和合成四阶段 E2E 均通过。上述工程通过不等于正式任务资格通过。

## 正式 Pristine 的失败机制

容器挂载合同按预期工作：Pristine 没有 Reference 挂载，生产源码校验通过，初态检查 5/5 通过，冻结 Verifier 的 5 个用例也确实执行完毕（4 failures、1 pass、0 errors、0 skipped）。

但正式 adapter 在逐用例分类前返回 `INVALID_INITIAL_PATH_STATE`，且没有写入 reward。直接原因是 `task137_contract._expected_pristine()` 只接受字符串形式的固定期望（`TASK_NEGATIVE` / `PASS`）或 `CONDITIONAL_ON_INITIAL_STATE` 映射；Task137 V2 对固定用例使用带 `basis` 的映射，例如 `{"basis": ..., "mode": "TASK_NEGATIVE"}`。该映射没有被函数支持，因而被拒绝为不支持的 Pristine expectation。

这是策略/合同解析接口缺陷，不是 Verifier 未运行，也不是可将 pytest 失败直接解释为合法负例的依据。离线证据复核显示观察到的五项结果与策略预期的用例及断言位置相符；这只是根因诊断，不是正式 reward，也不能追认 Task138 成功。

## 结果边界

Reference 和两个 Reset 均未运行；没有最终 summary，也没有 reward 文件。Task138 Claim 已关闭，禁止再启动任何阶段。本交付不修改 Task135 V1、Task137 V2、Task136/137 回执或冻结任务源。

原始测试输出和完整阶段日志留在受控服务器。本报告只保留必要的脱敏状态及身份摘要。
