# Task120 PCI 规范化与前置验证报告

## 范围与边界

- 基线提交：`d5e2f0de3a7613fdcd3a095d387a6685bd203bdc`（Task119 最终提交）
- 独立分支：`codex/task120-pci-normalization-dev40-20261021`
- 候选：冻结的 `M2_POSTHOC_CANDIDATE`；本任务不训练、不合并、不改变采样或 Verifier。
- Task119 保持 `PRECLAIM_BLOCKED`；Task118 保持 `FAILED / ONE_SHOT_CONSUMED`。
- Task120 评估 claim 只能在全新真实 vLLM 探针、模型/数据/评估器、资源和路径门禁全部通过后创建。

## 已定位的问题

Task119 探针将 CUDA Driver API 与 NVML 返回的 PCI Bus ID 做大小写折叠后的字符串比较。两者即使代表同一 PCI 地址，也可能因 domain 字段的补零宽度不同而不相等。Task120 不删除 PCI 身份校验，而是将双方解析为 `(domain, bus, device, function)` 四个十六进制数值字段后严格比较。

原始 PCI 字符串、UUID、逻辑序号和解析结果均保存在逐卡证据中。任一身份不匹配时，探针先完成并保存八卡原始清单及逐卡结论，再以失败状态退出；不创建评估 claim。

## CPU 验证

`handoff/task120/tests/test_task120_device_mapping.py` 覆盖：

- `0000:01:00.0` 与 `00000000:01:00.0` 等价；十六进制大小写等价。
- domain、bus、device、function 任一字段不同均拒绝。
- UUID 不同、PCI 字符串无效均拒绝。
- 失败探针仍将八张卡的逐卡证据写入独立 JSON；无模型加载、生成或 claim。
- Task120 分支、基线提交和 deployment runtime SHA 绑定。

Task120 本地 CPU 测试：27/27 PASS；Task119 回归 14/14 PASS；Task118 回归 24/24 PASS。最新 Task120 日志见 `evidence/TASK120_CPU_TESTS_REVISION_08.log`，Task119/118 回归日志见 `evidence/TASK119_REGRESSION_REVISION_04.log` 与 `evidence/TASK118_REGRESSION_REVISION_04.log`；早期日志保留为历史测试快照。此结果不替代当前服务器的资源与评估资格门禁。

## 真实服务器探针状态

真实固定服务器 Python、vLLM 0.9.2 探针已运行一次。子进程返回码为 0，原始 stdout 中的机器结果显示八张 GPU 的 UUID 与完整 PCI 四元组一致，numeric mapping、八卡 capability、PyTorch/vLLM capability 对照、TP4 子集及 UUID 字符串负控制均通过；没有模型加载、生成请求或 Claim。

第一次父 runner 误将该次执行标成 preclaim failure：vLLM 在 JSON 前向 stdout 写入了 platform auto-detection INFO 行，而父层当时仅接受纯 JSON。原始 stdout/stderr、父回执和 `TASK120_PRECLAIM_FAILURE.json` 均保留在服务器 `status/`，未覆盖。

为避免重跑真实探针，Task120 新版 runner 使用独立状态版本，仅离线解析并重新验证已捕获的子进程输出、原始父回执、源码与映射哈希，并重新检查当前资源。revision_02、revision_04 因将探针期间动态显存遥测变化误判为身份变化而阻断，revision_03 因漏导入映射重建函数而阻断；现场均保留。revision_05 对所有映射重建比较统一使用稳定身份字段（含完整 PCI 数值四元组），动态占用仍单独由资源门禁校验；已捕获探针有效期为 6 小时，且 launch 前仍重新检查实时资源和完整映射。此路径不调用 CUDA Driver/vLLM，不重跑探针；若任何原始证据、TTL、模型/评估器/资源门禁不匹配，仍停止且不创建 claim。

探针本身不加载 Qwen3-8B，不调用生成 API。当前 GPU 探针子进程已退出，探针后的快照显示八卡显存为 0 且无 compute PID。只有离线证据重整和新版 fresh preflight 全通过，才允许进入唯一 DEV40 claim 门禁。

## 评估边界

如果唯一一次固定 DEV40 完整运行成功，结果只能表述为已反复观察的 in-pool DEV40 开发诊断，并与历史 M0 20/40、旧 M2 9/40、M3 24/40 做配对比较；不得称为独立泛化结果。未完成 40 槽不得报告完整成功率；评估 claim 一旦消费不得重试、恢复或补跑。
