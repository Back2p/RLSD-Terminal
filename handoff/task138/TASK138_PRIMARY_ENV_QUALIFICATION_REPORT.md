# Task138｜index135 PRIMARY 环境资格结案报告

## 最终状态

**`FAILED / ONE_SHOT_CONSUMED`；`ENV_NOT_QUALIFIED`。** Task138 的正式 Claim 已消费并关闭。禁止重试、恢复、补写 reward，或拼接其他任务的阶段结果。

## 阶段结果

| 阶段 | 结果 |
|---|---|
| 固定服务器工程回归 | PASS；Python 3.12.14，13 个相关测试套件均返回 0 |
| 生产挂载 Pristine 源码探针 | PASS；没有 Reference 挂载，正式源码校验通过；未运行 pytest |
| 生产挂载 Reference 源码探针 | PASS；Reference 只读挂载及身份检查通过；未执行参考操作或 pytest |
| 合成四阶段 Docker E2E | PASS；合成数据完成四阶段状态机及 summary 回读验证 |
| 正式 Pristine 初态测试 | PASS，5/5 |
| 正式冻结 Verifier | 5 个用例已执行：4 failures、1 pass、0 errors、0 skipped；pytest 返回码 1 |
| 正式 Pristine adapter | **INVALID_INITIAL_PATH_STATE；reward=null；未写 reward** |
| Reference-positive | NOT_RUN |
| Reset-01 / Reset-02 | NOT_RUN |
| 最终资格 summary | 不存在 |

Pristine 确实没有挂载 Reference；真实冻结 Verifier 也成功启动并执行。但 adapter 在读取策略期望时无法识别 Task137 V2 固定用例的映射格式，未进入有效的 Pristine 判分。因此，虽然离线复核认为五项观察结果与静态策略的逐用例预期相符，**正式结果仍不是 reward=0**。

## 失败原因

`_expected_pristine()` 支持两类输入：字符串 `TASK_NEGATIVE` / `PASS`，以及带 `mode=CONDITIONAL_ON_INITIAL_STATE` 的条件映射。Task137 V2 对固定期望使用带 `basis` 的对象映射，并以 `mode=TASK_NEGATIVE` 或 `mode=PASS` 表示。解析器没有处理这两种映射，于是抛出合同异常，适配器将其记录为 `INVALID_INITIAL_PATH_STATE`。

这是策略 schema 与生产判分器之间的接口不匹配。该结论不改变冻结测试、策略语义或 Task137 记录，也不能作为事后补写 reward 的依据。

## Claim 与现场

- Claim 状态：`CONSUMED`；`retry_allowed=false`。
- 终态：`FAILED / ONE_SHOT_CONSUMED`，已关闭。
- Pristine 失败后未启动 Reference 或 Reset。
- 没有 reward 文件或最终 summary；未残留 Task138 容器。
- Docker 根盘结束后可用空间为 50,947,551,232 bytes（约 47.45 GiB）；没有清理共享资产。
- 没有使用 GPU、模型、训练、推理或正式模型评估。

## 身份与证据摘要

- 执行代码提交：`42ec5c85ef8c46b133f03d5939e4a5e38dc5c595`
- 任务源树 SHA256：`4db9fb21c31d850314d14ecc26ecc7e690cca17ae3707998d08b4f245179fb7a`
- Verifier SHA256：`3d52ff12500f2b928efd07433dc85725b67f645a6609c40b2285a53a78537424`
- 初态源码 SHA256：`8dc6b1d9a2a680ff60a918b5b41a5dd7433e91d5db3ff385fd53468795a6cc70`
- Task137 V2 策略 SHA256：`a9a83ecbbd2c77a8ea8726be22dfc90519bf70d13c9d887ae8ca7e760246d54f`
- 生产运行时身份 SHA256：`d6b06782af2d6df9c4ab512a313db7e90b534c766587a25c9ca85d3fa9158a29`
- 配置 SHA256：`69d6125b061a181dff5abbb15d47865cfdf131b130041b420c37c4b6692d2d91`
- Claim SHA256：`63f7549e2b6458f9d95fd21af71e15a1df73652bee6723a8da2f3fed8042dc23`
- `RUN_STARTED.json` SHA256：`ed5a1a5c0d69f039fbf322135ddfa20eed671ca793fcb503c80790bfd4ae059e`
- 失败回执 SHA256：`828f72bff6b7cc6e4e9fd638b6681d86e0f980cd27f453da200094bf4e2756e5`
- 终态回执 SHA256：`6cb2dd2f3ac98ce87b2cb214772695d0dc10605c7882b7a16a6bb5f4afe8ce01`
- Pristine adapter 结果 SHA256：`ebbe4931a206c8cff973427946c2d69eb5899437b22caf1e5c17af0a2318b8b8`
- JUnit XML SHA256：`1cd67569f03bb51cab5dba0af4da10ce5a88903cdaed8d7bb66f2d39bd4a2227`
- 事件日志 SHA256：`4a246c0569441785d10baacb5aa21e79f1dc901045a57daabf6ea2679216d2e1`

完整原始日志与敏感测试细节保留在受控服务器；本仓库只发布脱敏状态、身份摘要和必要哈希。Task125–137 的历史现场保持不变。
