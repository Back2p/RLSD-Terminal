# TASK03：GRPO 训练长度曲线（预注册执行协议）

**状态：准备/冻结阶段；未授权模型调用，直到本文件、运行输入和 prelaunch attestation 在 GitHub main 反向核验，并且 CURRENT_TASK 写入 TASK03 launch authorization。**

本协议接续 2026-09-28 周计划主线 01→02→03→04→09。TASK02 单次 profile 已完成；其独立 optimizer-step event 缺失作为证据限制保留，不重跑补记。用户随后明确授权继续本周整条主线；本文件只开启 TASK03，不重开 TASK02/LoRA，不批准可选任务。它明确取代 CURRENT_TASK 中“在 TASK02 授权下不要启动 TASK03”这一旧授权范围，但不改写历史记录。

## 研究问题与范围

在同一 N20 common-survivor pool、Qwen3-8B、seed17、统一运行时与固定优化参数下，单个 GRPO 训练轨迹从 5→10→20 个 rollout-batch updates 时，训练动态和同一 40 条 in-pool endpoint 如何变化？

仅为 single-seed、in-pool development curve；不是 held-out/generalization、blind、Terminal-Bench、显著性或稳定提升结论。

## 冻结条件

- 模型：`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`，逐文件校验哈希与 TASK02 冻结值一致；fresh base 初始化，resume=none。TASK02 profile 权重不得作为训练输入。
- 数据/任务：N20 common-survivor manifest 原文件 SHA256 `6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea`；train Parquet SHA256 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`。严格按原 20-task 顺序循环四遍，形成 80 个 task presentations、20 个 batch；每个 batch 4 tasks × 4 fresh rollouts = 16 trajectories，合计 320 canonical training trajectories。
- 方法与预算：GRPO；H8；4 tasks/update、4 rollouts/task；trainer seed=17；20 个实际 optimizer steps；update_epochs=1；LR=1e-6；AdamW betas=(0.9,0.999)、weight_decay=0.01、max_grad_norm=1、warmup=0、constant LR（TASK02 已核 pinned 实现）；bf16、FSDP2、policy SP2、vLLM TP4、CPU offload、gradient checkpointing、reshard-after-forward；上下文 36608、每 turn generation 4096、temperature .7/top_p .95、token_mean、advantage batch normalization=false、KL coefficient .001。以 TASK02 effective resolved config、runtime 和 input contract 为底逐字段对照；不一致不得默默改写，先记录为 blocker。
- 无 critic、teacher、LoRA、SFT、reward/config/credit 更改。失败或低分不触发调参、重采样、重试或提前停止。
- 为避免复用历史 rollout RNG，模型训练 seed 仍固定 17，但新 rollout schedule namespace 固定为 20001…20020（对应 protocol update 1…20）。使用 TASK02 冻结公式 `formal-v23-monday-n36-rollout-v1|seed|task_id|schedule_update|sample_index|turn_index` 的 SHA256 前 8 bytes big-endian & 0x7fffffff。Manifest 同时记录 protocol update index 与 seed namespace；CPU preflight 必须证明新 keys 与历史 N20 training、TASK02 namespace 10001、各失败 attempt 均无重复。
- 新模型-free runtime patch 仅允许：a) 在自定义 policy worker 的 accumulation boundary 返回后 fsync 一条独立 `optimizer_step_success` event（含 update/global_step/local_step/accumulation/rank/raw_grad_norm finite 与时间）；缺事件或非有限值即失败，不改变 loss/optimizer；b) 让 checkpoint/export 只在实际 protocol updates 5、10、20 保存，避免默认 interval+终态重复保存。该 patch 须通过 model-free 单测，记录 exact overlay SHA/import origin。不得改 pinned 算法或 optimizer。
- 冻结保存点：在实际成功 optimizer-step event 计数恰为 5、10、20 时保存 full resumable checkpoint 与 policy export；不保存/评估其他 step。每个 checkpoint 必须可追溯 optimizer/scheduler/dataloader/RNG state。预检并验证 step 5/10/20 命名与实际 event 数的一致关系；目录名本身不充当 optimizer 计数。Retention 必须保留且只保留这三个计划点，不触发 runner 自动删除或覆盖旧数据。
- Endpoint：每个 checkpoint 使用完全相同的 40-key manifest SHA256 `c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864`，评估 optimizer=critic=teacher=0；每 checkpoint 40 条，共 120。TASK01 的 BASE/GRPO endpoint 曾使用 Python 3.10.12，而统一新 runtime 为 Python 3.12.14，故另做一次 40 条 fresh Qwen3-8B BASE reference endpoint（同 keyset、新独立 output root）；TASK03 总计划 eval=160。新 BASE 是用于本周 runtime-matched curve 的 reference，不覆盖 TASK01 canonical BASE 22/40。评估采样、stop、verifier、output-cap 和有效 runtime 必须由冻结 eval config 明确记录，并与已有 eval contract 一致；如不能逐字段还原，STOP 在 pre-model。
- 预注册选择：`Smax=max(success_count_5, success_count_10, success_count_20)`; `U*=min(u in {5,10,20}: success_count_u >= Smax-1)`。1/40 仅是开发成本偏好，不是统计等效。展示三个点全部数据及 task-clustered paired win/loss/tie；不追加 checkpoint 搜索。

## 预算与 prelaunch gates

TASK02 完整 16:58 profile；单个 step=614.68s、generate/env inclusive=416.99s、policy train=163.74s、checkpoint 70.18–74.37s，8 卡均值 GPU 利用率约 13.6–35.4%；40 条历史 endpoint 约 15.5–21.3 分钟。以每个 TASK03 update 的保守 684.86s、一次 run setup/export 的 profile 增量、4 个统一-runtime endpoint × 21.3min，整体再乘 1.25：TASK03 预计不超过约 7 小时墙钟（56 GPU-hours）。加上 TASK02 profile 与 TASK04 最坏情形（U*=20：两条 20-update run + 两个 40-row endpoint，×1.25，约 11 小时墙钟），主线预估约 18.3 小时墙钟，低于 120 小时周上限；多卡占用按墙钟计一次，并另报 GPU-hours。该估计是基于单 profile 与历史 endpoint 的保守规划，不是完成承诺；任何启动前须重新按实际 config、旧工作负载、目标存储做 model-free forecast。
 
TASK02 实测一份 full checkpoint 约 98.292 GB、HF export 约 32.779 GB。保守 worst-case：TASK03 三组 checkpoint+export 约 393.2 GB；TASK04 若 U*=20 两组 final checkpoint+export 约 262.2 GB；总计约 655.4 GB，另预留 25% 后约 819.3 GB。启动与每个保存点/阶段边界重查 `/mnt/data` 可用空间，要求在计入剩余计划资产后仍 ≥1.1 TB；不满足即 STOP，不得清理/删除来绕过。

模型调用前必须：
1. 逐文件复核 model、20 个 task 的 source/SIF symlink→realpath→SHA、verifier、manifest、Parquet、40-key eval manifest、旧训练/失败 attempt seed collision、resolved config 与全部 effective runtime/import hashes。
2. 生成新唯一 root（不覆盖既有 run），冻结 training/eval manifests、seed map、config、保存点和输出 schema；完成保存点/optimizer-event model-free regression tests；列出所有产物预留字节。
3. 在 GitHub main 提交并 reverse-fetch 精确文件哈希；CURRENT_TASK 记录 pre-model PASS 与唯一 Task03 launch authorization。
4. 远端再次确认 host、Python/dependencies、磁盘 projection ≥guard、8 张 GPU idle；无不相关 runner/proxy 误入证据链。
5. 先运行 40 条 runtime-matched BASE endpoint；其后执行唯一 20-update GRPO run。训练完整结束后，再评估 5/10/20 checkpoint。每步记录 generation requests 与 canonical trajectories 分开计数。
6. 训练验收必须为 20/20 independently attested optimizer-step success events、320/320 canonical training trajectories、finite diagnostics、hash/mask/integrity pass；eval 必须为 40/40 × 4 runs、eval optimizer/critic/teacher=0。任一核心计数不符，不把最高 checkpoint冒充完整曲线，不重跑。

## STOP 与交付

Hard STOP：identity/hash/task/SIF/runtime错配、泄漏、种子重复、optimizer-event缺失/非有限/计数不符、NaN/Inf、错误 checkpoint schedule/自动删除、磁盘 guard、未知共享进程/基础设施、评估 keyset或采样契约不匹配。reward 低、KL/raw-grad finite但大，不是停止理由；只报告诊断。

交付并封存：`REPORT.md`、immutable manifest/config/eval config、training rollout seed map、optimizer event ledger、20-batch metrics/accounting/provenance、5/10/20 resumable checkpoints与HF exports哈希、4×40 endpoint canonical ledgers、GPU/disk/runner walltime、paired分析、失败事件、`HASHES.md` 与唯一下一步 `HANDOFF.md`。生成 root 与证据包不得覆盖；不清理历史文件。结论只称“seed17 N20 in-pool development length curve”。Blind、Terminal-Bench、额外 seeds、TASK05–08 optional 全部继续 deferred，完成 TASK03 后停止并先封存/报告，再依据周计划进入 TASK04。
