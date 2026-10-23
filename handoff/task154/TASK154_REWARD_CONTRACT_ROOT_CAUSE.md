# Task154 Reward 合同根因与修复

## 结论

Task153 的失败来自冻结 adapter 与宿主之间的 JSON 类型合同不一致，不是 Verifier 未运行。冻结 Task132 合同把合法 reward 写为字符串 `"0"` / `"1"`；Task152/153 宿主分别按数值类型、整数比较和整数 receipt 校验，造成同一结果在边界处被拒绝。

Task154 已加入单一、严格的规范化边界。修复在固定服务器 Python 3.12.14 上通过 61 项相关回归，并成功只读回放 Task153 的原始证据。Task153 仍保持 `ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED`；回放没有为 Task153 生成 reward、capture manifest 或完成回执。

## 根因链

1. Task132 冻结 verifier adapter 按既有合同写出 JSON 字符串 reward，并写入相同文本的 `reward.txt`。
2. Task153 宿主要求 adapter JSON 中的 reward 是 JSON number；字符串 `"0"` 因而被判为无效分类。
3. Task153 后续 runner 与 receipt 也按整数 reward 消费。如果只放宽第一处类型检查，后续比较仍会拒绝字符串，形成多个互不一致的转换点。

Task154 不修改冻结 Task132 adapter / Verifier，也不回写 Task153 文件，而是在宿主边界统一核验并转换。

## 新边界的核验规则

`task152_reward_bridge.py` 是唯一规范化实现。它重新使用冻结 Task132 classifier 检查 JUnit、console、pytest return code、用例身份/数量与测试源码 SHA；并核对 adapter JSON、冻结分布信息、Verifier 状态、执行阶段及 `reward.txt` 原始字节。

- 只接受精确字符串 `"0"` 和 `"1"`；状态必须分别是 `VALID_NEGATIVE` / `VALID_POSITIVE`，阶段也必须匹配。
- 拒绝 `"00"`、`"0.0"`、其他数字字符串、数值、布尔值、空值和其他非法类型。
- 状态、测试证据、return code 或 reward 文件任一不一致即拒绝；非计分状态不得携带 reward。
- bridge 保留原始字符串、adapter JSON SHA、reward 文件 SHA、JUnit/console/return-code SHA，并单独记录规范化整数。
- Task152 Docker adapter 只在全部证据核验后向 TermiGen 投影数值 reward；Task152/153 runner 与 V2 receipt validator 共用同一校验函数，避免重复转换。

## 验证边界

- 本地相关回归：61/61 通过。
- 固定服务器 Python 3.12.14：61/61 通过；Task154 专项合成闭环：7/7 通过。
- Task153 真实历史证据：13 项冻结文件 SHA 匹配，正式分类函数回放为 adapter `VALID_NEGATIVE`、原始 reward `"0"`、宿主规范化值 `0`；pytest 为 4 failed、0 errors、0 skipped、return code 1。
- Task153 原目录树回放前后均为 26 个文件、tree SHA 相同；消费标记 SHA 相同。未创建历史 completion receipt、capture manifest 或 bridge 文件。
- Task154 合成测试调用生产 capture finalize/readback 与 Task153 V2 receipt builder/validator，但不是 Docker E2E，也不是 Task153 成功或模型成绩。

Task153 运行时曾真实执行 Docker action 和冻结 Verifier；Task154 本身未启动 Docker、Reference、Claim、模型或 GPU。
