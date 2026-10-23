# Task151｜准入裁定

## 结论

| 问题 | Task151 结论 |
|---|---|
| 修复后的 Pristine 分类合同可否作为下一次资格工程基线？ | **可以，CPU 工程基线通过。** 全通过 Pristine 被拒为合法负例；role/operation 词汇为封闭集合；Task149 现有合法映射保留。未来仍需针对各任务重新冻结策略与跑完整 Claim 前门禁。 |
| 真实回执生产接线是否足以采集可信真实轨迹？ | **不可以。** Task150 只证明真实组件代码可用合成推理/环境 fixture 产生 unsigned capture；当前没有 production producer 注册、隔离 signer/key、独立 verifier 信任根。 |
| 三个模型身份是否可验证？ | **文件树/config/tokenizer 当前快照均与冻结身份匹配。** M0 是 Task83 merged-SFT；M3 文件树现已按 Task86 算法复核匹配，但训练来源仍 PARTIAL；M2 是 Task115/116/117 的 post-hoc candidate，不是标准 SFT completion。 |
| 两环境 preliminary pilot 是否已能启动？ | **NO-GO。** 24-key 协议已冻结、builder/validator 通过 CPU 合同测试，但 Claim、模型加载、GPU、真实环境执行均未授权；`OBSERVED_AUTHENTICATED` 仍被硬拒绝。 |
| 是否启动了新的 Claim / 模型评估？ | 没有。Task151 创建正式环境 Claim：0；加载模型：0；GPU 使用：0；Docker build/run：0；正式模型评估：0。 |

## 单独申请 preliminary GPU pilot 前的准入清单

1. **生产来源认证**：独立登记的 generation、environment、Verifier producer；隔离生产 signer；只读、版本化、可撤销的 trust registry；Task146/151 validator 从信任根验证签名。fixture 密钥必须维持 `FIXTURE_ONLY`，验证器不能自签。
2. **生产执行链集成**：真实 vLLM 推理→Stage0A→环境 action/observation→独立 Verifier→closeout 的同槽证据闭环；一条 synthetic 流程不算真实轨迹。Task151 preliminary schema 要在新授权版本中接入，不得篡改 Task122/Task146 完整合同。
3. **模型启动前核验**：三份 live tree/config/tokenizer SHA 在启动前重算；Task86 的 M3 算法明确使用；检查本地加载/vLLM 架构兼容、显存及磁盘资源，但须在单独批准的 model-load/GPU 探针范围内完成。M3 PARTIAL 和 M2 post-hoc 限制保留在结果解释中。
4. **环境与 GPU 运行门禁**：两环境镜像、Verifier、挂载和独立实例按协议重核；明确 GPU UUID 独占权、显存/内存/磁盘、运行时版本及资源持有人；不以设备空闲推断授权。
5. **正式实验授权**：Supervisor/用户另行批准 GPU pilot 的任务、槽位、最大 generation 请求数、失败/缺失规则、输出路径及 one-shot 语义。当前 24-key 协议为不可启动草案；若修改任何参数或执行顺序，必须在任何输出前冻结新版本。

在上述事项完成前，只能继续 CPU 工程准备或经授权的只读核验。不能将合成 24 条记录、Task120 DEV40 或环境资格 reward 当作 preliminary 模型比较结果。
