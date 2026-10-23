# Task156｜执行前 Capture 合同修复与全链路工程验证

## 结论

Task156 离线工程目标通过。Task155 的 Capture identity 多字段缺陷已修复；使用真实 Task150 校验器、生产 Stage0A/TermiGen、Task154 reward bridge 与 Task155 receipt seal/validator 的合成路径通过。授权服务器 Python 3.12.14 定向回归最终为 **36/36 PASS**，Task153/155 历史证据前后摘要完全一致。

本任务没有运行 Docker、冻结 Reference、真实 Verifier、模型或 GPU；没有创建 Claim、RUN_STARTED、Task155 消费标记或新的 Canary。Task155 仍保持 `ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED`，不追认成功。

## 根因与修复

Task150 Capture 的生产校验器要求精确 11 字段身份。Task155 `_capture_identity()` 将 `execution_commit` 错误地塞入 identity，构造出 12 字段。执行代码 SHA、授权信息属于 run metadata，不属于 Capture identity。

修复后，identity 仅包含 Task150 的 11 个合同字段；execution commit 保存在 Stage0A `source_commit`、运行授权记录和 Task155 最终回执中。preflight 构造一次 Stage0A extras 对象，使用 Task150 生产 `create()` / `open()` 在临时目录写入并读回，再将同一对象传入正式 Stage0A 路径。临时 Capture 被自动移除。

在消费边界前，runner 对实际 extras 和 adapter config 再执行一次绑定校验。只有校验成功并通过 clean-commit 检查后，才创建 one-shot marker 与 `RUN_STARTED`。Task155 的原 marker 和 run root 未被用于测试或覆盖。

## 生产路径合成验证

合成集成测试复用生产 Stage0A、Parser、TermiGen、Task150 Capture、Task154 Reward Bridge、Task155 receipt 构造/封存/验证/回读。只将推理客户端、Docker/Verifier adapter 替换为显式合成 fixture；fixture 生成的记录标记为 `SYNTHETIC_FIXTURE`，不会声称发生真实 Docker、pytest 或模型执行。

覆盖了完整合成路径：Capture 初始化 → generation → action → observation → terminal reward → Capture finalize → manifest 回读 → receipt seal/validate。另有负向测试覆盖缺失/多余 identity 字段、错误执行身份、事件哈希不匹配、reward 类型/状态不匹配及 receipt/Capture 交叉身份不匹配。Task153 原始 reward 字符串仅经 Task154 的证据桥规范化，不存在第二套隐式 `int()` 转换。

原 Task155 的多余字段错误已注入两处：真实生产 preflight 初始化门禁，以及 run_canary 的 one-shot 前边界复验。两处均拒绝；测试断言 marker、`RUN_STARTED` 和 run root 尚未创建。

## 固定服务器结果

执行身份为 `lh4090-node031`，Python 3.12.14；固定执行提交为 `1972503e364f0a8b1b3a0509537551c536838d7f`，服务器 checkout 干净。最终相关回归 **36 tests, 36 passed, 0 failed, 0 skipped**。原始日志及退出码位于 `evidence/server/`。

首轮服务器回归为 35 passed、1 failed：原 Task155 namespace 测试把“历史消费 marker 不存在”作为断言，而授权服务器上该 marker 因 Task155 已消费而正确存在。该测试没有改写 marker。修复为只读比较 marker 前后 SHA 后，第二轮 36/36 通过。首轮日志保留在证据目录中，未删除。

历史不变性审计在服务器回归前后均读取 Task153 和 Task155 的 run root、marker、RUN_STARTED、失败回执及成功回执缺失状态。两次快照 SHA 相同：`78dec6c846b195e4c9654159c295cb015e00f073eea032bd67c448daa994923a`。Task153 的失败回执本身不记录 `claim_created/model_loaded/gpu_used` 字段，审计如实标为未记录，而没有推断成 false；Task155 明确记录这些字段为 false。历史文件数分别为 26 和 8，摘要见 `TASK156_HISTORY_INVARIANCE.json`。

## 决策边界

Task156 证明了确定性的 Capture identity 和 reward/receipt 接线问题可以在消费 one-shot 之前被拦截，并证明完整合成 closeout 可被生产校验器消费。它没有证明修复后真实 Docker 能完成同一 Capture closeout，也没有取得模型能力数据。

因此，建议将新、独立、单次 CPU Canary 提交 Supervisor 作单独准入审查；不自动启动，不重用 Task153/155 的运行身份或消费标记。GPU/模型 Canary 仍为 NO-GO，需另行核实模型身份、GPU 资源与授权，并先通过真实 CPU closeout。
