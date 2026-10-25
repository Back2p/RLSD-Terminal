# global_step_3 Checkpoint / DEV40 Readiness

审计时间：2026-10-25 12:12 UTC 附近；资源数值是当时只读快照，不是持续保证。  
结论：CHECKPOINT_FILES_PRESENT_AND_READABLE；HF_EXPORT_NOT_READY；DEV40_NOT_RUN。

## Checkpoint 身份与完整性

路径：/mnt/data/ywj/task117-rebuild-c-v12-seed17-five-updates/run/checkpoints/global_step_3  
训练代码：bfd37407f2a6e9772f55cb83cb52cbdb6796e357  
配置 SHA256：06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b  
Claim SHA256：60e05dd91523f7fc73a58fc194164847358563e27037a6473fa7647c425b1adb；状态 consumed，retry/resume 禁止。  
latest_ckpt_global_step.txt=3；CPU 读取的 trainer_state.pt 为 global_step=3；data.pt 的 sampler 计数为 3。训练日志和三组状态吻合，表示第 3 次更新已经保存。目录共 14 个文件，合计 98,291,982,448 bytes。下表 SHA 是本次只读审计时逐文件流式计算的快照指纹；此前没有可对照的 checkpoint SHA 清单，因此本次哈希不能单独证明文件此前从未改动。

| 相对路径 | bytes | SHA256 |
|---|---:|---|
| data.pt | 1,499 | 2a6f4d68151df0a93e5be7b5e46ac78f002b7a172e7563e2dd4fdc54832a803b |
| trainer_state.pt | 78,673 | 10c3b6683200d88fff4cebdcc73eff917a5b57b5077e7be014974db82c8f5091 |
| policy/extra_state_world_size_4_rank_0.pt | 15,269 | 61b0e832b794236c2ddec62495313bfa012cee015905176a5b1a362ea3ebbad3 |
| policy/extra_state_world_size_4_rank_1.pt | 15,269 | 88eaf7eddfd6ffbe1590d2a9301169d4fcfd4329b0850961cd0e5731f83983e6 |
| policy/extra_state_world_size_4_rank_2.pt | 15,269 | e3a39989599642e3cbb9c72a326417dbc6542fbe6fe8b0c7991c81da245a7470 |
| policy/extra_state_world_size_4_rank_3.pt | 15,269 | 568844cccab3d7d0de4bce04d20cb2d5d623dd430cfba8628de10e27818c43b9 |
| policy/model_world_size_4_rank_0.pt | 8,190,944,155 | e1dea79a6b5ba1299034d7fedca1de26f9bfffafdeafce635115a6e8225ccd03 |
| policy/model_world_size_4_rank_1.pt | 8,190,944,155 | 831cd75ee11bd604a55201b1489acef7c2914cbb00e00067356882467c187b17 |
| policy/model_world_size_4_rank_2.pt | 8,190,944,155 | 41f9d3cdb601c2ef81c8cd301f2050a4133b69e10723487d1cf753bb28ed3530 |
| policy/model_world_size_4_rank_3.pt | 8,190,944,155 | f9b62ea837ad361b5c932cf12eb9d7b97f3e14ff6b9a5659833364ff14523b1 |
| policy/optim_world_size_4_rank_0.pt | 16,382,016,145 | e6da8c2ab61fa421f89cdabec20e1ebb96f15eab4c06288d309e25d0b0a96fca |
| policy/optim_world_size_4_rank_1.pt | 16,382,016,145 | 577ec21e0c8a30e20c8973050082f0774e57b20eae5515de63dc05769bf32cf4 |
| policy/optim_world_size_4_rank_2.pt | 16,382,016,145 | 29cf2e0c1138dfacc3ddcdf653a996d3217a8873e498f4197a74048ee9d6dcb9 |
| policy/optim_world_size_4_rank_3.pt | 16,382,016,145 | 947e441fc2bb713b61435a1efc675acc702ca6f7f78d0ce96b2b476b35ef0670 |

checkpoint root 外 latest pointer 的 SHA256：4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce，内容为 3。

这是 SkyRL FSDP world-size-4 的原生分片训练 checkpoint，包含模型、optimizer、extra/rank 与 trainer/data 状态；不是可直接交给 vLLM/Hugging Face evaluator 的 HF 权重。训练时 HF 保存走 FSDP full-state gather（CPU offload）并调用 save_pretrained，依赖已初始化的 FSDP worker collective。Step3 的 run/exports 为空。本代码树 export_update_final.py 只对已有 HF 文件树做 copy/symlink 和元数据封装，不转换 FSDP shard。目前没有经验证的独立 export-only adapter。不能使用普通训练 resume 来顺便导出，因为它会进入训练路径并可能写 checkpoint。

## 初始化来源与可比性

训练配置指向 /dev/shm/rlsd_task117_rebuild，metadata schema 为 task117_cpu_rebuild_metadata_v1，来源是 M0 + Task115 adapter 的重建合并；记录的旧 Task117 tree SHA 为 null，并明确 byte_identical_to_historical_task117=NOT_CLAIMED。重建配方可追踪，但不能证明与历史扩展 SFT 候选字节相同。

历史 Task117 M2_POSTHOC_CANDIDATE 的已核验模型树 SHA 为 56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e；历史 Task121 后验 DEV40 为 28/40（70%）。旧 M3 历史结果为 24/40（60%）。两者只可作为历史参照；若未来 Step3 可导出并运行 DEV40，必须把当前重建初始化身份标为 INIT_IDENTITY_UNPROVEN，不能把差值表述为同初始化下 Hindsight+RLSD 的因果增益。

## Frozen DEV40 协议

paired manifest：/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json，SHA256 abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4。  
split manifest SHA256：b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e；固定 10 个 heldout task × 4 slots = 40；不是外部泛化测试。  
评估器 harness SHA256：3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4；Task86 core SHA256：bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272。BF16、TP=4、temperature=0、每轮生成上限 4096 tokens、输入上限 36608、最多 8 turns、stop strings 为 </command> 和 </action> 且保留 stop string。10 个 SIF 镜像在既有只读检查中 10/10 与 manifest 匹配。

Task86 M3 evaluator 是专用 adapter，硬编码 M3 checkpoint、training lineage、condition 和 claim 路径；不能直接承接 Step3。需要先制作并 CPU 审核隔离的 export-only adapter，明确只读该 checkpoint、只做一次 FSDP full-state export、永不进入 optimizer/train/save-checkpoint 路径。若需 GPU，使用新的单独 export claim；export 成功且身份核验后，再单独创建一次 DEV40 claim。两者不得复用 v12 claim。

## 资源快照与裁决

2026-10-25 约 12:12 UTC：8×4090 均为 0 MiB 显存占用（GPU7 短时利用率 2%）；RAM 540.9 GB 总量、511.6 GB available；/mnt/data 可用 596.9 GB；/dev/shm 可用 254.0 GB。快照表明当时资源容量可容纳受控导出和评估，但不是后续运行时授权/互斥的替代品，启动前仍须刷新。没有创建导出或评估 claim，没有启动模型/Verifier。

裁决：PHASE_A_COMPLETE；PHASE_B_BLOCKED_EXPORT_ADAPTER。阻断点是不存在经验证、不会训练或覆盖 checkpoint 的独立 HF 导出入口。完成隔离适配器 CPU 审核并刷新实时资源后，才可依据 Issue #26 分别决定 export-only 与 DEV40 两个 one-shot；本次不消费新 claim。
