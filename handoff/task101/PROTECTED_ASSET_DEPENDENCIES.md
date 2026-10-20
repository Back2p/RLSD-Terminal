# 受保护资产与依赖关系（只读）

## 模型及评估证据

| 资产 | 路径 | 身份/用途 | 依赖证据 | 处置 |
|---|---|---|---|---|
| M0（Task86基线） | /mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17 | M0 merged-SFT 初始化；config SHA f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30 | task86.../runs/task86_m0_m2_eval_v1/M0/RUN_STARTED.json | 保护 |
| M2（Task86扩展前模型） | /mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03 | M0→Terminal SFT；config SHA 434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4；目录约 16.40 GB | task86.../runs/task86_m0_m2_eval_v1/M2/RUN_STARTED.json、训练产物路径 | 保护 |
| M3（当前本地最佳） | /mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy | M2→GRPO 5U；config SHA a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8 | M3 RUN_STARTED.json、summary.json；DEV40 24/40 | 保护 |
| 标准 Qwen3-8B | /mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B | Task86本地推理模型，目录树 SHA 573fd0c07b9e94208f7dccbd9cd54eefc1791693d47010aaea87e7317aeede89；非 Qwen3-8B-Base | Raw-Qwen RUN_STARTED.json；Task86 handoff | 保护 |
| Task88 B-v3 | /mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3 | M0→GRPO U20，结果目录约 32.84 GB | Task88 closeout、训练/DEV账本 | 保护 |
| Task89 | /mnt/data/ywj/task89_m3_lr3e7_20261019/runs/grpo_m3_lr3e7_seed17_u5 | M3→低LR GRPO U5，结果目录约 32.79 GB | Task89 closeout、训练/DEV账本 | 保护 |
| Task96 | /mnt/data/ywj/task96_hindsight_20261019_v1/exports/global_step_6 | M2→Hindsight，导出约 32.78 GB | Task96方法门及DEV结果 | 保护 |
| Task83 V2 / Task81 / Task80 / Task92等 | 对应 /mnt/data/ywj/task83_*、task81_*、task80_*、task92_* | 训练、候选、失败与评估证据 | 各自冻结 closeout/claim/manifests | 保护；逐目录核对后再谈归档 |

## 冻结环境（SIF）——10/10 SHA256匹配

| Task短ID | SIF路径 | 字节 | manifest SHA256 | 核验 |
|---|---|---:|---|---|
| 952b8148 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_002_qualification_20260925_r2/build_attempts/0302_task_000000_952b8148_attempt1.sif | 105,242,624 | a5a2ae74691d347e2b78b4d58ec3c36276da38ce4ebb470092e143885aacd4e1 | MATCH |
| 08d6deda | /mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/phase_a_forward_3cfb91c/forward/sif/task_000000_08d6deda.sif | 49,573,888 | dab46263a6098c4235ad484992880857e8d984b9751b05404efa2e14f7024871 | MATCH |
| a01cdd99 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2/build_attempts/0262_task_000000_a01cdd99_attempt1.sif | 49,569,792 | 8b018b21fbd305ab4013b9d7303228867b298e15fdfe694f1b2554222130c690 | MATCH |
| 1d4e5ca1 | /mnt/data/ywj/formal_v23_forward_only_phase_a_20260922/phase_a_forward_3cfb91c/forward/sif/task_000000_1d4e5ca1.sif | 211,447,808 | 73b598f20dcdd12f0b74793975fb078940b3b2e2bd70f4f55df1e3eb0aeee9ce | MATCH |
| 665388ba | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2/build_attempts/0287_task_000000_665388ba_attempt1.sif | 49,582,080 | ff0e6c25bb1a32e07b904db3c92b015561605c03c82611f4b23b8edb68383133 | MATCH |
| 3e3b1919 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2/build_attempts/0283_task_000000_3e3b1919_attempt1.sif | 105,545,728 | 7fcd2037a871db4ff9126e6590245a1e517e225420cb9f085d086d2aa06f947c | MATCH |
| 4b4baeb2 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_002_qualification_20260925_r2/build_attempts/0333_task_000000_4b4baeb2_attempt1.sif | 51,113,984 | a2fc5b892c258c8f91d865e5315a0fcd392310bb8b088153a1af22c5a643725a | MATCH |
| 6943a3e3 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_001_qualification_20260924_r2/build_attempts/0288_task_000000_6943a3e3_attempt1.sif | 49,582,080 | 56099cb8e755760cc632b66447fd731ef56f22b0a743ddad4dd3ffb52a731b5f | MATCH |
| a539b78a | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_002_qualification_20260925_r2/build_attempts/0298_task_000000_a539b78a_attempt1.sif | 105,242,624 | 61cef2721b82885ddefa8277cccaaba84dcc6ac79fe3ad9044466faf90021776 | MATCH |
| bee558b4 | /mnt/data/ywj/formal_v23_h8_diversity_screening_20260922/batch_002_qualification_20260925_r2/build_attempts/0330_task_000000_bee558b4_attempt1.sif | 105,242,624 | 8f7800610c6f0e6aeb9f44815a3bc0c4cb617187a3fbe5c56cebcd130948bc38 | MATCH |

累计为 882,143,232 B。上述镜像被当前冻结 DEV40 manifest 引用；不可删除。

## 保护原则

1. 不将目录名含 tmp、旧日期、失败、candidate 作为无依赖的证据。
2. 不删除任何 claimed run、checkpoint/export、训练轨迹、verifier/SIF、manifest、不可变日志、模型配置或运行时版本。
3. 只有在生成路径级清单、核对 GitHub/本地/服务器所有引用并由用户批准具体 manifest 后，才可执行未来清理。
4. 对 apparent 大小须核对 hardlink/inode；cache 子目录大小不能简单求和。
