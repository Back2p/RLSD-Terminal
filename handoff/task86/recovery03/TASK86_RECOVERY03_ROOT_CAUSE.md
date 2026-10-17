# Task86 Recovery-03：FSDP-v1 根因核查与隔离修复

日期：2026-10-18（Asia/Shanghai）
范围：仅核查 Replacement-02 的首个模型 forward 失败，并准备一次 Recovery-03 SFT；不改变数据、训练目标或科学超参数。

## 裁定

根因状态为 **PROBABLE（高度匹配，未达到 CONFIRMED）**。服务器实际安装的 Transformers 4.53.0 源码走到与上游报告相同的 delayed FSDP-v1 prepare 分支；后续赋值会把 `self.model`/`self.model_wrapped` 指回旧的局部模型引用。Replacement-02 的错误发生在 Qwen embedding 的首个 forward，症状与该路径吻合。但该 attempt 没有保存 rank 5 的完整 traceback，也没有保存当时的 FSDP 插件状态，因此不能仅凭 `'weight' must be 2-D` 将该推断写成已确认根因。HF issue #39619 报告了 Transformers 4.53.0 的相同症状；PR #39617 提出相应的一行赋值修正，目前是上游提案而非已合并修复：[Issue #39619](https://github.com/huggingface/transformers/issues/39619)，[PR #39617](https://github.com/huggingface/transformers/pull/39617)。

## 本机/服务器证据

- 服务器：`lh4090-node031`；Python `3.12.14`、Transformers `4.53.0`、Torch `2.7.0+cu128`、Accelerate `1.8.1`。
- 实际导入文件：`/mnt/data/ywj/rlsd_terminal_runtime08/venv/lib/python3.12/site-packages/transformers/trainer.py`，原文件 SHA256：`59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2c4f0603ac165218fd7812d`。
- 源码路径：`Trainer._inner_training_loop` 先用 `self.accelerator.prepare(self.model)` 完成 delayed prepare，之后 FSDP 分支又执行 `self.model = self.model_wrapped = model`。旧局部 `model` 未替换时，后一次赋值可覆盖已准备的包装器。Accelerate 在 `FSDP_VERSION` 未指定时默认为 v1；本次候选运行显式固定 `FSDP_VERSION=1`，并在实际 worker import 时再次核验。
- Replacement-02：8 个 rank 均记录模型加载成功；进入首个模型 forward 后 local rank 5 报 `'weight' must be 2-D`；事件记录未显示 `trainer_log`/`train_end`，所以可证实 optimizer updates 为 0、没有有效 SFT 模型。完整 rank traceback 未保留，是本次根因分类仍为 PROBABLE 的主要限制。
- Attempt-01 与 Replacement-02 的 claim、preflight、closeout/event 哈希由 Recovery-03 runner 逐项绑定并验证；两次现场均保持原样，不复用其权重、claim 或输出目录。

## 最小隔离补丁

不修改共享 venv、不覆盖 Task83 历史资产。仅复制当前安装的 Transformers 包到 Task86 独立 `runtime/recovery03/python_overlay/`，在 `trainer.py` 将 delayed prepare 语句从：

```python
self.model = self.accelerator.prepare(self.model)
```

改为：

```python
model = self.accelerator.prepare(self.model)
```

这样后续原有的 `self.model = self.model_wrapped = model` 会继续使用 prepared wrapper。训练配置、模型、LoRA、数据、seed、batch、学习率、optimizer、epoch 和 17 次更新预算保持冻结。

- 补丁文件 SHA256：`8eed6017af279f169270889a13daecb4aac9a10178a16497db0d82e34660d9ee`
- 隔离 patched `trainer.py` SHA256：`5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88`
- 隔离 Transformers 包源码 inventory SHA256：`6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912`

## Model-free 定向回归

CPU 测试使用真实导入的 Transformers `Trainer._inner_training_loop`，替身仅用于模型、Accelerator 和 optimizer；测试跟踪真实训练循环，在首个 forward 前停止。它验证：

1. 基线与 overlay 源码仅有上述单行变化；
2. delayed prepare 返回的 wrapper 同时保留在局部模型、`trainer.model` 和 `trainer.model_wrapped`；
3. 旧的未包装引用会被负向断言拒绝。

服务器 pinned Python 环境定向测试结果：**3/3 PASS**。这只证明所选 Python 代码路径的对象引用关系，不证明真实 FSDP/NCCL、Qwen forward 或 SFT 可训练。

## 执行边界与尚待门禁

Recovery-03 使用全新的授权、preflight、claim 和 run root；禁止 resume/retry/Recovery-04。启动前必须由同一 pinned venv 完成完整 model-free preflight，并重新检查 8 张 GPU、RAM、磁盘、冻结输入、旧 attempt 哈希及隔离导入身份。任何一项失败则不创建 claim、不启动模型。claim 一旦创建，之后失败即封存，不重试。

本报告形成时尚无 Recovery-03 claim/run root；模型加载、forward、generation、optimizer、评估计数均为 0。GPU 状态和 preflight 以紧邻执行前写入的服务器证据为准。
