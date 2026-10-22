# Task122 独立 Terminal Agent 测试池准入报告

## 裁决

**`INDEPENDENT_POOL_NOT_READY`。** 已冻结一份 24 个候选任务、每个模型 96 个计划槽位的非启动清单，但目前没有一个候选任务同时满足可执行环境、当前 Verifier 准入和完整输入状态身份要求。Task122 未创建评估 Claim；没有启动容器、模型、GPU、Verifier 或正式评估。

这 24 个任务对已审计的 Task83/Task86/Task97–121 模型运行是 **task-ID held-out**，但不是“研究者盲测”：任务 prompt 与历史参考解在 Task87 资格审查中已暴露，Task122 又读取了 prompt 做词面相似性筛查。`b4502202` 另有一段 truth 字段片段意外显示给分析过程。因此，即使将来恢复环境，这个集合也只能称为“模型未评估过的 held-out challenge pool”，不能称为全新、研究者盲的独立基准。

## 盘点结果

| 检查项 | 结果 | 解释 |
|---|---:|---|
| Task87 预分配候选 | 24（PRIMARY 16 + ALTERNATE 8） | 按冻结 `ordered_index` 133–156 全量纳入，不按任何新模型结果替换 |
| 源树身份 | 24/24 匹配 | 服务器当前源树摘要与 Task87 冻结摘要逐项一致 |
| 原始 prompt 摘要 | 24 个且唯一 | 摘要不同不等于语义不同 |
| 历史模型无调用资格记录 | 24/24 | Task87 资格记录为 `RUNTIME_QUALIFIED`，当时 pristine reward=0、reference reward=1；这是历史环境资格结果，不是 Task122 新跑的 Verifier 结果 |
| 冻结路径 SIF 文件 | 0/24 存在 | Task87 记录的 SIF 字节当前均不在对应冻结路径；Task87 Issue #2 不授权重建，本任务也不重建 |
| 当前可执行候选 | 0/24 | 没有已核验的同身份替代镜像或 Docker 环境 |
| 任务类别粒度 | 仅 `programming` | `task.toml` 只有宽泛标签，不足以证明任务族多样性 |
| 完整初始状态 | 不可重建 | 可用的 `initial_state` 是 observation 摘要，不是文件系统/容器完整快照 |
| 语义近重复审查 | 未完成 | 词面筛查发现相似对，但未做逐对语义裁决 |

### 候选来源与选择

候选来自 `obiwan96/endless-terminals` revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`，Task87 ordered universe SHA256 为 `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc`。本清单完整保留 Task87 已预分配的 PRIMARY 16 与 ALTERNATE 8，按 `ordered_index` 升序；不会在看结果后换题。任务 ID、source tree、prompt、verifier、历史 SIF、历史资格记录及 observation digest 逐项列于 `TASK122_FROZEN_EVAL_MANIFEST.json`，没有放入 prompt 正文、truth 或解答。

### 环境与 Verifier

每个任务都有冻结 source tree 与 `tests/test_final_state.py` 的相对路径/源码 SHA，Task87 也保存过一次 pristine/reference 资格记录。但该记录不能替代 Task122 的实时环境身份验证。冻结 SIF 文件当前 0/24 可用；只按文件名检索到的其他 SIF 不构成身份匹配，且本轮未对用户目录中所有 SIF 做全量字节哈希扫描。没有找到已验证的等价 Docker 运行合同。由于完整输入状态快照缺失、原始 SIF 不在位，当前不能证明重新启动后得到相同的初态，也不能把历史 Verifier reward 直接沿用为新环境的有效性证明。

Task87 对另外两个 TRAIN/DEV 候选的后续新镜像试点曾因最终 verifier reward=0 而失败；它们不属于这 24 个候选，也不是可替代的通过环境。Task122 未重跑这些试点。

## 泄漏与独立性结论

候选 ID 与 Task87 报告覆盖的 Task83 V2、Task83 run02、Task36、Task53、Task86 M3 历史训练正例并集及 Task86 DEV40 不重叠；也与 Task97 的 10 个扩展 SFT 训练任务、Task106/108 的单个 TRAIN smoke task 不重叠。Task115 使用 Task97 数据；Task118–121 使用原 Task86 DEV40；Task98–117 的训练/组件工作没有把这 24 个 ID 加入已记录训练样本。已审计清单的 ID 交集为零。该判断是对可见的冻结 manifest/provenance 与 Task87 split 记录的 ID 级审计，不是对模型预训练语料的全面污染审计。

Task87 历史 qualification 已向研究者暴露任务源和 reference solution；Task122 分析又看过所有 24 个 model-visible prompt 的文本以作词面比较。按 task.toml 的粗粒度标签全部为 `programming`。精确 prompt SHA 无重复；固定 token-set Jaccard 筛查中 276 对有 55 对达到 0.18，最高 0.268（`f592bd63`/`25f37b29`）；这只能定位人工复核候选，不能证明语义重复，也不能证明语义独立。

### Task122 的分析暴露说明

审计期间曾意外输出 `task_000000_b4502202` 的一小段 `truth` 字段。没有运行 Verifier、生成模型输出、训练或依据该片段选择结果；但它进一步排除了研究者盲测的表述。该事实已写入 manifest，不能删除或淡化。

## 前瞻模型条件

计划比较 M0、M3 与 `M2_POSTHOC_CANDIDATE`，都已绑定历史身份，不加载模型：

| 条件 | 冻结模型树 SHA256 | 身份说明 |
|---|---|---|
| M0 | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` | Task83 merged-SFT 初始化；不是原始 Qwen3-8B |
| M3 | `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` | Task86 M2→GRPO 5-update policy；来源 Task86 M3 preflight |
| M2_POSTHOC_CANDIDATE | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` | Task115 原作业仍失败；Task116/117 事后验收并 CPU merge 的候选 |

三者的 live 文件树必须在任何未来加载前重新核验。本表只固化既有 receipt/preflight 中的身份，不证明当前现场仍然存在或未变化。

## 槽位与评估规模草案

对 24 个任务按冻结顺序使用 `(seed, slot)` = `(311,0)`, `(311,1)`, `(313,0)`, `(313,1)`。共 96 个槽/模型、288 个模型-槽运行。沿用 Task86 H8 上限时，最坏预算为 768 次 generation request/模型、2304 次合计；这只是容量上界，不是启动许可或成本承诺。

候选任务、模型身份及 96 个有序 key 已写入 manifest，选择规则不读取 reward。由于 SIF/初态/Verifier 不可执行，manifest 状态为 `INDEPENDENT_POOL_NOT_READY`、`execution_authorized=false`、`claim_created=false`，不得直接交给生产 runner。

## 阻断项与建议

1. 需由新的独立授权决定是否重建/恢复这些 SIF；本 Task122 和 Task87 既有决定均未授权重建。
2. 环境重建后需对每个 task 重新验证 SIF/source/Verifier 身份、pristine reset 与 reference-positive 契约，并保存完整初始状态摘要；不能沿用旧 reward 作为当前准入结果。
3. 需由未接触答案的独立 custodian 管理 prompt、reference、Verifier 与密钥；因历史暴露，若研究设计要求真正 blind，则应另寻新任务池，而不是将本池改名为 blind。
4. 需逐对审查词面相似候选，并将分析锁定在模型结果揭盲之前。
5. Task121 的 `normalize_key()` 已由 Task122 合同复用；但 Task121 的完整 validator 固定 40 槽，直接调用会拒绝本方案 96 槽。Task122 的 14 项本地 CPU 回归和服务器固定 Python 3.12.14 的 in-memory 合同 smoke 均通过；服务器 smoke 使用 Task121/Task122 两个源码原文（SHA 匹配）、Task121 已保存的 40-key helper 投影及 96 条合成轨迹，没有真实环境或生产 runner。未来生产 runner 必须显式使用该标准化逻辑及匹配槽数的 validator，并在服务器固定 Python 上通过真实 production builder→validator 回归后另行验收。

未达环境准入前，不应开始 3 模型正式能力评估，也不应把旧 DEV40 再包装成独立测试。
