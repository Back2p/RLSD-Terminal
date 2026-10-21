# Task111：SFT-only torchrun 初始化阻断修复

## 裁定摘要

**`ROOT_CAUSE_VERIFIED_AND_FIXED`（CPU/Gloo 集成范围内）。** Task110 的真实 SFT-only worker 在真实两 rank `torchrun` 子进程中，因默认进程组尚未初始化而在模型加载前失败。Task111 将唯一初始化责任放到通过输入、run-start、claim 和运行时绑定校验后的 SFT worker；固定版 Accelerate/Transformers 随后消费已初始化的默认进程组。

修复后的真实 worker 已在两 rank CPU/Gloo `torchrun` 中越过“进程组已初始化”门禁、确认 rank/world 并完成 collective。测试随后在明确的 CPU-only 安全门处停止，未加载模型。**这不等于 8 卡 NCCL/FSDP 或真实 SFT 已验证。**

## 基线与根因证据

- Task111 工程基线：`048ba28b068f396bce15814623c27c998001508b`。
- Task110 原代码复现 checkout：`ba7e99a2765b010c44c2e09bd796e1525531067f`，固定服务器 Python 环境。
- 固定环境：Python 3.12.14、PyTorch 2.7.0+cu128、Accelerate 1.8.1、Transformers 4.53.0。
- 原入口实际运行在 `torch.distributed.run` 创建的两个 rank 中；两边均观察到 `WORLD_SIZE=2`，但 `dist.is_initialized()` 为 false，随后复现原错误 `Task98 SFT requires initialized eight-rank torch.distributed`。模型加载器未调用。原始 rank 日志见 [baseline torchrun 日志](evidence/TASK111_TORCHRUN_baseline_worker_1792552784579209657.log)。
- 固定版 PyTorch `torch/distributed/run.py` SHA256：`1aed399471b08b12c536def56553a6dfe53be234a52e0df48df325c6477f7e8c`。torchrun 启动 rank worker；其文档示例将 `dist.init_process_group()` 放在训练程序中，而不是由 launcher 代调用。实际两 rank 复现是本结论的执行证据。
- 固定版 Accelerate `accelerate/state.py` SHA256：`36904a650027d45b2b5550b48ffb3f26872b55af9758f400c70a20e9cc0dbf0e`。第 228–233、273–274 行仅在 `not torch.distributed.is_initialized()` 时调用初始化；但旧 worker 在构造 Trainer/Accelerator 前已失败，Accelerate 无机会履行该分支。
- 固定版 Transformers `transformers/trainer.py` SHA256：`59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2f0403ac165218fd7812d`。Trainer 后续通过 `self.accelerator.prepare(...)` 准备模型/优化器；因此初始化责任明确为：**SFT worker 在模型/Trainer 初始化前创建默认组，Accelerate 复用已初始化组，不重复创建。**

## 修复行为

修改位于 `handoff/task98r/runtime/task98_sft_executor.py`：

1. 在创建进程组前，仍先校验八 rank 环境、run-start、冻结输入、SFT-only claim、完整源码/依赖绑定及输出目录独占条件；模型加载继续位于这些检查之后。
2. 新增唯一初始化函数：校验 rank/local-rank/world；拒绝未知的预初始化进程组；CUDA 路径先 `set_device(local_rank)` 再以 NCCL 和 `env://` 初始化；无 CUDA 时仅为 CPU 集成测试使用 Gloo。
3. 初始化后重新核对组内 rank/world。初始化失败时销毁本函数刚创建的组；worker 通过 `try/finally` 只销毁自己拥有的组。
4. Gloo 进入 worker 后会在模型加载之前触发明确的生产拒绝：`Task98 production SFT worker requires CUDA/NCCL; CPU/Gloo is test-only`。这防止 CPU 测试路径被误当成生产训练。
5. 发现外部已有进程组时 fail-closed，不重复初始化，也不销毁不属于本 worker 的组。

Task98 的数据、M0、seed、34 次更新、优化器、学习率、LoRA、world size、claim 合同及 one-shot/no-retry 语义均未改变。

## 身份与 SHA256

- Task111 代码测试基线：`8e37545fe84ec09e331b43011193a610d006914e`。其后本交付仅增加报告、测试日志和哈希清单；未再改运行时代码。
- SFT runtime 13 文件合同 bundle SHA256：`d8480e859f1f2cbeef0afe4b25a73b853276e8c041b921f59a234482937b49a7`。
- 修复文件 `task98_sft_executor.py` SHA256：`f119bcd00ee2dbf1f57909cf65fd887f936542f01cb39edf130661accdb52fee`。
- 13 个合同文件逐文件摘要及本交付证据摘要见 [SHA256SUMS.txt](SHA256SUMS.txt)。

后续如获准真实执行，必须绑定最终交付 commit 的完整 SHA、这组 runtime bundle、冻结依赖与配置；不得沿用 Task110 旧 claim 或仅凭本报告启动。

## 结果边界

Task111 使用合成输入、临时目录、合成 claim/run-start 校验器和模型加载 tripwire。未创建生产训练 claim/run root；未加载 Qwen3-8B、未调用 GPU/NCCL、未训练、未 merge、未做评估。真实 8-rank NCCL/FSDP、GPU 资源独占、实际 optimizer apply 和模型产物仍待单独的生产前门禁与授权。
