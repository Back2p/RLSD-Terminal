# Task137：index135 语义策略身份勘误

## 状态

静态身份勘误及正式运行前工程门禁通过；随后获授权的唯一一次正式资格运行已在 Pristine 阶段失败，最终状态为 `FAILED / ONE_SHOT_CONSUMED`。不得恢复或重试。失败发生在冻结 Verifier 的 pytest 启动前：Pristine 容器未挂载 Reference 脚本，但适配器在所有阶段都无条件校验该脚本。没有取得 Pristine reward，Reference、Reset 未运行。

## 勘误结论

Task135 V1 的策略与证据中，同一逻辑任务输出路径被误录为错误 SHA256。对冻结源码树独立解析后，Verifier 在第 35、146 行的读取、初态测试在第 86 行的检查，以及 Reference 对该目标的创建记录，均绑定到同一个规范化路径摘要：

| 项目 | SHA256 |
|---|---|
| Task135 V1 错误绑定 | `0947f786662da21f668b5b33b31dd26fa4fee3caef27557f026fe99dd2a631bb` |
| 独立源码复核所得 | `0947f786662da21f668b5553b31dd26fa4fee3caef27557f026fe99dd2a631bb` |

路径规范化在受控服务器使用冻结容器工作目录 `/home/user`：绝对路径保持绝对；相对路径以该工作目录解析；应用 POSIX `normpath`；以 UTF-8 编码后计算 SHA256。源码文件身份为：Verifier `3d52ff12…537424`、初态测试 `8dc6b1d9…a6cc70`、Reference `7caf15f4…b28f56`，任务源树 `4db9fb21…79fb7a`。

独立复核工具不导入 Task134/135/136 的路径分析器。其完整输出只保留路径哈希、行号、用例身份和计数，不包含原始任务路径或源码正文。它重新核对了五个 Verifier 用例、五个初态用例及其静态访问；未发现其他未解析 Python 文件访问。修正前 V1 策略中的错误摘要出现 10 次，Evidence 中出现 5 次。

## V2 变更范围

`TASK137_INDEX135_SEMANTIC_POLICY_V2.json` 和 `TASK137_STATIC_COVERAGE_EVIDENCE_V2.json` 只做以下身份变更：将语义载荷中的上述错误摘要替换为源码复核值，升级 schema，并添加指向 V1、独立复核报告和复核代码的勘误元数据。将替换反向应用并恢复 V1 schema 后，原 V1 对象与结果逐字段相同。

下列内容保持不变：五个 Verifier testcase 身份、五个初态 testcase 身份、断言源码与行号、Pristine 语义、允许异常集合、目录条件分支、进程检查、Reference 脚本 SHA 和测试内容。`FileNotFoundError` 仍不被允许作为合法负例。修正后的摘要在 V2 Policy 语义载荷中出现 10 次、Evidence 中出现 5 次；旧摘要仅保留在两份勘误元数据中用于追溯。

V1 文件仍以原路径副本和原 SHA 绑定，不覆盖、不改写。生产 runner 将验证 V1→V2 的精确变更、勘误来源与 SHA，并在实际源树和容器挂载上再次计算路径及断言身份。

## 证据边界

独立复核确认了本次勘误涉及的 Reference 任务输出清单及目标目录清单；但独立 shell 解析器未重新分类 Task135 V1 记录的两个辅助异步进程输出重定向。它们不属于三个任务结果文件，且不含待修正的路径摘要。Task137 保留其冻结 Reference SHA 和 V1 证据，不声称这些辅助重定向已由新解析器独立重建。正式 Reference 运行仍受冻结脚本 SHA、隔离容器、超时、挂载边界和 Verifier 进程状态测试约束。

如果后续复核发现第二个路径身份不一致、路径动态化或测试/Reference 行为变化，应在 Claim 前停止；不得通过放宽路径门禁处理。

## 当前执行边界

- 目标：`task_000000_77c55706`，冻结 index135 PRIMARY。
- Task136：`PRECLAIM_BLOCKED` 保持原状，未消费正式 Claim。
- Task137：使用独立代码、状态目录、策略 V2、Claim 和结果命名空间。
- Task137 代码提交 `522aaf2a8ef4aeabea65fbc97dde620c6947a7ba` 的固定服务器回归全部通过并完成了 Task137 专用镜像构建，但真实 Docker 装配探针在冻结测试函数 AST span 摘要处停止；未执行冻结测试或 Reference，也未创建 Claim。只读复核确认服务器固定 Python 3.12.14 与 Ubuntu 容器 Python 3.10.12 对 `ast.dump(FunctionDef)` 的序列化不同：两边冻结文件 SHA 一致，Verifier 与初态测试各自的 5/5 用例身份及 5/5 断言摘要一致，只有整函数 AST span 摘要不同。修复限定为版本兼容：服务器固定 Python 3.12 仍严格核对 AST span；仅 Python 3.10 容器端允许该版本敏感摘要差异，并且必须在精确冻结文件 SHA 已匹配后，继续通过用例、逐断言、路径访问、Reference 输出清单和独立源审计全部检查。装配探针和运行时判分均显式报告这一验证模式；其他 Python 版本、缺少文件 SHA、断言/路径不匹配仍 fail-closed。该处理不改变任何判分语义或允许失败条件。
- 对精确提交 `b5d083691fd0cb081e04ba96cbaf65788adab370`，服务器固定 Python 3.12.14 的全套回归、Task137 Docker 镜像构建和真实装配探针均通过；preflight 明确未创建正式 Claim。随后合成四阶段 Docker E2E 在 Pristine 的 pytest 内部报告 hook 停止：pytest 8.4.1 的 traceback `Code` 包装类型没有原生 code object 的 `co_filename`。初态测试通过；合成 Verifier 测试触发了该 hook 内部错误，结构化判分器因 JUnit/用例计数不完整而正确返回 INVALID，故没有阶段验收或合成成功 summary。冻结 Verifier、冻结 Reference 与正式 Claim 均未触及。后续提交 `3b2328588103be24376f4a8f61c7b84e31bf8dbe` 改用 pytest `Code.path` / `Code.name`，并通过固定服务器回归及真实装配探针；但该提交的合成 E2E 又暴露 pytest traceback 行号为零起始，call report 与冻结的一起始源码行号偏一，故精确断言匹配仍被正确拒绝。提交 `5dc31ee1f78353dfd29cdf54a09a3c62423e9b75` 加入 `entry.lineno + 1` 后，本地行号测试通过，但 Docker pytest 在收集前将导入的 `pytest_trace_lineno_to_source_line` 名称误认为 hook 并以未知 hook 拒绝；未运行测试、未产生阶段验收。最新修复以 `_normalize_trace_lineno` 别名导入相同 helper，避免 pytest hook 自动发现；仍须新提交重新通过固定服务器门禁及真实 Docker 合成四阶段 E2E。
- Task137 本地 Python 3.12.13 的最新 57 项回归通过，compileall 与 `git diff --check` 通过，其中新增测试覆盖 traceback 零起始行号转换及非法值拒绝。服务器固定回归先前因 Task134/136 搜索路径失败的缺口已修正；后续每个新代码提交都须重新完成固定服务器回归、真实 Docker 装配探针和完整合成四阶段 E2E，才可考虑创建正式 Claim。
- 最新固定服务器回归、真实 Docker 装配探针和合成四阶段 E2E 均绑定提交 `e712d8b1ad85f1037743aadc3af6ca8c3cc1ea5c` 并通过；正式执行使用该提交及匹配的 preflight/E2E 身份。随后创建并消费了唯一 Task137 Claim。Pristine 初态测试通过；Verifier adapter 在正式 pytest 启动前因 Reference 脚本路径未挂载而抛出 `FileNotFoundError`，生产阶段失败并封存。Task137 Claim 不可重用；Reference、Reset、reward 和成功 summary 均不存在。详见 `TASK137_PRIMARY_ENV_QUALIFICATION_REPORT.md` 与 `TASK137_FINAL_CLAIM.json`（后者是只读事后状态审计，不是资格 Claim）。

## 最终执行结论

在提交 `e712d8b1ad85f1037743aadc3af6ca8c3cc1ea5c` 上，固定服务器回归、Task137 Docker 装配探针、静态策略重核及合成四阶段 E2E 均通过。正式运行仍在 Pristine 阶段暴露出与合成 E2E 未覆盖的挂载差异：生产启动器只在 `phase == "reference"` 时挂载 `/task137-reference`；但 `task137_verifier_adapter.py` 在 Pristine 与 Reference 两阶段均调用 `validate_runtime_verifier_source()`，后者无条件读取并哈希 `/task137-reference/solve.sh`。因此 Pristine 的初态测试已通过，但 adapter 在 pytest 前终止。该故障是执行器阶段依赖/挂载合同不一致，不是冻结测试的负例，也没有可报告的 reward。

Claim、RUN_STARTED、failure receipt、事件日志及 Pristine 现存证据的哈希和状态记录在最终结案报告中。原始回执留在受控服务器，Task137 不再执行任何阶段。
