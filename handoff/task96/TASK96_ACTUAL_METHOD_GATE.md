# Task96 实际方法门与 Phase A 预检记录

记录时间：2026-10-19 20:04 CST  
结论：`PHASE_A_PASS_PENDING_ONE_SHOT_AUTHORIZATION`。本记录不表示训练已启动。

## 1. 冻结实验身份

- 初始化：Task86 M2 merged-SFT，模型树 SHA256 `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6`，merge receipt `1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00`。
- 目标方法：Hindsight Turn Credit only；episode advantage 上按冻结 Task16 公式计算 `z=clip((score-mean(score))/(std(score)+1e-6),-1,1)`、`A_turn=A_episode*(1+0.5*z)`。RLSD/teacher 关闭。
- 冻结预算：seed17、LR `1e-6`、KL `0.001`、训练采样 temperature `0.7` / top-p `0.95`、TP4/SP2、H8、5 个 global updates、80 条 fresh TRAIN rollout；若正式运行首批 Critic 不是 16/16 valid、fallback 非零或 turn-credit variation 不非平凡，必须在 optimizer 前 fail closed。
- Task96 execution plan SHA256：`193f51f71861c98dac8f0756ca067b187c1d282c312adee2580effca68da79ff`。
- resolved config canonical SHA256：`75073402fb12ee6a251d6fb46f581b0df49bd59de8fc941ea8dacc77d3409978`；resolved config file SHA256：`7275fa7b0e046eef7bb1d8e14a1efebebb8585b64bd63bd74d0156356262d685`。该文件的 `data.train_data` 明确指向 Task86 `grpo_train10_schedule_seed17_recovery03.parquet`。

## 2. Task86 TRAIN10 与 DEV 隔离

实际训练数据不是 Task83 的 N20 20-task parquet。N20 manifest/parquet 在此处只作为 Task86 split 和历史 provenance 的冻结上游来源；resolved production config 的训练输入是 Task86 TRAIN10 parquet，SHA256 `5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c`。Task86 schedule SHA256 为 `85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94`，共20行、10个唯一 TRAIN task，每个在 schedule 中出现2次；Heldout DEV 任务交集为空。5个 update 各选4个不同 task、每 task 4个 rollout。

| TRAIN task | 冻结 SIF SHA256 |
|---|---|
| `task_000000_15ad2bda` | `1bf4b43aebe51dd7b8b84e343ce83227bfb8116e907d020e5601c4d489fdd253` |
| `task_000000_1ae11682` | `083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee` |
| `task_000000_4ad2b6d1` | `1fb0b4ec3f1efe3a0cba008463b1abe81382e6c49d83a8576a04622b8d739108` |
| `task_000000_7a8866ec` | `bfca6d50bc20ebb7aa0daac8cf1403cc8afe3afcbf6ba352d4d06a87dfddef83` |
| `task_000000_86043975` | `d94c6967a3a704c721099dfb7244462cc2f9ab2ffc6e1a54110e4f098eeca1fe` |
| `task_000000_99eebca3` | `8ccfd1a3cd059094b7cfc24b8029dfe83748f8891d76a4689b13cc7ec2c34497` |
| `task_000000_cc48ff40` | `5a214095c3ab9ce2e01a36cea5b825d9a3040b270ada1289435042dc0750f1ce` |
| `task_000000_d4f2a584` | `3761c062643a9f133b2826232ed535d5f6f955929808a8543b88c55ce16e521a` |
| `task_000000_ed4f1aa3` | `11c6bac18eae2ae1bcb67bd8c679edac438c235b2e53532029318254fc71f0c2` |
| `task_000000_f4786414` | `31299a8f94db4c0ddb932c7af18f80ff45f0d8dc64bd14e6c8bcd5da87895cf9` |

The live model-free preflight recomputes the Task86 split/schedule bindings, validates all ten referenced SIF byte hashes, and rejects any task outside TRAIN10. Its exact Task86 split file SHA256 is `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`.

## 3. 实际方法生效门

| 层 | 证据 | 结果 |
|---|---|---|
| 最终 resolved config 顶层 `turn_credit.condition` | 实际服务器 bundle 的 `resolved_grpo.json` | `hindsight` |
| 嵌套 `trainer.turn_credit.condition` | 同一 resolved config | `hindsight` |
| Task95 V6 旧错配负控 | Task96 preflight 读取旧顶层 `grpo` / 嵌套 `hindsight` 配置并拒绝 | PASS，零 claim/model call |
| 实际 Ray child 配置解析 | Ray child 从封存 config 调用 `task96_assert_hindsight_method(..., require_strict_gate=True)` | `hindsight`；`TASK95_HINDSIGHT_STRICT_GATE=1`；物理 GPU UUID 与预期8卡一致 |
| 生产训练数据 metadata 生成 | `TurnCreditTrainerMixin.convert_to_training_input` 的 CPU 测试 | PASS：写入 `turn_credit_condition=hindsight`、turn metadata、seed17 |
| 真实训练 batch metadata 与 Worker `self.cfg` 一致 | 生产 `compute_advantages_and_returns` 在计算方法前检查，失败则在 optimizer 前抛错；CPU 正/负向测试覆盖 | 防护 PASS；真实 batch 尚未生成，必须在首批实际运行再次通过 |
| Critic/credit batch gate | CPU 测试覆盖 16行、schema、raw response、fallback、zero advantage、turn variation；实际代码在 fsync provenance 后、optimizer 前执行 | PASS（model-free）；真实 Critic 输出尚未发生 |

重要证据边界：已封存 GPU-probe JSON 中字段 `worker_training_metadata_condition` 实际读取的是 config 字段，不是生成后的 `TrainingInputBatch.metadata`，因此不把它当成 metadata 证明。metadata 目前由生产转换器 CPU 测试证明；真实 batch 的一致性由实际 Worker 的 pre-optimizer gate 在训练时证明。GPU probe 证明了真实 Ray 子进程看到8张预期 GPU、导入 Task96 trainer 并解析出有效 Hindsight 配置，但没有实例化 FSDP policy，也没有执行模型/生成/critic。

Task16 Critic身份绑定：Qwen/Qwen3-8B revision `b968826d9c46dd6066d109eabc6255188de91218`，模型树 `573fd0c07b9e94208f7dccbd9cd54eefc1791693d47010aaea87e7317aeede89`，config SHA256 `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`。训练策略仍是 M2；Critic 仅用于 Hindsight per-turn score。严格 JSON 与输出预算为1024 tokens。真实运行首批要求16/16 valid、fallback=0，证据逐条落盘，并确认非平凡 `A_turn` variation。

## 4. 真实入口、运行时与源码绑定

- Python：Task83 V2 pinned Python `3.12.14`，`/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`。
- 实际 Task96 trainer：SHA256 `3e40b001693e4c1ef0b9461e61d83b3f19ab567368aa51cc3979aaff38f8f8e943`。
- Task83 trainer：`001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`。
- 实际导入的 SkyRL worker：`skyrl_train.workers.worker`，路径 `/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train/skyrl_train/workers/worker.py`，SHA256 `98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4`。
- PPO utilities SHA256 `81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df`；generator SHA256 `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b`；utils SHA256 `5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3`；SkyRL commit `fc591709e31e215c0147db748cb03208bb1c9e8b`。
- Task96 runtime source bytes match GitHub commit `4e94e60943a3d169f7241cc1edcc2b432cc81b4a`. The active branch later added a non-scientific field-label correction at `7890772`; the already sealed server bundle intentionally remains byte-bound to `4e94e60`. No training logic differs. The original probe field described above is explicitly excluded from evidence claims.
- 当前分支 HEAD 的 runner SHA256 是 `f70444594863ab8253b8450978d69a4ee9c07d0b8c4ee1c9d9b608a951a50b43`；运行包中被 plan 绑定的 runner SHA256 是 `565a5d4741481f6ee3b9014903d8cdf3cdd83366c4e73ee5ef234c66df5a90dc`。两者的唯一差异是 probe 字段命名及对应测试断言；已执行 bundle 使用的旧字段不作为 metadata 证据，Hindsight 实际逻辑不变。
- GitHub blob IDs reverse-verified at `4e94e60`: runner `df0c9ea7cedaa78505a608f5a041575e45355989`; preflight `84ebc406f5d59863867e7cc81b1cd2df81dfc00a`; trainer `672f0992873220648b50fa716915d3f5f85e5a79`; Ray child hook `38f19566445ba06e70f05749a898a80268cbcaa4`; M2 template override `e1544893ee7b44256292f4823fe21ab13ec158ae`. Each matches the corresponding local commit tree object; the server plan pins the actual SHA256 file bytes.
- CPU/model-free suite: **27/27 PASS**. The suite includes the Task95 config mismatch negative control, production metadata conversion, strict gate and pre-optimizer blocking, critic completeness/fallback/variation, Task16 model identity, GPU UUID normalization and parent/child evidence validation.

## 5. GPU、主存、磁盘与下游 evaluator gate

2026-10-19 20:00 CST 左右的新鲜快照：8张预期 RTX4090 UUID 均为0 MiB、无 compute PID；Ray 父/子分别看到全部8张预期 UUID，Ray 已正常 shutdown。父/子进程未导入 `transformers` 或 `vllm`；模型/生成/更新/critic/teacher/endpoint计数全部为0。

| 资源门 | 数值 |
|---|---:|
| 可用盘（visibility probe 后） | 780,480,372,736 bytes |
| Task96 reservation | 272,790,151,168 bytes |
| projected free | 507,690,221,568 bytes |
| Task96 guard | 68,719,476,736 bytes（64 GiB） |
| guard 上方余量 | 438,970,744,832 bytes |
| MemAvailable | 526,655,651,840 bytes |
| 历史1TB线 | 未启用 |

DEV evaluator 使用 Task86 已落盘 M3 正式 preflight `M3_PREFLIGHT.json`，其中存在顶层 `free_bytes`。我用相同的 N20 core 模块、实际 `core.run_base` 与 M3 adapter globals、`DISK_GUARD_BYTES=64 GiB` 做了正负控制：正控接受记录及当前 free bytes 后，只因已存在的 M3 run root 而在首个副作用前停止；负控将 `free_bytes=guard-1` 后，在 run-root 检查前被64-GiB guard拒绝。该检查写入0文件、调用0模型。核心 SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`。Task96 最终模型完成并导出后仍需建立它自己的持久化 evaluation preflight，再做 fresh resource gate。

## 6. Claim与当前状态

服务器 bundle：`/mnt/data/ywj/task96_hindsight_20261019_bundle_v1`；operation root已存在且是Task96专属。Task96 run root `/mnt/data/ywj/task96_hindsight_20261019_v1` 仍不存在，`TASK96_H_TRAIN_CLAIM` 不存在，`RUN_STARTED` 不存在。Task95 V6 原 root仍存在且未被修改；Task96 preflight记录未发现Task95相关活跃训练进程。没有清理、覆盖、恢复或重试任何Task95资产。

已封存的 prepare attestation为 `TASK96_H_PREPARED_MODEL_FREE_NO_AUTHORIZATION`；launcher-equivalent preflight为 `TASK96_LAUNCHER_EQUIVALENT_PREFLIGHT_PASS_PENDING_ONE_SHOT_AUTHORIZATION`，attestation SHA256 `7483e80ac468aaef2b574f36a9636b5ee5b35d92eff91617a4acf05669ddc2ee`，GPU visibility probe SHA256 `41b7e18c7c0d7a36a0622a00b9f3ed2810aab67830ecc65e26d9c2da9e7fe103`，worker-startup spy SHA256 `cc60c0eb758ca3bfe2b838913c9650db616af20a6c5c0a356b5d5eac5ed29015`。此刻尚未生成或消费训练授权/claim。只有本报告提交并从GitHub反向核验、且 dispatch 前 fresh preflight 仍通过，才允许消耗本Task96唯一训练claim；之后任何失败均永久停止，不重试。

Task95 V6 的29条rollout、158次 generation request、1次日志所记GRPO update仍是 `INVALID_METHOD_CONFIG / TERMINATED / CLAIM_CONSUMED` 工程证据，不进入方法结果。Task96尚无科学结果，M3 24/40（60%）仍为当前最佳完整DEV结果。
