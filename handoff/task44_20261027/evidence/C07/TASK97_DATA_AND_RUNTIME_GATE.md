# Task97 数据与运行时门禁报告

**结论：`NO_GO`；不创建训练/评估 claim，不启动 GPU、模型或 Ray GPU worker。**  
服务器时间：2026-10-19 23:09 CST。Phase A 的 20 分钟时限已到；数据门通过，但运行时门禁未闭合。距训练/评估启动硬截止 2026-10-20 02:00 尚约 2 小时 51 分，现有证据不足以证明未装配的整条流水线可按时完成。

## 数据门：PASS

对 127 条历史候选逐条执行了 Task86 的 tokenizer/template/action-span/Verifier 证据预检；来源哈希与 Task87 冻结审计相符。125 条通过，2 条因采样 Action token 与 parser command token 不一致而拒绝。对通过项按 task ID + 有序 Action/observation token 序列去重后有 104 条新轨迹可选；按冻结 TRAIN10 顺序、跨任务/来源轮转规则选择 24 条，不使用 DEV 结果。

- 旧认证集：24 条 / 9 个任务 / 135 个 Action 样本。
- 新增：24 条 / 10 个 TRAIN 任务均覆盖（Task36 9、Task83 run02 7、Task86 M3 8）。
- 冻结数据：48 条唯一轨迹、265 个 Action 样本、26,654 个 Action tokens、无截断。
- Dataset SHA256：`12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`
- Manifest SHA256：`f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`
- 候选审计摘要 SHA256：`99ca33c90280a4d757a5f785ad25cdf075f48298f1c395eb72c3860391692b6a`
- Frozen split SHA256：`b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`
- N20 train parquet SHA256：`bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`

两个被拒候选与先前的全源批量预检失败记录均保留，未覆盖。Task97数据摘要记录 model load/calls、generation、optimizer、evaluation 均为 0，CUDA 未初始化。

## M0 身份：PASS

按 Task86 Recovery03 的真实校验逻辑，用 Task83 M0 merge receipt 对模型树逐文件复核：14/14 文件名、大小及 SHA256 全匹配，总计 16,397,432,912 bytes。

- M0 tree SHA256：`54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`
- 原 M0 receipt SHA256：`14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`
- M0 config SHA256：`f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`

## SFT/GRPO 运行时：BLOCKED

Task86 的 SFT 配置基线为 Python 3.12.14、torch 2.7.0+cu128、Transformers 4.53.0、PEFT 0.15.2、Accelerate 1.8.1、8 rank、每卡 batch 1、累积 1、AdamW、LR 5e-5、bf16、LoRA r8/alpha16；原 135 样本对应 17 update。扩展集 265 样本若按全局 batch 8 padding 到 272，算术上应为 34 update（需 7 个零权重 padding rows）；这只是推导，不是已验证的生产入口结果。

- Task86 SFT runner SHA256：`79abc7aac96c6b5b8786b2c36753abe729c8d5878c4132c1b00c4b09d37cd307`，当前实现硬绑定旧数据/manifest 与 135 样本，不能直接执行 Task97 的 265 样本。
- Task86 GRPO runner SHA256：`2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd`；其 preflight/authorization 绑定 Task86 M2 的模型树与配置，未验证可接收 Task97 新 SFT 权重。Task97 的 M0→扩展 SFT→合并→GRPO 独立执行包、配置身份和 worker 实际方法状态尚未装配/封存。
- 34 次 SFT 的动态 padding、最终合并产物身份和其向 GRPO 初始化的连续性尚无实际入口测试。真实 Ray 子进程 GPU UUID 可见性也未验证。

## 资源与评估门：PARTIAL

2026-10-19 23:05 CST 只读快照：8×RTX 4090 均 0 MiB、无 compute PID；无 Task95/96/97、torchrun 或 Ray worker 进程。GPU7 瞬时利用率 1%，不等同于活跃 compute PID。主机可用内存 526,609,481,728 bytes，`/mnt/data/ywj` 可用 747,532,115,968 bytes；高于 Task86 SFT 的 64 GB RAM、300 GB 磁盘最低线及 250 GB 预算（剩余约 197.5 GB）。

Python/venv 与 evaluator 的冻结身份可从 Task86/96 资产读取；Task96 确认相同 evaluator core SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`，其实际运行时 `DISK_GUARD_BYTES=68,719,476,736`。但 Task97 尚无绑定当前 free bytes 的持久化 preflight，也没有在实际 Task97 adapter 路径上完成 Issue #14 要求的字段、guard 和 CUDA parent/child 可见性检查；旧 Task96 快照不能替代新证明。

## Claim 与停止边界

Task95/96 claims 均已消费；本次只读确认没有相关活跃进程。Task97 train claim、eval claim及训练 run root 均不存在。**不创建 claim，不训练、不评估、不修改 Task86/旧资产。** 不再追加 Task97 本轮启动；若要继续，需由研究决策窗口另行调整时限并授权针对运行时装配的下一步。

