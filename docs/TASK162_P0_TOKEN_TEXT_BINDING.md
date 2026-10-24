# Task162-P0：vLLM 文本与采样 Token 绑定修复

## 裁定状态

- 修复代码：`7af3983b8876427a6a16a771aab8f3c07f531e68`
- 新训练配置：已生成，SHA256 `260f6b85d60e1e3c9fb6c0a8eb17eb10f9a627a7bb3dcb83fb16faf2f3431df5`
- Task162 独立身份：`task162-c-hindsight-rlsd-seed17-five-updates`
- 生产 Trainer 启动检查：`PASS`
- Task162 完整 Runner preflight：`NOT_COMPLETED`，不等同 `PRECLAIM_PASS`
- GPU、模型加载、Claim、RUN_STARTED、one-shot：均未启动/创建

## Task161 证据与根因边界

Task161 的实际首错发生在 `env.step()` 之后：本地 tokenizer 对原始采样 Action IDs 的解码文本与 vLLM 返回的 completion 文本不相等，因此绑定校验抛错。此前五条 action journal 记录了真实环境副作用，但没有保留 sampled token IDs、`finish_reason` 或 `stop_reason`。trainer log 与 journal 也没有保存首个差异位置或差异片段。

因此当前能确认的是“本地重解码严格相等合同失败且检查过晚”；无法从封存证据判断属于 stop 字符串处理、特殊 Token detokenization、tokenizer 差异还是实际 ID 错配。没有将 mismatch 归因于其中任一类，也没有重建缺失样本。

只读历史身份核验结果：Task161 配置仍为 `d28fc958e6dd606d711f6b48d2587da228a87531f110f2d2b53d236de3e3013f`；Claim、消费标记、RUN_STARTED、结果和 trainer log 的哈希与本次核查记录一致，未修改。

## 修复合同

新 schema：`task162_vllm_completion_text_token_pair_v1`。

捕获层从同一个 vLLM `CompletionOutput` 取回 `text`、原始 `token_ids`、completion index、vLLM 版本以及 finish/stop reason，并绑定该次真实 prompt token IDs 和 sampling parameters 的哈希。接收环境动作前，生产循环再次核对这些身份、completion 文本与原始 ID 哈希；不再要求另一份本地 tokenizer 必须逐字复现 vLLM 的后处理文本。

Student 与 Teacher 的训练目标仍是原始 sampled token IDs。TermiGen 收到配对捕获的原始 completion 文本；其解析出的裸命令只用于环境执行/后续历史，不会覆盖原始文本或训练目标。未知来源、缺字段、prompt/采样参数/文本/ID 改变仍 fail-closed。绑定校验现在先于 `env.step()`，所以无效绑定不会触发环境副作用。

## 验证结果

- Task162 定向测试：`13 passed`。在服务器 Python 3.12.14、vLLM 0.9.2 与 Task117 Qwen3 tokenizer 上运行；包含 stop string、EOS 特殊 Token、原始 Student/Teacher target 保持及四类身份错配拒绝。该测试构造了真实 vLLM `CompletionOutput` 类型的 fixture，没有启动 vLLM 推理引擎。
- 受影响历史回归：`74 passed, 2 deselected`。两项被排除的 Task159-P2R-E1 测试依赖未包含在新 checkout 的历史生成配置；未以替代 fixture 声称通过。
- 首次未排除的回归调用中，两项失败均为上述历史配置文件缺失，非 Task162 断言失败；随后按明确名称排除并重跑，其余 74 项通过。
- `py_compile` 与 `git diff --check`：通过。
- Task162 resolved-config 经真实 Trainer `--startup-check`：通过；使用固定服务器 venv、真实 Trainer cwd/PYTHONPATH、Apptainer helper。回执报告 `ray_initialized=false`、`cuda_initialized=false`、`model_loaded=false`，短 IPC 路径最大 91 bytes。
- 完整 `task162_c_train_runner.py --preflight-only` 在重新计算模型树 SHA 时因共享数据盘权重分片读取长时间停滞，本进程在 Claim 前被中断。进程读到权重文件约 369 MB 后处于磁盘页等待；未到达资源快照或启动检查阶段。Task162 Claim、RUN_STARTED、消费标记、训练结果均不存在。

## 新身份与后续命令

训练科学协议未变：Task117 M2_POSTHOC_CANDIDATE、Task86 TRAIN10、Seed 17、Hindsight + RLSD、最多 5 次 optimizer updates / 80 rollouts、原冻结训练参数。配置仅增加版本化 vLLM 文本/Token 绑定，并分离 Task162 的 run ID、路径和 source bindings。

以下是供未来单独批准后使用的命令模板；本次没有签发 Task162 执行授权，因此不得运行：

```bash
cd /mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024/code_7af3983b8876427a6a16a771aab8f3c07f531e68 && \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python \
scripts/task162_c_train_runner.py \
--run-once \
--config /mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024/artifacts/TASK162_C_HIERARCHICAL_SEED17_RESOLVED_7af3983b.json \
--manifest /mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024/artifacts/TASK162_C_CONFIG_MANIFEST_7af3983b.json \
--expected-commit 7af3983b8876427a6a16a771aab8f3c07f531e68 \
--authorization-record /mnt/data/ywj/task162_c_hindsight_rlsd_seed17_20261024/artifacts/TASK162_C_GPU_AUTHORIZATION_7af3983b.json
```

运行前仍需完整 Runner preflight 成功、重新确认资源与数据盘状态，并由适当授权人对 Task162 新身份另行批准。Task161/160 的授权与 Claim 不可复用。
