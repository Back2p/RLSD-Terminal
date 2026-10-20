# Task105：pinned SkyRL CPU 联调报告

## 结论

Task105 的授权范围内 CPU 联调通过：本机与服务器固定 Python 环境均为 **31/31 PASS**。测试直接导入并执行冻结 SkyRL 源码中的 `SkyRLGymGenerator.agent_loop()`；模型推理由 fake client 替代，TermiGen 由合成 adapter 替代。

这不是生产 rollout 通过。真实 Ray actor/task 调度、真实 tokenizer、真实 TermiGen SIF、真实隐藏 Verifier、Qwen 模型和 GPU 均未运行；Task103 总体准入仍是 BLOCKED，Task106 未获授权。

## 身份与运行环境

- Task105 分支基于 Task104 验收提交 `071b19e5bed7384a8a704e4fa83dcccdd3474879`。
- SkyRL 冻结提交：`fc591709e31e215c0147db748cb03208bb1c9e8b`。
- 上游文件：`skyrl-train/skyrl_train/generators/skyrl_gym_generator.py`。
- 上游文件 SHA256：`1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b`。
- 服务器固定解释器：`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`，Python `3.12.14`。
- 服务器实际导入路径：`/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train/skyrl_train/generators/skyrl_gym_generator.py`；现场 SHA 与上游冻结 SHA 一致。
- 服务器依赖只读核查：Torch `2.7.0+cu128`、Ray `2.44.0`、OmegaConf `2.3.0`、NumPy `2.2.6`、tqdm `4.67.1`。真实 `skyrl_train.generators.skyrl_gym_generator` 可在该环境导入；`terminal_rlsd.termigen_skyrl_env` 也能解析到 Task83 运行时源目录。

服务器 31 项测试在新建目录 `/mnt/data/ywj/task105_cpu_integration_20261020_01` 中执行。该目录只放 Task105 的源码副本、测试、补丁和 pytest 日志；未触碰旧实验资产。服务器不能直连 `raw.githubusercontent.com`，所以远端测试通过 `TASK105_PINNED_SKYRL_SOURCE` 指向已有缓存的 pinned 源文件，并再次在测试中校验其 SHA256；不是跳过上游身份校验。

## 实现变更

Task104 原补丁会在 `env.close()` 后、SkyRL 尚未构造完最终 response IDs / loss mask / prompt IDs 时写入 `episode_ended`。Task105 取消这个过早终态；完成标记现在位于 generator 完成 token 化、EOS 处理和长度截断之后，且包含三个返回数组的长度和 SHA256。新事件名为 `generator_result_completed`，语义是“生成结果已组装并返回”，**不表示任务成功或 Verifier 通过**。

完成事件另记录 `environment_done` 和 stop reason，因此 `length` 可以是已构造完成的 generator result，同时仍明确 `environment_done=false`。发生 inference、environment step 或 conversation 结果 token 化异常时记录 `generator_result_aborted`（仅记录阶段和异常类型，不记录异常消息）；不能写入 completed。其他未捕获的后处理异常也不会写出 completed，因此 receipt 仍可识别为不完整。

Task104 的 fail-closed 顺序保持不变：请求模型前持久化实际请求；environment feedback 持久化失败时异常向上传播，SkyRL 不会发起下一轮 inference。测试另外确认 action/feedback 写入错误不会伪装为完整 episode。

## 真实 agent_loop 路径覆盖

测试夹具下载或读取 SHA 固定的原始 SkyRL 文件，在临时 checkout 中依序应用 Task104、Task105 两个补丁，再通过 `importlib` 加载该文件并调用真实 `agent_loop()`。SkyRL 的模型/分布式依赖在联调测试中由轻量模块替身提供；generator 方法本身不是模拟循环。

- Conversation 输入：receipt 中记录的 observation 与工具反馈一致；它也逐项等于真实传给第二轮 fake inference 请求的新增 conversation 内容。
- Token-ID 输入：下一轮 token IDs 由初始 prompt、TermiGen parser 产生的 `postprocessed_action` 及持久化 observation 构造；第二轮实际请求与 receipt 的 `model_input` 完全相同。
- 正常结束：completed 事件在最终 response/loss-mask/prompt 数组确定后出现，哈希和返回值一致。
- Length stop：记录 `termination_reason=length`、`environment_done=false`；不会把它当作验证成功。
- inference、environment-step 和最终 tokenizer 异常：记录 aborted，不出现 completed。
- 关键 feedback 写入失败：第二轮 inference 调用数仍为 0，失败 receipt 不会被认定为完成。

合成 verifier 只用于测试生命周期和记录字段，未读取或模拟任何真实隐藏断言；其 synthetic 标记保留在 receipt 中。

## 验收与边界

本机命令：

```sh
CUDA_VISIBLE_DEVICES='' uvx --python 3.12 --with pytest==8.4.1 pytest -v \
  tests/test_interaction_recorder.py \
  tests/test_termigen_skyrl_env.py \
  tests/test_termigen_env.py \
  tests/test_task105_pinned_skyrl_agent_loop.py
```

服务器使用同一测试集和固定解释器，并由 `TASK105_PINNED_SKYRL_SOURCE` 指向上述 SHA 匹配的本地缓存。两端最终均为 31 passed。完整原始日志见 `evidence/`。

服务器首次在线抓取 pinned 源码时遭遇连接重置；没有因此放宽 SHA 校验。测试增加了可选的本地 pinned-source 输入，远端复跑从缓存读取并经同一 SHA 检查后通过。

仍为 UNKNOWN / PARTIAL：

1. 实际 Ray 子进程与生产完整 Python import graph 中的运行行为；本次仅单进程 CPU 调用 generator，另做真实依赖模块导入。
2. Qwen tokenizer 特殊 token、实际 offsets 与真实 response 序列化。
3. Apptainer/SIF 生命周期、真实工具输出及隐藏 Verifier receipt。
4. GPU/NCCL/vLLM、真实模型采样、训练和评估。

因此 Task105 的结论仅为 CPU 实现/接口联调通过；不得据此放行真实容器、GPU、训练或评估。建议交 Supervisor 审查后，再单独裁定 Task106。
