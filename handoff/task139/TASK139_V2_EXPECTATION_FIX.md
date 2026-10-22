# Task139｜V2 Pristine 期望结构修复

## 结论

`TASK139_PRODUCTION_CLASSIFIER_ENGINEERING_PASS`。Task138 的真实 Pristine 证据经 SHA256 核验后，由生产 `task137_contract.classify_result()` 成功回放为 `VALID_NEGATIVE / reward=0`。这是 Task139 的离线工程裁决，不是 Task138 的正式 reward 或资格成功。

Task138 原始终态继续保持 `FAILED / ONE_SHOT_CONSUMED`；没有修改、补写或恢复其 Claim、阶段事件、reward 或 Summary。

## 问题与修复

Task137 V2 冻结策略使用有依据的对象结构：固定期望为 `{"mode": ..., "basis": ...}`，目录条件期望为 `{"mode": "CONDITIONAL_ON_INITIAL_STATE", "branches": [...]}`。生产 `_expected_pristine()` 只接受固定模式字符串，造成真实 V2 策略在路径状态分类时被拒绝。

修复位于 `handoff/task137/runtime/task137_contract.py`：

- 新增统一的期望结构校验器；生产配置校验、合成配置校验和 `_expected_pristine()` 共用它。
- 支持固定 `TASK_NEGATIVE`、固定 `PASS` 的对象形式；非空 `basis` 是必需字段。历史字符串形式继续兼容。
- 条件分支必须恰好覆盖 `ABSENT` 与 `PRESENT_WITHOUT_REFERENCE_ARTIFACTS`，不允许重复、遗漏、冲突或未知状态。
- 未知字段、未知模式、非法条件和不完整结构均 fail-closed。
- 不改 Task137 V2 Policy/Evidence、Verifier、参考脚本、测试身份、断言行号或 SHA；没有新增允许异常。`FileNotFoundError` 仍不能作为合法负例。

Task139 合成夹具现已使用与冻结 V2 一致的对象结构，并经生产 `classify_result()` 分类，不再以字符串输入替代真实结构。

## 真实证据回放

回放程序先对 Task138 Claim、失败/终态回执、RUN_STARTED、事件链、初态快照、pytest/JUnit/call-report、adapter 结果、运行配置、Task135 V1 与 Task137 V2 Policy/Evidence、源码复核及冻结 Verifier/Reference 源文件逐一验哈希；随后调用生产判分函数。原始 stdout、stderr、Verifier/Reference 内容只留在受控服务器。

修复后的生产分类与历史证据一致：五项测试完整执行；JUnit 与控制台均为 4 failed、1 passed、0 errors、0 skipped，pytest 返回码为 1。三个固定目标输出缺失用例和 `ABSENT` 分支下的目录条件用例均匹配冻结断言；固定 PASS 用例通过。生产结果是 `VALID_NEGATIVE / reward=0`。

历史回放文件列出 32 项证据 SHA256，事件链 3 个事件，最终事件 SHA 与失败回执一致。回放前后重复核对的所有 Task138 文件哈希一致。

## 工程验证与迭代记录

- 本地 Task139 合同测试：8/8 通过；Task137 回归 57/57、Task138 回归 11/11 通过。
- 固定服务器 Python 3.12.14：14 个回归套件、379 项测试全部通过，所有套件返回码为 0。
- 同一执行提交下，真实 Docker 装配探针及 Pristine/Reference 生产源码探针通过；Pristine 探针没有 Reference 挂载，且两类源码探针均未运行冻结 pytest 或参考解。
- 同一执行提交下，真实 Docker 合成四阶段 E2E 通过。

过程中保留了两次未进入生产分类器的只读回放阻断：第一次是回放脚本把冻结测试文件定位在错误的 staging 子目录；第二次错误地要求 adapter 进程退出码等于 pytest 退出码。原 wrapper 在 pytest 返回 1、adapter 判定 INVALID 时应返回 2。两项均在 Task139 新代码中更正，原阻断记录保留在 Task139 目录，不影响 Task138，也没有消耗资格 Claim。

## 运行边界

Task139 仅允许 preflight、只读回放和合成 E2E；入口不提供正式 `launch` 子命令，`run_formal()` 也显式拒绝 Task139。复用 Task138 已有镜像 `sha256:a16268c8…95fc9645`，未执行 Docker build/pull。合成 E2E 没有运行冻结任务测试、冻结 Reference、模型、GPU 或评估；Task139 正式 Claim 与 run root 均未创建。Docker 标签下没有 Task139 残留容器。
