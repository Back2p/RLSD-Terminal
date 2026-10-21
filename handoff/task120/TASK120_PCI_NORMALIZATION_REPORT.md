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

Task120 本地 CPU 测试：24/24 PASS；Task119 回归 14/14 PASS；Task118 回归 24/24 PASS。完整日志分别见 `evidence/TASK120_CPU_TESTS.log`、`evidence/TASK119_REGRESSION_TESTS.log`、`evidence/TASK118_REGRESSION_TESTS.log`。此结果不证明服务器 GPU、真实 vLLM 或 DEV40 已通过。

## 真实服务器探针状态

状态：`PENDING_SERVER_PROBE`。

只有使用冻结服务器 Python 与 vLLM 0.9.2，在同一新鲜 Task120 根目录中完成真实探针，并确认八张 GPU UUID、四字段 PCI 身份、数值映射、capability、PyTorch/vLLM 对照、TP4 子集、UUID 负控制以及探针后资源释放，才可进入 claim 前评估门禁。

探针不加载 Qwen3-8B，不调用生成 API。失败时必须保留 `TASK120_DEVICE_PROBE.json` 和原始 stdout/stderr，并停止在 `PRECLAIM_BLOCKED`。

## 评估边界

如果唯一一次固定 DEV40 完整运行成功，结果只能表述为已反复观察的 in-pool DEV40 开发诊断，并与历史 M0 20/40、旧 M2 9/40、M3 24/40 做配对比较；不得称为独立泛化结果。未完成 40 槽不得报告完整成功率；评估 claim 一旦消费不得重试、恢复或补跑。
