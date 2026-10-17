# Task85-G0-SamplerFix — CPU test results

测试在 `lh4090-node031` 的 Task83 虚拟环境中执行，Python 3.12.14，`CUDA_VISIBLE_DEVICES=`、`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`、`PYTHONDONTWRITEBYTECODE=1`，使用 `python -B -m unittest discover`。没有加载 Qwen 权重、初始化 CUDA/Ray、调用模型或执行真实 rollout。

## 结果

| Suite | 结果 |
|---|---:|
| Task84-R2a accepted regression | 64/64 PASS |
| Task85 preflight composition + SamplerFix | 23/23 PASS |
| **Combined** | **87/87 PASS** |

最终字节版本重跑耗时：Task84-R2a 64 项 0.129 s；Task85 23 项 0.883 s。

另做一次不计入以上测试数的真实数据 model-free integration check：读取冻结 Task83 Parquet（SHA256 精确匹配）、加载本地 Qwen tokenizer（仅 tokenizer 文件）及实际 `ModeAwareTokenizer(current_thinking)`，构造 20 行 `PromptDataset` 并由 production sampler/StatefulDataLoader 形成两批。B0/B1 各为相同冻结顺序的 4 个任务，4 个逐 task canonical 输入 SHA256 一致；无模型权重加载、CUDA 初始化或模型调用。

实际运行 Task84-R2a：

```text
CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<isolated Task85 composed source> \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -B \
-m unittest discover -s handoff/task84-r2a/tests -q
Ran 64 tests ... OK
```

实际运行 Task85 suite：

```text
CUDA_VISIBLE_DEVICES= HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=<isolated Task85 composed source> \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -B \
-m unittest discover -s handoff/task85-final-preflight/tests -q
Ran 23 tests ... OK
```

`num_workers=8` 的 CPU DataLoader 测试出现 Python “fork after multithreading” `DeprecationWarning`，但两个批次顺序/数量断言通过；这是测试进程模型的警告，不是生产 GPU 行为验证。

## 覆盖范围

Task85 新增 sampler tests 覆盖：

1. 生产 `PromptDataset` + `RayPPOTrainer.build_dataloader()` + `StatefulDataLoader` 返回冻结顺序的两个 4-task batch；第二批同序且无第三批。
2. B0/B1 每 task 输入 canonical hash 相等；实际 frozen parquet/hash/Task83 tokenizer CPU 预检通过。
3. 非诊断模式仍由生产 loader 建立随机 shuffle sampler。
4. manifest hash、status/schema、B0/B1 task/order、task ID 缺失/重复/不存在时 fail-closed。
5. 输入在初始化后发生变化时 attestation 拒绝。
6. 诊断环境变量必须同时通过既有 Task84 guard 和显式 manifest SHA binding；默认关闭。
7. 生产 generator 的 CPU fake env/engine 路径为 B0/B1 分别创建并 init 环境，UID 不相交；预算拒绝 UID 复用。
8. B1 的代码边界在 reward postprocess 前退出；不会进入训练评分或第二次更新。最终导出 hook仍按 Task83 外层 trainer 的既有语义触发，SamplerFix 不改变它。

旧 Task84-R2a 的 64 项继续覆盖其原有 G1/G2 fail-closed、Action Span、概率校验、worker 接线、更新与同步证据边界。23 项 Task85 suite 内包含既有 5 项 Task85 source-composition/manifest 测试和本轮 sampler 集成测试。

## 不可由这些测试推出的结论

CPU 测试不能证明实际 Qwen3-8B rollout、真实 SIF 环境执行、真实 tokenizer 的 GPU/vLLM 采样、FSDP/NCCL、一次真实 optimizer 应用、参数变化或真实 policy→vLLM resident-weight 同步。Task85 的真实计数仍为 0；没有 GPU authorization/claim/run root。
