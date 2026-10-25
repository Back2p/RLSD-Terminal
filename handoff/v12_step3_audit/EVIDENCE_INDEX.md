# Evidence Index — Task117-v12 Step3 Audit

审计窗口：2026-10-25 约 12:12 UTC。服务器 SSH 只读检查；未启动 GPU、模型推理、Verifier replay、训练、导出或 DEV40。未修改 v12 run tree、checkpoint、claim 或配置。

## 固定运行身份

| 项目 | 值 |
|---|---|
| Repo | Back2p/RLSD-Terminal |
| 执行 commit | bfd37407f2a6e9772f55cb83cb52cbdb6796e357 |
| Run ID | task117-rebuild-c-v12-seed17-five-updates |
| resolved config SHA256 | 06121466acb433da61c5ca3678d4315401d6fb6d3959da7cb2deb9bf601b0a5b |
| config manifest SHA256 | cc7dc45f1d4dc6577f4e5c958766fd05d9d549ec2534023f97ccf2bd42824d10 |
| Task86 schedule SHA256 | 85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94 |
| Task86 TRAIN10 Parquet SHA256 | 5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c |
| Claim SHA256 | 60e05dd91523f7fc73a58fc194164847358563e27037a6473fa7647c425b1adb；consumed / no retry / no resume |

## 运行日志及诊断文件

| 文件 | SHA256 | 证据用途 |
|---|---|---|
| run/runtime/TASK117_V12_TRAINING.log | 311d387faa2e571d16011a6d457b88f8d29264e38a3696f43d3339399311e29e | 4 批均值、Critic gate 与首个 fatal traceback；693,093 bytes |
| run/runtime/TASK117_V12_EXIT_CODE.txt | 4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865 | 真实退出码 1 |
| run/critic_events.jsonl | 25c4b019be412db1b861c5780892e07843cf8c46ab00a965c884842c63122ae5 | 64 个 Critic 请求/事件 |
| run/critic_response_diagnostics.jsonl | dc9081a1fbc9c0c78baf5cd7b032cc766f6b2eb9dda068cb34f2d85ec727912c | 64 条诊断；各批 16/16 valid、stop、1024-token budget |
| run/turn_credit_diagnostics.jsonl | f48b753e01260509335e984f01289fc77f02d9663dafa3f285a64a9a6a71957a | 各批 Turn Credit；第 4 批 101 turns、零 turn advantage、quality gate pass |
| run/provenance.jsonl | 077662140d525af8c2f8cdd59278168875e983a247d0ac02af0f4ef880a0d5c0 | 仅前三次更新有 provenance；第 4 批门禁先于写入触发 |

第 4 批 16 槽的 journal 路径与哈希、task/effective seed/episode 映射见 BATCH_ROLLOUT_MATRIX.csv。两个 slot 无 journal；critic rollout IDs 与 journal episode IDs 不可 join。不可观测字段标记 NOT_RECORDED。

## global_step_3 快照

目录：run/checkpoints/global_step_3；14 个文件，共 98,291,982,448 bytes。逐文件 SHA 在 CHECKPOINT_EXPORT_READINESS.md 中列出。checkpoint root 外 latest pointer SHA256：4e07408562bedb8b60ce05c1decfe3ad16b72230967de01f640b7e4729b49fce，内容 3。trainer_state.pt 与 dataloader state 均指向 step 3。checkpoint 为 FSDP world-size-4 原生分片，不是 HF；exports 目录为空。本次未转换或加载模型。

## 模型身份

本次初始化路径 /dev/shm/rlsd_task117_rebuild。metadata schema task117_cpu_rebuild_metadata_v1，M0 + Task115 adapter 重建；不声明与历史文件字节一致，rebuild model tree SHA 未给出（null）。历史 Task117 posthoc M2 tree SHA：56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e。因此 Step3 评估必须标记 INIT_IDENTITY_UNPROVEN。70% 只作历史参考。

## Frozen DEV40 协议

paired manifest SHA256 abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4；split manifest SHA256 b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e；evaluator harness SHA256 3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4；evaluator core SHA256 bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272。10 heldout tasks × 4 fixed slots = 40；10/10 SIF hashes 与 frozen manifest 相符。该集合来自同一 N20 pool，不是外部泛化测试。

## 只读资源快照

2026-10-25 约 12:12 UTC：8×RTX4090 均显示 0 MiB 显存占用（GPU7 短时 util 2%）；RAM available 511.6 GB；/mnt/data free 596.9 GB；/dev/shm free 254.0 GB。检查的 Step3 eval status/run roots 不存在。

## Phase B 状态

BLOCKED：当前没有经验证的隔离 FSDP checkpoint→HF export-only adapter。训练期 save_hf_model 需要 FSDP full-state gather collective；export_update_final.py 仅封装/复制已有 HF export，不能转换 FSDP shards。未创建 export/eval Claim，未启动模型或 DEV40。
