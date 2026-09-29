# TASK02｜CPU-only audit 与受控 profile 冻结记录

日期：2026-09-28（Asia/Shanghai）  
状态：CPU-only 审计通过；profile pre-model evidence 已提交并反向核验，最终只读 prelaunch verify 通过；允许启动唯一一次冻结的 GRPO 工程 profile。  
范围：只做一次 GRPO full-FT 工程 profile（4 个 N20 task、16 fresh rollouts、1 个 optimizer update）；LoRA 因 pinned native path 未闭环判 NO-GO，不启动第二个 profile。

## 1. 当前权威状态与输入

- GitHub `Back2p/RLSD-Terminal` `main`：`66490f7bff676de7d60d2aa53956a2865a73ba30`。
- `codex/CURRENT_TASK.md` 的 2026-09-28 顶部 addendum 确认 TASK01 五条件 canonical seal 完成，并指定 TASK02 CPU-only audit 后，才允许限定 GPU profile。本文依据该顶部 addendum；文件下方旧状态不覆盖它。
- N20 execution root：`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927`。
- N20 common-survivor manifest SHA256：`6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea`；training parquet SHA256：`bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`。
- 本 profile task selection 固定为该 frozen N20 ordered list 的前四项，不按 reward 选题：`task_000000_86043975`、`task_000000_1ae11682`、`task_000000_7a8866ec`、`task_000000_d4f2a584`。它们与原 training parquet 的前四行顺序一致。
- 这四项的原始 SIF SHA256 均已逐文件复算并匹配 frozen row：
  - `d94c6967a3a704c721099dfb7244462cc2f9ab2ffc6e1a54110e4f098eeca1fe`
  - `083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee`
  - `bfca6d50bc20ebb7aa0daac8cf1403cc8afe3afcbf6ba352d4d06a87dfddef83`
  - `3761c062643a9f133b2826232ed535d5f6f955929808a8543b88c55ce16e521a`
- 4/4 source-tree SHA256 与 source-only provenance 中对应值相等；共同 source commit 为 `99f4c74b75faacf21e53d3dc01df170902e924cb`。注意：source 目录本身不是 Git repository，本轮只交叉核对了 frozen provenance metadata，未从当前目录重新计算 source-tree digest；不重建 source/SIF。
- 每个 task 的 student prompt 仍严格为冻结的 system + task instruction；student rollout wrapper 检查该值与预期完全相同。`oracle_guideline` 与 `reward_spec.ground_truth` 虽存在于通用 parquet sidecar 中，但 GRPO 路径不读取它们作为 student prompt；本 profile 禁止 teacher/critic。
- 四个 prompt 的 canonical JSON SHA256（`sort_keys=True, separators=(',', ':'), ensure_ascii=False`）并与 source-only provenance 对账：
  - `task_000000_86043975`: `1c0675c63759ca1e4f9b9c0a506fb211bdb10bad720e4ac1a30498607b1c59fb`
  - `task_000000_1ae11682`: `0e6c9d5adb00ec1d339edcdc86e166c521956fffb51bc629c9a302bc7fa0a7d1`
  - `task_000000_7a8866ec`: `611e12569c2e8f5a61f38ee288b5cb188acf740bd6aac6885bd9fc1bd62855c9`
  - `task_000000_d4f2a584`: `ac8a6b87a8745b79f870a9712faae0ce52d6a244425f31f7191a1be0e79e87c8`

## 2. Optimizer / scheduler 语义审计

服务器 pinned SkyRL tree：`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/skyrl_fc591_clean/skyrl-train`，HEAD=`fc591709e31e215c0147db748cb03208bb1c9e8b`，工作树干净。实际 pilot launch 的 `PYTHONPATH` 优先导入隔离 overlay：`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train`，并从 N20 `runtime/n20_exec/terminal_rlsd_diag_overlay_20260928_v1` 导入 `terminal_rlsd`。有效 overlay 没有 `.git`；不得把它描述成 HEAD 更新。实际对照哈希如下：

| Effective runtime file | SHA256 | 与 clean pin 对照 |
|---|---|---|
| `skyrl_train/models.py` | `9b8d7dceb28813f7cbc1825ded95bc6708c3cada7a3fa471411d8d40f0b202f7` | 相同 |
| `skyrl_train/workers/fsdp/fsdp_worker.py` | `5432601e5664c372659737436597b538ba7811f9aafb287d4c8af90b26d57843` | 相同 |
| `skyrl_train/workers/worker.py` | `5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477` | **不同**；row-alignment recovery patch |
| `skyrl_train/distributed/fsdp_strategy.py` | `339cd12de3a8ff09df7f7dc189a2f891d3126eec86af1c95aa21288a06e8c568` | 相同 |
| `skyrl_train/distributed/fsdp_utils.py` | `407d13b497c8efcb257d87489136dba085a9a9fb4585f8e377a452a3b5ede288` | 相同 |
| `skyrl_train/inference_engines/vllm/vllm_engine.py` | `e3fb2679e482120c2fad22e277666c59135312b62b89d3c2df83a413cf86b952` | 相同 |
| `skyrl_train/trainer.py` | `504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf` | **不同**；row-alignment recovery patch |

Profile manifest 必须记录 clean base commit + 上述 effective overlay 文件 SHA256，不得仅记录 `fc591...` 来掩盖两个 patched files。

核对源码：

- `skyrl_train/distributed/fsdp_strategy.py` 的 `optimizer_step` 先以 `max_norm` 做 grad clipping；返回的 `grad_norm` 是裁剪前 raw norm；仅当它 finite 时调用一次 `optimizer.step()`，随后至多调用一次 `scheduler.step()`，然后清零梯度。
- `skyrl_train/distributed/fsdp_utils.py` 的 pinned `get_constant_schedule_with_warmup` 在 `num_warmup_steps=0` 时恒定返回 LR factor 1.0，因此训练总 horizon 不改变此 profile 的 LR。
- `skyrl_train/workers/worker.py::ppo_train` 按 `micro_train_batch_size_per_gpu` 切 microbatch；`accumulation_steps = policy_mini_batch_size_per_gpu / micro_train_batch_size_per_gpu`；`policy_update_steps` 统计 microbatch 次数，返回值再除 accumulation steps。不能把该字段、`global_step` 目录名或 scheduler call 等同于 optimizer step；最终以 accounting 与成功的实际 optimizer event 交叉核对。
- 冻结 profile：4 tasks × 4 rollouts/task=16 fresh trajectories；train batch=4，generator samples/task=4，policy minibatch=4，microbatch/GPU=1，SP=2，TP=4，DP=2；每 DP shard 8 rows，8 个 microbatches/accumulation window，因此目标恰为一个实际 optimizer update。若预检解析的 DP/microbatch 不同，禁止启动。

## 3. LoRA 决定：NO-GO

- pinned `FSDPWorker.init_model` 调用 `Actor(...)` 时只传 `target_modules`，未传 `lora_rank/lora_alpha/lora_dropout`。`Actor` 默认 `lora_rank=0`；`get_peft_model` 分支只有 `lora_rank>0` 才执行。故仅配置 `target_modules="all-linear"` 不会启用 adapter。
- FSDP actor 至 vLLM 的冻结同步路径遍历普通 model `state_dict` 并调 `update_weight`/`update_weight_cuda_ipc`；pinned tree 没有已验证的 LoRA adapter add/update/sync 闭环。
- 所以不声称 LoRA 原生可用，不改 pinned 库、不补框架、不占第二次 GPU profile。Task02只做一次 full-FT profile；LoRA后续若要重开，须独立实现和冻结 adapter训练、导出、reload及vLLM同步全链路。

## 4. runtime/config 固定口径

- 模型：`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`；fresh base init；训练 seed=17；resume=none。
- 当前历史 N20 configs 的四方法选定训练超参一致：LR=1e-6、AdamW betas=(0.9,0.999)、weight_decay=0.01、max_grad_norm=1、warmup=0、update_epochs_per_batch=1、bf16、FSDP2、policy SP2、CPU offload、gradient checkpointing、reshard-after-forward、TP4、H8、input budget 36608、每 turn generate budget 4096、temperature 0.7、top_p 0.95、batch 4 × 4 samples、token_mean、advantage batch normalize=false、KL coefficient=0.001。
- GRPO route 使用 `runtime/n20_exec/n20_termigen_adapter.py::N20TermiGenSkyRLEnv`，effective `max_output_chars=20000`。本 profile 不使用另外三臂历史上 16000-char native route；后续新主线统一使用 20000-char wrapper。
- server Python 3.12.14；已核 runtime metadata：torch 2.7.0+cu128、transformers 4.53.0、vLLM 0.9.2、PEFT 0.15.2、Ray 2.44.0、flash-attn 2.8.0.post2、pyarrow 20.0.0、Hydra 1.3.2、OmegaConf 2.3.0。
- source/runtime profile config与派生 parquet固定置于全新 `/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928` 根；绝不复用/覆盖旧 run dirs。rollout 的 `schedule_update=10001` 是 profile-only namespace；按冻结 seed 函数与历史 update1..5做逐 task/sample/turn 碰撞检查，trainer/model seed仍为17。builder 会把唯一的 `/root/formal-v23-logs` bind 重定向到新 profile root，防止写入旧 N20 runtime。派生 parquet、resolved config、运行脚本、adapter、launcher 均在独立 root 留 hash。
- Qwen 模型目录为普通目录（非 symlink），`realpath` 指向冻结路径；共 16,397,486,451 bytes。逐文件指纹已完成：

| 文件 | SHA256 |
|---|---|
| `config.json` | `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| `generation_config.json` | `2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2` |
| `merges.txt` | `8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5` |
| `model-00001-of-00005.safetensors` | `31d6a825ae35f11fb85b195b4c42c146c051e446433125a215336abdf95cbf5f` |
| `model-00002-of-00005.safetensors` | `5991236cea6fe21f3d43cab0f0e84448734fbbe0789816202989f2ddc9d18282` |
| `model-00003-of-00005.safetensors` | `c5185c4794be2d8a9784d5753c9922db38df478ce11f9ed0b415b7304d896836` |
| `model-00004-of-00005.safetensors` | `b5ee7de71fbf17db3d5704e0c8f2bc7d005ca9e1d7ca2aeb19827b0cfcaa917a` |
| `model-00005-of-00005.safetensors` | `20c2d6366ab85c90786ccdd829cd2b9e7d30ef3b2ebbb998280e7e4014b542ff` |
| `model.safetensors.index.json` | `f9fdbcb91c23971c13ec5d5f2573d2349e8f61f2f049371ec699281748fdb1bc` |
| `tokenizer.json` | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` |
| `tokenizer_config.json` | `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` |
| `vocab.json` | `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910` |

## 5. Timing / 预算口径

Pinned SkyRL `trainer.py` 原生包含 setup、step、generate、postprocess、convert-to-training-input、forward/logprobs/reward、advantage、critic+policy train、policy train、update-ref/sync、checkpoint、HF export 等 timer；worker级真实 optimizer count必须独立记录。一个 rollout 的多轮 generation request 数与16条 trajectory分开记录。

`generate` 是包含模型请求和环境交互的 inclusive 区间；不得把它直接称为纯模型时间。terminal command与verifier时间若无法从冻结journal拆开，报告为“generate/env inclusive、子阶段不可分”，不伪造exclusive时间。外部训练墙钟、setup/export/teardown时间、SkyRL计时及每5秒GPU利用率/显存另列；重叠项不相加。Profile仅一次，结果仅工程性能观测，不比较成功率，不用于挑配置。

本次新增主GPU run上限：1×16 rollout、1 optimizer update；若初始化、完整更新或export失败，不重跑第二次。model call前须完成GitHub manifest/hash反向核验、model-free config/data preflight、空目标路径/磁盘guard及GPU空闲核验。训练与profile结果计入本周120小时上限；不启动LoRA、第二框架、Task03或可选实验，直到Task02报告/冻结完成并继续主线。

## 6. 当前状态与 2026-09-28 执行记录

- `TASK02_CPU_AUDIT_PASS`（代码/配置审计）；LoRA `NO_GO_NATIVE_PATH`。
- Qwen config、权重 shard、index 与 tokenizer 文件的 SHA256 已全部完成并与冻结 model path 绑定。
- builder 脚本拒绝已有 profile root，使用 exclusive create，执行输入/配置/唯一 seed namespace 门禁并提供只读 `--verify-only`。所有远端 staging builder 均保留，不删除。
- 前两次远端 build 均在任何 profile-root 写入前停止：第一次是 builder 中第一条 prompt SHA 常量的一字符抄录错误；第二次把正确 SHA `9b8d...` 映射到了错误路径，实际文件是 `skyrl_train/models.py`。独立 Parquet 与 frozen provenance 的 prompt hash 4/4 一致，effective overlay 与 clean pin 对应文件 SHA 已对照；两次都是本地 builder 录入错误，不是 frozen input mismatch，也没有启动模型。
- 更正后的 builder `06a859255207b026631c9e3683270d23b075ff683f658b0948c43378e2901496` 已成功在唯一 profile root 构建派生文件。远端/local SHA 相同。文件摘要：training parquet `4add858f42f15a7c03ee36b4afafdf19b5c1a441b8705bbfc4dd96f060920446`（48,407 bytes）；resolved config `3a7d9ab4d0365b096b9b40dd075c913cf37c8ab18683328f342e1d580e59d1df`（10,222 bytes）；training script `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`；environment adapter `f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051`；launcher `22e251579af3523112903b63bd876a71058daeed34622ca20d53ac578eef6c4f`；seed map `b427c25ea20b0ce1cf9e349488e5d780fac69ca118b14f244e339c0000ed758b`（2,047 bytes）。
- 首次 `--verify-only` 没有发现 profile 文件/hash 损坏；它暴露的是 verifier 把 build 时的 free-disk 数值和即时 GPU utilization 也按不可变输入逐字节比较。两者本来是瞬时快照。校验器现已改成只比较稳定的输入 identity/hash/版本，同时在每次运行时重新执行磁盘 guard 和 8 张 GPU 显存空闲检查。
- `803cad6` 已提交并反向核验 verifier 与 seal helper。该版远端 `--verify-only` 完成全部外部输入/hash检查后，在 derived-artifact loop 因把字符串型 `builder_script_sha256` 当作字典而停止；这是校验器字段分支遗漏，不是任何输入或派生文件 hash 不一致。当前修复将严格核对生成 builder 的固定 SHA `06a859...`，并跳过对字符串字段的路径访问；修订须再次提交、反向核验和远端 model-free verify。
- 服务器当前只读快照：`lh4090-node031`；最新 pre-model attestation 时 `/mnt/data` 可用 `2,166,904,266,752` bytes（高于 1.1 TB guard）；8×RTX 4090 memory.used 均为 0 MiB。profile root 有 staged config/data/manifest/seed map/runtime/launcher 和候选 attestation；runner log、start/exit status、metrics/accounting、checkpoint、export 均不存在/为空。发现的 `aw_tb_20260901` 是 loopback proxy，不属于本任务，未触碰。
- 本地只读复制的 profile manifest SHA256=`a2429656217836b6021248e2a64949bc8b01900c763ea68886e30aa3921b7de5`；candidate pre-model attestation SHA256=`be0a9875a6b07bc7a117da90214a598952f82b4a5f000eda6367089aaf7e9ef9`，其中绑定前者、当前 main `67eacf...`、当前磁盘与GPU状态。8 个远端profile artifacts 与 manifest 中记录的 SHA256 逐项相符；另 8 个生成器/effective SkyRL 源文件也与 manifest 中对应摘要完全相符。
- `TASK02_PROFILE_FROZEN_PRE_MODEL_CALL`：pre-model package commit `46fe71e42b0bd4ac15870d1f8bf12f49b40d96f0` 的 16/16 SHA256 reverse-fetch PASS；状态记录 commit `cc27554e334d3df28e9466d4a76944c219b1c40c` 及协议文档已反向核验；最终远端 builder `--verify-only` 返回 `TASK02_MODEL_FREE_PRELAUNCH_PREFLIGHT_PASS`。当时可用磁盘 `2,166,904,262,656` bytes，八张GPU显存均为0 MiB。冻结资产未改，profile 尚未启动。现在允许且只允许启动一次 16 fresh rollouts / 1 successful optimizer update 的 GRPO full-FT工程 profile。

## 7. Pre-model evidence package layout

The exact server-derived bytes are committed under GitHub evidence root
`docs/evidence/formal_v23_weekly_task02_profile_20260928/`. The `inputs/`
subdirectory contains the profile manifest, pre-model attestation, rollout
seed map, parquet, resolved config, training-script copy, adapter copy, and
launcher copy. The `runtime/` subdirectory contains the exact build-generator
script named by the profile manifest plus all seven effective SkyRL runtime
files named under `input_evidence.effective_skyrl_runtime` (including the two
files that differ from the clean pin). These are byte-for-byte copies, not
edits. Model shards, SIF images, and task source trees remain external frozen
assets; their full paths, sizes/hashes, and the source-tree provenance scope
are recorded in the manifest/document. No model call is authorized merely by
staging or committing this package; authorization starts only after commit
reverse-fetch, the post-commit status record, and a final prelaunch verify.

The verifier's build-time disk/GPU values are recorded as historical snapshots,
not treated as immutable identity. Each prelaunch run independently requires
current free disk >= 1.1 TB and all eight GPU memory allocations to be zero.

## 8. Post-run efficiency evidence reconciliation (2026-09-29)

The completed profile's raw GPU sampler was still present on `lh4090-node031`
but had not been copied into the repository evidence package. It has now been
copied byte-for-byte to
`docs/evidence/runtime_profile/skyrl_fullft_gpu_util.csv`; local SHA256
`9bc115582c5a40e5e9884d83d4790979341d48eebe2b2fc5d15b064c7600bfe5` matched
the remote run file. Reanalysis yields 202 samples per GPU (1,616 rows total),
54/202 samples (26.7%) with all eight GPUs below 10%, and a longest consecutive
low-util interval of 12 samples (about 60.0 seconds). Its cause is UNKNOWN; the
telemetry alone does not distinguish rollout, environment, synchronization, or
other waiting.

The reconciled values and calculations are in
`docs/evidence/runtime_profile/skyrl_fullft_phase_timing.json`. Per-GPU mean
utilization and peak memory reproduce the prior report. Inclusive/nested
SkyRL timers remain non-additive; model-load, vLLM-init, terminal-command,
verifier, and weight-sync exclusive durations are not available and are left
UNKNOWN rather than inferred. The short run therefore establishes an observed
throughput and utilization profile, but not causal attribution of the idle
intervals.

LoRA status is frozen as `LORA_FEASIBILITY_BLOCKED` for the pinned native path:
the actor initializes with rank zero unless rank parameters are explicitly
passed, and the pinned vLLM sync path has no verified adapter synchronization.
No LoRA benchmark was run. A read-only environment inventory also records
`SECOND_FRAMEWORK_NOT_READY`: `verl` and `trl` occur in unrelated Python
environments, but neither is installed in the active pinned Task02 runtime or
verified against the same Terminal adapter without interface refactoring. No
framework was installed or benchmarked. Structured evidence is under
`docs/evidence/runtime_profile/`.
