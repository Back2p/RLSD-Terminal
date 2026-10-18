# Task89 preclaim — BLOCKED

状态：TASK89_GATE BLOCKED；训练 claim 未创建；未启动模型、GPU训练、rollout、optimizer 或 evaluation。本次依据 GitHub Issue #4 进行一次性训练前审查。Task88 与 Task86 历史产物均未修改，未进入或操作 sj 容器。

## 已通过/已有证据

- M3 源权重身份：PASS（CPU 只读）。源目录为 /mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy。按该模型封存脚本的原始 inventory 规则，对17个常规文件逐一重新计算 SHA256；总字节数为32,778,904,174，规范 tree SHA256 为 e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab，与 Issue #4 授权值一致。
- M3 Qwen3 元数据视图：PASS（既有 attestation + 本轮配置复核）。attestation SHA256 为 7803b84694c65f5522a66a4a3675c31e3a688f8f7ca61fefba88979e78e8aa89；只改 architectures 字段的视图 config SHA256 为 ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393。本轮确认源 config 经该单字段规范化后与视图完全一致。既有 attestation 记录 model_loads=0、CUDA=false、forward/generation/optimizer=0。
- 既有 M3 模板与 Ray 证据：PARTIAL（Task88，不等同 Task89 runner 验收）。Task88 CPU gate 记录 M3 选择的 Qwen3 模板 SHA256 8b28229302df432981c661d4bd1651256ad76fe3f678c495de354684d75319ed；既有 Ray callable deserialization gate 为 PASS，且无 CUDA、模型调用、rollout 或 optimizer。它们可复用作输入证据，但没有覆盖本次 Task89 专用 runner 的真实 Trainer/DataLoader 调用路径。

## 运行资源快照（lh4090-node031，2026-10-18 17:33:58 UTC）

- 8 张 GPU UUID 与授权机器清单一致；显存均为0 MiB，compute-app 查询无 PID。
- RAM available：527,569,596,416 bytes；/mnt/data/ywj available：846,210,351,104 bytes。
- 未发现 Task89 run root 或 claim。Task89 计数：model calls=0、generation=0、rollouts=0、optimizer=0、evaluation=0。
- 该快照只证明当时状态；若后续获得新授权，dispatch 前必须重新取资源快照。

## 阻断项

Task88 B-v3 runner 不能直接作为 Task89 执行器：其冻结身份仍硬绑定 M0 tree（54d03d…5e43db）、20 updates / 320 slots、LR=1e-6；schedule builder 也按20个逻辑 update 将五个批次循环重复。Task89 要求 M3、5 updates / 80 slots、LR=3e-7。直接复用会违反科学合同；机械替换常量也不足以证明实际生产 DataLoader 的五批顺序、80个路径/seed唯一性及 Task89 Ray 子进程入口均正确。

服务器上目前没有 Task89 专用 runner/config/parquet/schedule 或已封存的 Task89 production-loader replay。尚未完成一个由 Task89 精确源码/配置驱动的真实 CPU preclaim。不能以 Task88 的旧 preflight PASS 代替。

因此不创建 claim，不 dispatch，不启动模型。Issue #4 的硬截止是 2026-10-20 02:00（Asia/Shanghai）后不得启动新 GPU 训练；当前剩余时间不足以实现并独立验证新的 Task89 调度器、runner 和 hash-bound bundle。本次授权不应被解释为允许跳过门禁赶截止。

## 下次所需最小动作

若仍要运行这项单次实验，需要新的时间窗口/授权，然后只做一项有界工程准备：从已冻结 Task88 B-v3 生产入口派生 Task89 专用 bundle，绑定 M3 exact tree、5个原始冻结批次、3e-7 LR、80个唯一 rollout 路径/seed；以真实 pinned Python、真实 TurnCreditTrainer 与 production StatefulDataLoader 完成5批 CPU replay和Ray child import gate。全部通过后再做新鲜资源核验及one-shot claim。不得重用或改写Task88现场。