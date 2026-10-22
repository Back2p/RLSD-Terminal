# Task133 通用环境 / Verifier 合同与事后修复记录

## 资格阶段合同

每个 task 必须使用独立配置绑定 source tree、Docker 配方和基础镜像、Verifier 文件与用例身份、Pristine 负例语义、Reference 身份、Reset 规范化规则及资源限制。Task133 运行顺序为：

`Pristine → Reference-positive → Reset-01 → Reset-02`

正式阶段要求独立 Claim、一次执行、失败即停止。工程合成结果不得作为正式阶段结果，任何失败的旧 Claim 不得恢复、拼接或重跑。

## Verifier 判分规则

结构化结果须同时通过 JUnit XML、pytest 控制台摘要、退出码、固定用例数/身份及适用的静态负例语义核验：

- Reference：全部固定用例通过、无 error/skip、退出码为 0，才能是 `VALID_POSITIVE / reward=1`。
- Pristine：完整用例集正常结束且至少一个验收断言未通过，才可能是 `VALID_NEGATIVE / reward=0`；每个失败项都必须是预先定义的任务负例。`AssertionError` 可按合同认定；`FileNotFoundError` 仅在冻结配置登记的精确 `(case_id, path)` 对命中时可认定。
- 任一用例缺失/重复、收集或执行错误、未登记路径缺失、超时、XML/控制台/退出码矛盾、错误或跳过，都为 `INVALID`，不得写 reward。
- 部分用例通过并不自动使 Pristine 无效；但也不能用它掩盖一个未登记或未解释的异常。

## index149 现场对应关系

实际 14 个用例全部完成，4 项通过、10 项失败，无 error/skip。10 项失败含 2 个 AssertionError 和 8 个 FileNotFoundError；冻结配置只登记了 6 个精确缺失路径对，剩余 2 个用例 ID 未登记。

正式执行时的实现仍要求所有 14 项全部失败，因此将本次结果归为 `INVALID_EXIT_OR_MIXED_RESULT`。这个分类在现有合同下不产生 reward。只读审查确认实现条件比配置语义更严；但两项未登记路径无法在观测结果后补入配置，所以本次运行仍然不可追认。

## 补丁提交 85149 的内容和证据边界

补丁仅调整 Pristine 通用判分条件，允许“部分通过 + 至少一项失败”，前提是完整集合被执行、所有失败都满足事前审计的任务负例规则，且结构化计数一致。新增合成测试覆盖：

1. 部分通过且所有失败均为已登记任务负例 → `VALID_NEGATIVE / 0`。
2. 部分通过但含未登记缺失路径 → `INVALID`。

没有修改 index149 配置中的 6 项 allowlist，没有修改 Task125–132 任何历史产物。补丁 commit 为 `85149bbc74aca57b508ec653ae09dd26f335f3b9`。

验证状态：Task126–133 固定服务器 CPU 回归 210 项通过；本地 Task133 单测 26/26 通过。补丁后同代码身份的 Docker 探针和完整合成四阶段 E2E **未运行**：原正式 run root 已存在，`prepare_attempt()` 正确拒绝复用。未创建新的正式 Claim，也未改写旧回执。

因此此修复是 `CPU_VERIFIED_ONLY`，不是已完成真实容器验证的可派发版本。要继续需另行授权隔离的 engineering-only 输出命名空间/新工程验证，并在任何新的正式 Claim 前重新冻结、探针和 E2E；Task133 index149 本身仍永久失败。
