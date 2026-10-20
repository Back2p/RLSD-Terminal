# 原始 Qwen3-8B 冻结 DEV40 评估

**状态：`BLOCKED / NOT EVALUATED`。** 本次在执行前身份门禁处停止；没有创建评估 claim，也没有启动 vLLM、模型生成或 Verifier 轨迹。结果不是 `0/40`。原始 BASE 的成功率及与 M0/M2/M3 的配对矩阵仍未知。

## 任务与冻结对象

- 目标：只评估未经过本项目 SFT、merged-SFT、GRPO 或 Hindsight 的原始 `Qwen/Qwen3-8B`；不训练、不重试，不修改或重渲染周会 PPT。
- 官方模型身份：`Qwen/Qwen3-8B`，revision `b968826d9c46dd6066d109eabc6255188de91218`；[官方模型 revision](https://huggingface.co/Qwen/Qwen3-8B/tree/b968826d9c46dd6066d109eabc6255188de91218)。Task83 冻结授权将该模型来源路径绑定为 `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`，预期 payload SHA256 为 `cae49fa86b080451b37869489e3d0df9ec694140746818afe7df02b62fd98535`。本次执行在重新逐文件验证 payload 前即停止；该 payload SHA 不应误读成本轮已完成的全量复验结果。
- 评估 manifest：`/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json`，SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`，冻结顺序为 10 个任务 × `(311,0),(311,1),(313,0),(313,1)`，共 40 个唯一槽位。
- 计划复用 Task86 evaluator harness SHA256 `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4` 与 N20 evaluator core SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`。原始模型权重是唯一计划替换项。
- 运行器 SHA256：`8b4429550138198309e5471772d0f8d9a716d9aa0921d122375b9153f91051c7`。

## 阻断证据

2026-10-20 02:00:10 UTC（北京时间 10:00:10）服务器资源快照：8 张冻结 UUID 的 GPU 均为 `0 MiB`；compute PID 查询为空；可用主存 `526,336,032,768` bytes，可用磁盘 `730,210,553,856` bytes。评估 Python 环境另行确认 `torch.cuda.is_available() == True` 且可见 8 张卡。服务器上存在一个运行中的 `verl` 容器，但未进入、停止或修改该容器；GPU compute PID 为空。

失败发生于 Task86 运行时准备返回之后、Task101 自身 preflight 文件及 claim 创建之前：

```text
GateError: Task86 runtime preparation returned a different manifest identity
```

根因是身份摘要口径比较错误，不是冻结 manifest 内容不一致。Task86 harness 的 `report["evaluation_manifest_sha256"]` 是对重建后的 manifest 做 `canonical_sha(eval_manifest)`；冻结文件常量 `abe545…` 则是 manifest 文件原始字节的 SHA256。运行器把这两个不同口径的摘要直接比较。单独的重建 manifest 与冻结 JSON 对象相等检查已经先行通过，但后续的摘要比较错误地阻断了 preflight。

这项门禁失败必须按 Issue #20 的 fail-closed 要求处理。没有据此放宽门禁、重跑、创建 claim 或启动评估。

## 本次实际计数与现场

| 项目 | 本次观测 |
|---|---:|
| Task101 claim | 未创建 |
| `RUN_STARTED` / run root / summary / trajectories | 均不存在 |
| 生产模型权重加载 | 0 |
| 模型生成调用 | 0 |
| 完成评估轨迹 | 0 |
| optimizer updates | 0 |
| DEV Verifier 评估 | 0 |

独立 Task101 目录中仅留下两份原样复制的 Task86 model-free attestation：`CPU_PREFLIGHT.json` 和 `MODEL_FREE_VERIFIER_PROBE.json`。运行器副本保留在服务器 `/mnt/data/ywj/task101_raw_base_dev40_20261020_launcher.py`；未删除任何现场文件。

## 结果表与配对分析

| 模型 | 冻结 DEV40 | 相对 M0 | 与原始 BASE 的逐槽比较 |
|---|---:|---:|---|
| 原始 Qwen3-8B | **NOT EVALUATED** | 未知 | 未知；无 40 个原始 BASE 结果 |
| M0：Task83 merged-SFT 初始化 | 20/40（50%） | 基线 | 不适用 |
| M2：额外 Terminal SFT | 9/40（22.5%） | -27.5 pp | 不适用 |
| M3：SFT + GRPO | 24/40（60%） | +10 pp | 不适用 |

M0/M2/M3 是已封存的同一 Task86 40 槽结果；本次没有生成可与它们逐槽配对的原始 BASE 数据。不能填造 `both/raw-only/model-only/neither` 计数，也不能把未运行记成失败。

## 后续边界

最小代码层面的摘要修正方向是：继续独立验证冻结文件 SHA 与重建对象相等；另将运行时报告摘要与 `canonical_sha(frozen_manifest_object)` 比较，而不是与冻结文件字节 SHA 比较。此修正没有在本次执行中实施或复验。

Issue #20 要求预检失败即 `BLOCKED`，且本任务明确限制只评估一次、不重试。因此当前授权下停止于此；若仍需取得原始 BASE 的 DEV40 分数，须先由用户/研究负责人明确决定是否为修正后的独立 preflight 与唯一评估重新授权。当前可报告的结论仅是：**原始 Qwen3-8B 的 Task86 DEV40 成绩仍未知。**
