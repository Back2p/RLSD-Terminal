# TASK02 单次 GRPO Full-FT 工程 Profile 结果

日期：2026-09-28 UTC  
状态：唯一冻结 profile 已结束，runner exit code 0；导出结构与 config/tokenizer CPU-only 检查通过。此项只测工程耗时/容量，不是方法效果结果。

## 冻结范围与账目

- 主机：`lh4090-node031`；模型：冻结 Qwen3-8B。
- N20 ordered 前 4 个固定 task，seed17，H8，16 fresh reward trajectories；profile schedule_update=10001；TP4/SP2/DP2；无 resume、endpoint eval、critic、teacher、LoRA 或 retry。
- 外部墙钟：06:46:51–07:03:49 UTC（16:58）。
- 95 target-model generation-request attempts；16/16 reward rollouts；训练批次 mean raw reward=0.625、pass@4=1.0。不可当作 endpoint 能力或方法结果。
- critic=0，teacher forward=0，endpoint/formal/blind eval=0。
- 一条 ordinary task verifier 断言失败：`.venv_created` 实际为 `OK\\n\\n`、期望 `OK\\n`；这是轨迹任务结果，不是 runner/infra failure。
- runner status exit_code=0；无 retry。

## Optimizer 证据边界

trainer 日志显示 8/8 policy microbatches 完成、trainer/global_step=1、policy_update_steps=1，finite raw_grad_norm=104434.4141、policy_kl=162432.5508。冻结的 pinned optimizer_step 源码在 grad norm finite 时调用 optimizer.step()；单一完整 accumulation window 与执行日志支持“1 次更新”。但 accounting.jsonl 没有独立 worker-level successful optimizer-step event。因此记录为：trainer log + frozen source control-flow 支持 1 次；独立实际-step event 对账缺失。global_step checkpoint 目录编号不作为 optimizer-step 计数。KL/raw-grad 保留为诊断，不据此称训练不稳定或梯度爆炸。

## 计时与资源

SkyRL timer：generate/env inclusive 416.99s；forward/logprobs/reward 26.21s；policy_train 163.74s；train_critic_and_policy 164.23s；step 614.68s；第一次 checkpoint 70.18s、final checkpoint 74.37s。阶段 timer 有嵌套，不相加；generate 不能拆成纯模型时间。

GPU telemetry：每卡 202 个采样点。平均利用率 GPU0–7 为 35.4/28.8/32.0/18.7/13.6/21.8/24.1/25.4%；峰值显存约 10.2–16.4 GiB；退出时 8 卡均 0 MiB。

磁盘可用空间：启动前 2,166,904,262,656 bytes；结束后 2,035,831,271,424 bytes，始终超过 1.1 TB guard。runner 明确记录：验证 latest global_step_2 后，retention_count=1 自动删除本 run 的 global_step_1（14 files，98,291,733,616 bytes；inventory SHA256=e11a24daa32a472c6b64389b40ee72ad809306bf2f029838b51c2538f31e1cf6）。这是 runner retention 行为，不是人工清理；global_step_2 与 export 保留。

## Final export CPU-only 验证

`exports/global_step_2/policy` 共 7 个 safetensors shard，合计 32,778,908,270 bytes。index 与 shard headers 的 399 tensor keys 完全一致，所有 shard 可由 safetensors CPU reader 打开；离线 AutoConfig(type=qwen3) 与 AutoTokenizer(length=151669) 加载通过。未实例化 AutoModelForCausalLM、未做前向；这是结构/readability 检查，不是完整推理加载验证。

Shard SHA256：
- model-00001-of-00007.safetensors — 36f5c416902b07874039bd3ba3963cf40b7912be7617154ff186d1530bd97655
- model-00002-of-00007.safetensors — 9c6ea0dbe2bd6a4527dc08dc87d80f4b065d9d52bc6d2f38b3cbc9ecbb66f80b
- model-00003-of-00007.safetensors — bf48c02a71c874117c31303e8842a7b0172522bf36f09047e6b725e3e8c46d9a
- model-00004-of-00007.safetensors — 5f7a39bc200eb6a7f48ee1960448cf0f8f56e9c34b0b553f5dcc7291d1ffdfe2
- model-00005-of-00007.safetensors — 49cceb51cacfd32efc54bd810f6919e88b391d67c0e1a08df0b8dfca7328fd46
- model-00006-of-00007.safetensors — 5d6a376bc6671f354054da11383058c7ea64e01c3a901625b250e10a02510bd9
- model-00007-of-00007.safetensors — 1e113db5ce2843933bedd17e68f96669a20f19fdedf1e182f55683a398d1a231

## 结论/边界

单次工程 profile、训练日志收尾与 final export 均完成；配置与导出结构检查通过。optimizer count 有独立事件记账缺口，明确保留为限制；不重跑补记。不产生方法效果、能力提升、泛化或显著性结论。未启动任何后续实验、DEV、blind、Terminal-Bench 或清理。
