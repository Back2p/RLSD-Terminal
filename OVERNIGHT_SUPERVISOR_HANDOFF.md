# Overnight Supervisor Handoff｜Task140–143

## 一、总体结论

本轮新增 **2 个合格 PRIMARY 环境**：Task140/index135 与 Task142/index136。Task140 通过；Task141/index133 失败并封存；Task142 通过。正式 Claim 配额 3/3 已用满。Task143/index137 只完成只读源树核对与 AST 结构预备，没有创建 Claim。三模型比较仍不具备启动条件；没有模型/GPU 调用。

## 二、环境结果

| Task | 候选 | 工程门禁 | 正式 Claim | Pristine | Reference | Reset | 最终状态 |
|---|---|---|---|---|---|---|---|
| Task140 | index135 / PRIMARY | PASS | 已消费并关闭 | 0 | 1 | 两次一致 | `TASK140_PRIMARY_ENV_QUALIFIED` |
| Task141 | index133 / PRIMARY | PASS | 已消费 | INVALID，测试身份/数量不满足 | NOT_RUN | NOT_RUN | `FAILED / ONE_SHOT_CONSUMED` |
| Task142 | index136 / PRIMARY | PASS；418/418 CPU、真实 Docker 合成 E2E | 已消费并关闭 | 0 | 1 | 两次一致 | `TASK142_PRIMARY_ENV_QUALIFIED` |
| Task143 prep | index137 / PRIMARY | 源树哈希匹配；静态用例数量盘点 | **FORMAL_CLAIM_NOT_CREATED** | NOT_RUN | NOT_RUN | NOT_RUN | `STATIC_PREPARED_SEMANTIC_POLICY_PENDING` |

Pristine/Reference 数字只来自各自独立 Claim。没有将历史结果拼接。Task141 没有有效 reward。Task140/142 是环境资格证据，不是模型成绩。

## 三、问题与自主修复

| 故障层 | 证据与根因 | 修复与验证 |
|---|---|---|
| policy/test aggregation | 同一 pytest 函数中的多个参数化路径访问被当成重复 testcase | 按测试函数聚合，保留所有访问；专项回归通过 |
| frozen Reference parser | 冻结 `printf` 模板字面结构与预设解析形态不同 | 以冻结源码 SHA 绑定模板结构并验证占位符；变体负测拒绝 |
| Docker identity compatibility | Task138 旧测试夹具没有 capability 字段 | 可选字段缺省视为空；任何不允许 capability 仍 fail-closed；固定服务器回归通过 |
| Dockerfile frontend | 冻结 Dockerfile 未显式声明 `# syntax=`，runner 原来强制要求 | 允许 Docker 默认 frontend；显式 directive 只接受合同中的精确形式；回归通过 |
| M3 live hash 初次差异 | 初次试算用了与 Task86 不同的统一哈希算法 | 找到 Task86 原始 inventory 算法后重算，当前 M3 tree 与冻结 SHA 匹配；初次试算不作为失配证据 |

前四项发生在 Task142 Claim 创建前，逐项回归通过。Task142 最终执行 commit 为 `bcce1ea730234438763d5d5a98cc438c637f2eac`，固定服务器回归 17 套件、418 tests PASS。

## 四、环境池变化

- 原始候选：16 PRIMARY + 8 ALTERNATE。Task122 原始列表与顺序未改。
- 新资格 PRIMARY：2/16（index135、136）。
- 工程 Canary：index134、index150，各自环境合格但不计入主模型池。
- PRIMARY 失败封存：index133 Task141。
- index137 源树身份匹配（10 文件、88,435 bytes、无 symlink），Verifier 有 5 个 test function、初态测试有 4 个 test function；逐用例语义合同未完成，SIF 缺失，不能资格运行。
- 尚未恢复的 PRIMARY：其余冻结候选环境尚待按顺序完成身份、语义、环境及 reset 资格。

这些任务已在 Task87 中向研究者暴露 prompt/source/reference；因此可讨论 model-held-out 候选，不称为 researcher-blind。

## 五、模型研究进展

M0、M3、M2_POSTHOC_CANDIDATE 三份服务器模型目录都存在；本轮对三棵文件树按各自的冻结算法逐文件重算，均与预期 SHA 匹配。没有加载模型。

- **M0**：Task83 merged-SFT 初始化，非原始 Qwen3-8B；14 文件、约 16.40 GB，树与 receipt 匹配。
- **M3**：Task86 M2→GRPO 五更新模型；17 文件、约 32.78 GB，树与 Task86 原始算法及 preflight 匹配。独立 GRPO export receipt 缺失，来源链仍为 `PARTIAL`。
- **M2_POSTHOC_CANDIDATE**：Task115 扩展 SFT adapter 事后审计并由 Task117 CPU merge；14 文件、约 16.40 GB，树与 Task117 receipt 匹配。Task115 仍 `FAILED / ONE_SHOT_CONSUMED`，没有原始 completion receipt；不得改名成标准 M2′ 或 SFT complete。

正式比较还缺：更多可执行任务、固定服务器中的 96-key Task121 validator 生产集成、统一评估 runner 当前身份/回归、新的模型/GPU评估授权及实时资源门禁。Task122 原计划是 24 任务 ×4 槽 ×3 模型，共 288 模型-槽运行，最多 2,304 次生成请求；当前 2 个 PRIMARY 不足以支持原设计。Task121 的 28/40 仍是 in-pool DEV40 事后观察，不是独立泛化结果。

## 六、下一步建议

1. **按 Task122 冻结顺序继续恢复 PRIMARY 环境。** 下一项先完成 index137 逐用例静态语义合同；再按既定顺序处理后续候选。收益是增加可比较任务数；成本是逐任务资格验证与环境资源；风险是当前研究者已见 reference，不能称盲测。必须另获新 Claim/build 额度。
2. **暂不评估当前仅 2 个 PRIMARY。** 先补齐 96-key 生产验证、评估执行器固定版本回归，并继续扩大已合格集合。收益是避免把两任务的探索性信号写成泛化结论；成本是延后 GPU 使用；风险较低。若要做小规模流程 pilot，需独立授权并预先标为 pilot，不可声称确认提升。
3. **锁定模型/协议后再申请单独的配对评估。** 使用 M0、M3、M2_POSTHOC_CANDIDATE 的已核验树身份及 Task122 参数；披露 M3 `PARTIAL` 和 Task115 post-hoc 来源。收益是可回答模型-held-out transfer 问题；成本上限为 2,304 generation requests 和 H8/TP4 GPU 执行；风险是该池非 researcher-blind，结果只适用于冻结候选池。

## 执行身份与证据

- Task142 执行代码 commit：`bcce1ea730234438763d5d5a98cc438c637f2eac`
- Task142 结果 SHA：`14adc9e57d226240a6bb8d46b0083407cff0cf0bc1021ea6372dfd4ba68b4199`
- Task142 Summary SHA：`cbfc0befd622b59e0eac4eddad4614809d40362037d6b24a8c9fc470e1d5d4c4`
- Task142 事件链 SHA：`a4c39c4e8881c7348ee5a947c3b4e418d6d479fbfa29ea8b795a1400b83517c2`
- Task142 Claim SHA：`ef7948863795fb34780e56791cbb16dabe303005abb24644fbb08825d8e19547`
- Task140 执行 commit：`f618935eab3691d36af058fbcff740af92dd893e`
- Task141 执行 commit：`43f2953b12315ebfee16d5d0d830871e015ac7eb`
- 原始 Docker/pytest 详细输出、reference 内容及完整快照只保留在受控服务器。公开文件见 `handoff/task142/SHA256SUMS.txt`；模型 live 只读库存与协议见 `PRIMARY_MODEL_EVAL_PLAN.md`。
- GitHub 分支：[codex/task142-index136-20261023](https://github.com/Back2p/RLSD-Terminal/tree/codex/task142-index136-20261023)。执行 commit 与结案 commit 分离；最终结案 commit SHA 在本次交接消息中提供。
