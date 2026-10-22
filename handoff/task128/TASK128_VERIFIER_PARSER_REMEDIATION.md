# Task128 pytest 摘要解析器事后修复

## 边界

此修复在 Task128 正式 Claim 已消费、Pristine 阶段失败后完成。它只修改 Task128 后续代码并做 CPU-only 回归；没有访问或更改 `/mnt/data/ywj/task128_f592bd63_20261022/run/`，没有重建 Docker 容器、运行 Verifier、重试或创建新 Claim。

Task128 原始结论仍是 `FAILED / ONE_SHOT_CONSUMED`，没有有效 Pristine reward，Reference/Reset 未运行。

## 根因与最小更改

旧解析器先收集所有 `==== title ==== ` 形式的行，pytest 的会话 banner 与摘要标题也符合这一外层格式，最终被误计为五个候选摘要。修复后的逻辑只把同时满足下列条件的行认作“结果摘要候选”：

1. 使用 pytest 的等号框格式；
2. 框内正文完整匹配 `N passed` 或 `N failed`，可选 warnings 数及耗时；
3. 全文必须只有一条这样的结果行；
4. 后续仍校验精确测试数量、预期结果类型和退出码。

错误摘要、collection/setup error、混合结果、重复的真实统计行仍 fail-closed。冻结测试断言、任务源码、参考动作、pytest 命令、reward 规则均未改变。

## 验证

在服务器固定 Python 3.12.14 上运行：

| 套件 | 结果 |
|---|---:|
| Task126 回归 | 22/22 PASS |
| Task127 回归 | 22/22 PASS |
| Task128 回归（含新增真实格式 transcript 合成案例） | 29/29 PASS |
| 总计 | 73/73 PASS |

新增 CPU 用例覆盖：pytest session banner + short-summary 标题 + 四条失败测试行 + 唯一最终失败统计；通过格式中含 session banner 的成功 transcript；以及重复实际统计行拒绝。

完整服务器测试日志只含 CPU 单元测试输出，不含私有 Verifier 原始输出：

- `evidence/TASK126_SERVER_CPU_REGRESSION.log`
- `evidence/TASK127_SERVER_CPU_REGRESSION.log`
- `evidence/TASK128_SERVER_CPU_REMEDIATION.log`

日志摘要与运行时代码 SHA 见本目录 `SHA256SUMS.txt`。该修复没有 Docker 端到端验证，不能用于追认或恢复 Task128；后续环境试点需新任务、新合同和独立授权。
