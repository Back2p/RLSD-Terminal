# Task130 工程端到端验证报告

状态：`ENGINEERING_E2E_PASS`（合成 Docker 场景 13/13）。这仅证明离线判分适配器和容器工程合同，不代表真实任务资格通过。

## 验证范围

- 固定服务器 Python 3.12.14、pytest 8.4.1，复用 Task125 repair1 镜像；未 build、pull。
- 合成测试经过 Task130 的真实 Docker 挂载构造器、隔离容器、pytest 和结构化判分适配器。
- 13 种结果覆盖全通过、AssertionError 负例、经合同允许的混合输出缺失负例、非允许 FileNotFoundError、fixture/collection/import 错误、用例数不足、JUnit 缺失/损坏、warning、退出码矛盾及控制台摘要矛盾。
- 未运行冻结任务测试、参考解或真实 Verifier；未创建正式 Claim / RUN_STARTED；未启动 GPU 或模型。
- attempt03 通过后所有 Task130 容器均退出；Docker 根盘新增 28,672 bytes，结束时可用 50,983,665,664 bytes。
- attempt01 与 attempt02 分别暴露了合成场景阶段信息丢失、容器名长度约束问题；这两次属于工程测试框架失败，修正后由 attempt03 完整重跑 13 个合成场景并通过。它们均未启动真实任务阶段，也未消费正式 Claim。

## 结果

| 合成场景 | 判定 | reward |
|---|---|---:|
| 四项全部通过 | `VALID_POSITIVE` | 1 |
| 四项 AssertionError | `VALID_NEGATIVE` | 0 |
| AssertionError + 两项合同绑定的输出缺失 | `VALID_NEGATIVE` | 0 |
| 非白名单 FileNotFoundError | `INVALID_EXIT_OR_MIXED_RESULT` | 不写入 |
| fixture/setup、collection、import 错误 | `INVALID_EXECUTION_ERROR` | 不写入 |
| 用例数不足 | `INVALID_TEST_COUNT` | 不写入 |
| JUnit 缺失 / 损坏 | `INVALID_XML_MISSING` / `INVALID_XML` | 不写入 |
| warning 不改变完整正例 | `VALID_POSITIVE` | 1 |
| pytest 退出码或控制台摘要与 XML 不一致 | `INVALID_EXIT_OR_MIXED_RESULT` / `INVALID_CONSOLE_SUMMARY` | 不写入 |

13/13 场景均符合预期。固定服务器上的既有五组回归均返回 0；本地在 Python 3.14.6 上另运行 Task126–130 共 161 项测试，全部通过。后者不替代服务器固定 Python 验证。

## 证据身份

- 工程测试结果摘要 SHA256：`a13e05d8eef10fb4fe901c4e887a7c947caa21a38d4e620f30f0c8b87199f98f`
- 工程测试 CPU 日志 SHA256：`28abfd6a9e13ae484625098659ef83cbaf9df605c4013be9d993cff8cd15b91e`
- 固定服务器预检 CPU 日志 SHA256：`db0173e92c35014cdbd6b34c3a29b321e17b3a7cb994425e5a598113c9c56856`
- 运行代码提交：`fd789195db9e5c93db5f27a65ab10dab7ce2c052`

Task130 随后在正式 Pristine 阶段因宿主编排器接口错误失败。工程 E2E 的通过不抵消或覆盖该正式运行状态；正式运行仍为 `FAILED / ONE_SHOT_CONSUMED`。
