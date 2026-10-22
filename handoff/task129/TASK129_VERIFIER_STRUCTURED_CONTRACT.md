# Task129：结构化 Verifier 判分合同

## 输入与执行

- 冻结断言文件：`tests/test_final_state.py`，SHA256 `4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15`。
- 容器 Python：3.12.15；pytest：8.4.1。pytest 及纯 Python 依赖由固定服务器 Python 3.12.14 环境提取并只读挂载，容器内禁用 pytest 插件自动发现。
- 一次 pytest 进程同时产生 JUnit XML、控制台摘要和退出码；冻结测试只执行一次。
- 原 `tests/test.sh` 中的 apt/curl/uv 下载引导不在评分测试内。适配器不改写断言、工作目录、测试文件路径或 pytest `-v` 参数；它不是原始 `test.sh` 的替代身份。

## 判分规则

| 状态 | 必要条件 | 结果 |
|---|---|---|
| `VALID_POSITIVE` | JUnit 恰有 4 个唯一、身份完整的通过用例；无 failure/error/skip；控制台计数一致；pytest rc=0 | 写入 reward=1 |
| `VALID_NEGATIVE` | JUnit 恰有 4 个唯一用例；4 个均为可识别的 `AssertionError` failure；无 pass/error/skip；控制台计数一致；pytest rc=1 | 写入 reward=0 |
| `INVALID_*` | XML 缺失/损坏、计数或身份不符、import/collection/setup error、非断言异常、混合结果、摘要/退出码矛盾、超时或其他异常 | 不写 reward |

结构化解析器检查 suite 与 testcase 实际计数一致、用例身份唯一、失败与错误分开，并与唯一完整控制台摘要及退出码交叉校验。pytest warnings 不改变通过/失败结果，但会保留在解析记录中。

## 工程验证

固定 Python 服务器回归为 111/111 PASS（Task126 22、Task127 22、Task128 29、Task129 38）。真实冻结镜像中的十个合成场景全部通过，包含全通过、全 AssertionError、collection/import error、测试数量不足、JUnit 缺失/损坏、warning、退出码不匹配和控制台摘要不匹配。工程测试不读取冻结任务答案或参考解，不计为任何任务 reward。

## 正式 Pristine 的实际分类

正式 Task129 首阶段的 pytest/JUnit 均成功生成：4 个用例、0 passed、4 failed、0 JUnit errors、0 skipped；控制台摘要一致，pytest rc=1。四个 failure 中，两个包含 AssertionError 证据，另外两个是测试函数内的 FileNotFoundError。该组合不满足冻结 `VALID_NEGATIVE`，适配器状态为 `INVALID_EXIT_OR_MIXED_RESULT`，没有写 reward。不能将其改记为 reward=0，也不能在事后放宽合同来追认本次运行。

该结果本身不能区分“干净初态中目标输出缺失导致的预期负例”与“环境/任务状态不满足测试前置条件”。Reference-positive 未运行，因此无法验证这两个 FileNotFoundError 是否会在执行冻结参考动作后消失。
