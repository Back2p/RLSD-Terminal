# Task152｜M0 单次 GPU Canary 资源与身份审查

## 裁定

**`GPU_CANARY_NO_GO`。** Task152 没有启动 GPU、加载模型或调用 vLLM；本任务授权边界也明确禁止这些动作。设备空闲快照不能证明 GPU 独占使用权，且未取得本次 GPU Canary 的单独授权。

## 可用身份资料

Task151 同日只读清单记录了下列冻结模型身份。Task152 没有重新计算这些 live tree 哈希，也没有加载模型：

| 模型 | Task151 冻结 tree SHA256 | 来源/解释限制 |
|---|---|---|
| M0 | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` | Task83 merged-SFT 初始化，不是原始 Qwen3-8B |
| M3 | `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` | Task86 SFT+GRPO；来源证据仍为 PARTIAL |
| M2_POSTHOC_CANDIDATE | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` | Task115 失败后候选、Task116 后验接受、Task117 post-hoc CPU merge；不是标准 SFT completion |

以上摘要是 Task151 快照，不代表本次运行时对当前文件重新哈希或模型可加载证明。首次获批模型启动前必须重新核对模型、tokenizer、chat template 和配置身份。

## 资源观测边界

- 可引用的最近记录：Task152 运行前资源快照约有 8 张 RTX 4090、合计显存 185,760 MiB；当时工具报告的总已用显存为 0 MiB、平均利用率约 0.12%，但没有可审计的 compute-process 清单。该记录是时间点快照，不代表当前状态，也不包含可据以推断独占授权的持有人确认。
- 最近记录的 Docker 根盘可用空间为 51,011,010,560 bytes（约 47.5 GiB），高于当时 44 GiB 警戒线；没有在最终修复后的 Task152 代码上重新跑容器，故不宣称这是当前值。
- 本次未验证 GPU UUID 与授权集合、独占使用权、M0 的 vLLM 实际加载兼容性或 H8/TP4/BF16 的实测显存峰值。Task151 24 槽计划中的 TP4/BF16 等参数只是冻结计划，不是 Task152 的实测资源需求。
- 本次实际容器为 CPU-only、无 GPU device request、`CUDA_VISIBLE_DEVICES` 为空、network none、1 CPU/2 GiB/256 PIDs。

## 后续 Canary 候选上限（不是本次许可）

若另获独立授权，最小 Canary 设计为：仅 M0；工程 Canary index134（不得作为 preliminary 成绩）；最多 1 个完整 rollout、最多 8 次 generation request；不自动重试、不扩到 M3/M2 或 Task151 24 槽。实际 GPU 型号、TP/并行方式和显存上限须基于现场硬件与 vLLM 版本预检后另行冻结，Task152 没有证明 H8/TP4 运行可行。

进入下一次授权审查前的必要条件：

1. 在最新提交 `05887c2` 上完成一次真实 CPU Docker verifier-launch 复验，确认 pytest 真正启动并返回有效合同结果；本次未完成。
2. 重新核对模型、tokenizer、环境镜像和依赖 SHA；实际模型/vLLM 架构兼容仍未验证。
3. 重新核查八张 GPU UUID、显存、compute PID、主机内存、磁盘和输出空间，并确认这次时段的独占使用权；不得从“空闲”推断许可。
4. 明确 exploratory unsigned receipt 的边界。若要声称 `OBSERVED_AUTHENTICATED`，还必须先建立独立生产签发者及信任根；Task152 没有实现。
5. 另行批准具体模型、任务、最大请求数、输出路径和失败/one-shot 规则。

