# Task86 GRPO TemplateFix 单次运行失败封存（2026-10-18）

## 结论

本次是**启动阶段工程失败，不是 GRPO 方法效果结果**。新的 TemplateFix one-shot claim 已消费，Task86 授权要求 claim 后失败即封存停止；不重试、不 resume、不再 dispatch，也不创建新 GRPO 授权。

Task86 已完成的 M0/M2 固定评估结果保留为独立结论：相同冻结 40-slot manifest（SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4)）上，M0 为 20/40（50.0%），M2 为 9/40（22.5%），配对转移为两者成功 9、仅 M0 成功 11、仅 M2 成功 0、两者失败 20；M2−M0 = −27.5 个百分点。单次固定 Task86 in-pool holdout，不能解释为外部泛化或显著性结果。

## 本次 one-shot 身份与边界

- Supervisor 条件授权：GitHub Issue #1 comment [6240586357](https://github.com/Back2p/RLSD-Terminal/issues/1#issuecomment-6240586357)
- 授权提交：`f77e598362e8bf7213271f2ef8afd9fc61620597`
- 授权文件：`handoff/task86/recovery03/TASK86_GRPO_TEMPLATEFIX_AUTHORIZATION_20261018.json`
- 授权 SHA256：`4fb6b9fa8f11e79d4ca7b7e197ceb748d4cda8a8a752de7d57ee22574164c467`
- 执行计划 SHA256：`8fc29bdb8d29885656f35c9d7e73e7e2f7d31e4df9ee692e3a68daf41006ea1c`
- 新 run root：`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_templatefix_20261018`
- claim：`CLAIM_CONSUMED`；claim SHA256：`638ac84876e2c5477958c5c3e46262eb85a9ed7f21d6d3b0e856c5e2c90662fb`
- 目标：M2 初始化、pure GRPO、seed 17、H8、10 个冻结训练 task、5 次 optimizer update、80 条 fresh rollout；无 critic/teacher、无 endpoint、无 retry/resume。
- 实际：0/5 optimizer updates，0 条 rollout；本次不产生 M3。

## 失败证据

worker PID 2221805 在 2026-10-18 00:25 UTC 记录 `WORKER_EXITED_WITH_EXCEPTION`。Task83 trainer 的真实 Ray task PID 2229572 在 `turn_credit_pilot_train.py` 的 `_setup_trainer()` → `get_generator()` 路径中失败：

```
RuntimeError: Qwen3 Stage-0A assistant-token mask template is unavailable
```

异常位置为 frozen Task83 trainer 行 2043；调用链在行 2011 创建 generator，早于 trainer 构造、rollout 与 optimizer。该错误与已授权修复目标相同，说明 CPU 预检的通过不足以证明生产 Ray 子进程中的 template selector 已修复。

其后 vLLM 清理路径在 `skyrl_train/inference_engines/vllm/vllm_engine.py:124` 报：
```
AttributeError: 'Worker' object has no attribute '_model_update_group'
```
并出现 worker segfault。这是初始化失败后的清理异常；现有栈不支持将其视为首要根因。

## 最可能的工程缺口（强证据，仍非直接远端 selector 采样）

1. `task86_grpo_runner.py::_worker_bootstrap` 在 Task86 runner/driver PID 2221805 内安装了 path-scoped selector override。对应 driver attestation 显示 override 状态为 `TASK86_M2_QWEN3_TEMPLATE_OVERRIDE_INSTALLED`，模板 SHA 为 `8b28229302df432981c661d4bd1651256ad76fe3f678c495de354684d75319ed`，与 M0 模板字节一致。
2. 生产 trainer 在 Task83 的 `ray.remote(num_cpus=1) def run(cfg)` 中通过 `ray.get(run.remote(cfg))` 执行；异常栈明确来自 Ray task PID 2229572。Ray task 是独立进程，Python module monkeypatch 不会天然跨进程传播。
3. CPU worker-spy 在 `ray.init` 边界拦截调用，明确记录 `ray_initialized=false`，没有启动真实 Ray task。因此它证明了 driver 进程中的覆盖，却没有验证 Ray 子进程中的覆盖。
4. 实际失败说明 Ray task 创建的 `SkyRLGymGenerator` 仍无有效 Qwen3 template。该判断与进程隔离机制吻合，但本次没有对 PID 2229572 内的 selector 返回值做独立 attestation；故将“override 未传播至 Ray 子进程”标为**高置信根因线索，非完整直接证明**。

本轮停止后不实施该修复。任何后续尝试需要独立的新授权；不能复用本次 claim。

## 计数与保存情况

| 项目 | 本次观察 |
|---|---:|
| optimizer updates | 0/5；未进入 trainer 构造 |
| training rollouts / generation requests | 0/80；generator 构造保护失败 |
| critic / teacher | 0 / 0（pure-GRPO配置） |
| endpoint trajectories | 0 |
| accounting / provenance ledger | 两文件均未生成 |
| 参数更新、checkpoint、final export、M3 | 均无 |
| 模型权重是否完整载入 | UNKNOWN；日志显示 vLLM LLM 构造开始，但未见完成权重载入或 forward 的证据 |
| 终态后 GPU | 8 张均 0 MiB、无 compute PID |
| 终态后磁盘可用 | 912,741,756,928 bytes |
| 本次 run root 文件总量 | 65,944 bytes |

因此，0/5 与 0 rollout 是由失败位置和未生成的训练账本支持；不要把派发回执中的初始 0 计数单独当作终态证据。

## 不可变证据哈希

| 文件 | SHA256 |
|---|---|
| `execution_plan.json` | `8fc29bdb8d29885656f35c9d7e73e7e2f7d31e4df9ee692e3a68daf41006ea1c`（plan 内 self-hash） |
| `TASK86_GRPO_CLAIM.json` | `638ac84876e2c5477958c5c3e46262eb85a9ed7f21d6d3b0e856c5e2c90662fb` |
| `DISPATCH_RETURNED.json` | `d20dd95f4afe864b92134a29fff92b14fead52b1e7403da8a970fa61d4312bd7` |
| `WORKER_EXIT.json` | `798922f8d8c1de527f35baa1714cdf5922564ebd0a33c715e215a1793a42bace` |
| `trainer.stdout.log` | `5f86d40c6c5d2273599af62201a4540d729bfccf375e0803bc71e0571e7fbfd1` |
| `trainer.stderr.log` | `c26e6332133600890b96faa0709870490affdc7bea555202f597ccdd8a4a4108` |
| `driver.2221805.json` | `2df319646159cb06af650422613a978abe8eec0fdbc19686f32435d7317da64e` |
| `task86_m2_qwen3_template_override.py` | `a563a8382b9af12d80c9747f84bcb1f508191483e841e13d10270ff17501cb5f` |

运行现场保留在服务器上述 run root；旧 Recovery-03 attempt 也未触碰。没有进入、停止或修改 sj 的 Docker 容器。
