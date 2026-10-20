# Task101 — 磁盘只读审计

**快照：**2026-10-20 09:47:51 UTC（17:47:51 Asia/Shanghai），主机 lh4090-node031。  
**边界：**只读检查 /mnt/data/ywj；未删除、移动、改权限或清缓存。BYTES_DELETED=0，GPU/MODEL/API_CALLS=0。

## 结论

- /mnt/data/ywj 位于 /dev/mapper/data--vg-data--lv 的 ext4 文件系统（挂载点 /mnt/data）。df -B1：总量 3,927,413,760,000 B，已用 2,997,667,315,712 B，可用 730,168,250,368 B，使用率 81%；inode 使用率 2%。
- quota 命令未安装，用户级硬配额未知。
- 低优先级 du -x -d1 -B1 /mnt/data/ywj 统计到用户目录 2,619,919,716,352 B，因 19 个 Permission denied 返回码为 1。与 df 已用空间差约 377,747,599,360 B（约 351.9 GiB），不能仅据此判断为可清理文件；可能包含不可遍历目录、硬链接计数差异、文件系统开销、打开但已 unlink 的文件等。需后续权限内专项核对或由管理员检查。
- 空间主要集中于历史 GRPO/checkpoint 目录：Task03 约 491.6 GB、Task04 约 229.4 GB、Task36 约 163.9 GB、Task02 约 131.1 GB。Task83、88、89、96、92 等每项约 32.8 GB，Task86 约 49.3 GB，Task98 约 16.5 GB。
- Task86 冻结 DEV40 引用的 10 个 SIF 均存在，逐个 SHA256 与 manifest 完全一致，总大小 882,143,232 B（约 0.82 GiB）；必须保留。
- 当前没有足够证据认定任何大型模型、checkpoint、SIF、原始日志或历史运行目录可删除。唯一小型可复核候选是缓存树（.cache 约 2.37 GB），但其被运行时/下载流程使用情况未知，且子目录 du 之和可能受硬链接重复计数影响；目前仍不建议删除。

## 占用排序与差异

详见同目录 DISK_TOP_PATHS.csv。表中为用户目录一级子目录的 apparent du 大小，不等于可回收字节；扫描有 19 项权限错误，数字是部分统计。df 与 du 口径不同，不能直接把差值当作清理目标。

| 一级目录 | 字节 | 主要下级观察 | 当前处理 |
|---|---:|---|---|
| formal_v23_monday_n36_pilot_20260926 | 885,656,231,936 | recovery 约 524.4 GB；execution_20260926_982f06d/runs 约 360.6 GB | 冻结研究链/训练产物，保护 |
| formal_v23_weekly_task03_grpo_length_20260928_build04 | 491,619,987,456 | runs 约 393.3 GB；compat_recovery_162 约 98.3 GB | 历史 GRPO/checkpoint，保护 |
| formal_v23_weekly_task04_grpo_lr_20260929_build01 | 229,442,015,232 | runs 约 131.1 GB；compat 约 98.3 GB | 历史 GRPO/checkpoint，保护 |
| formal_v23_task36_same_temperature_20261008T150239Z | 163,884,269,568 | train/checkpoints 约 98.3 GB；train/exports 约 32.8 GB；compatibility 约 32.8 GB | 冻结训练和结果，保护 |
| formal_v23_weekly_task02_profile_20260928 | 131,073,191,936 | runs/task02_grpo_fullft_4task_seed17_update10001 | 训练 profile/checkpoint，保护 |
| models | 124,930,805,760 | Qwen-AgentWorld-35B-A3B 约 69.3 GB；Qwen3.8-27B 约 55.6 GB | 模型资产，依赖未批准前保护 |
| seta_reproduction_20260826 | 57,001,144,320 | models 约 32.8 GB；venvs 约 10.9 GB；cache 约 7.6 GB | 复现环境/模型，保护 |
| task86_sft_grpo_20261018 | 49,319,280,640 | runs 约 32.8 GB；models 约 16.4 GB | M0/M2/M3/Qwen及原始证据，保护 |
| task88_grpo_20261018 | 32,841,293,824 | runs/task88_m0_direct_grpo_u20_v3 | B-v3 claimed run/export，保护 |
| task89_m3_lr3e7_20261019 | 32,793,911,296 | runs/grpo_m3_lr3e7_seed17_u5 | claimed run/export，保护 |
| task96_hindsight_20261019_v1 | 32,791,740,416 | exports/global_step_6 | Hindsight方法结果，保护 |

注：子项大小来自分目录 du，各目录间可能存在 hardlink；不能将它们简单求和估算回收量。Task86 的十个 SIF 已核验 SHA；模型身份与运行依赖见 PROTECTED_ASSET_DEPENDENCIES.md。

## 资源差异和限制

df 可见空间约 730.2 GB；不是全部都可供新实验安全占用。当前没有固定 1 TB 线作为本次清理判断门槛。此报告不构成可运行模型/训练的资源授权。管理员可在不触碰用户文件的前提下，协助检查用户配额和文件系统 df/du 差额。

## 清理建议

目前 **安全可立即删除容量：0 B**。先逐项生成只读 manifest、检查所有者/硬链接/引用和实验封存状态，再由用户批准精确路径。缓存可能是小额、可重建候选；大型 runs/checkpoints、模型、SIF 与证据不得凭目录年龄或体积推定无用。当前未执行任何清理。
