# Task118 DEV40 身份核验

## 评估对象与来源

本任务只评估 Task117 生成并由 Task116 独立核验的 `M2_POSTHOC_CANDIDATE`。候选模型固定为：

- 模型目录：`/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE`
- 模型树 SHA256：`56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e`
- Task117 Merge receipt SHA256：`09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9`
- Task116 verdict SHA256：`284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d`

Task115 仍为 `FAILED / ONE_SHOT_CONSUMED`，原始 SFT completion receipt 不存在。Task118 只把 Task116 的 `ARTIFACT_CANDIDATE_VERIFIED` 及 Task117 的 `POSTHOC_CPU_MERGE_COMPLETE` 作为候选来源依据，不补造 Task115 成功凭证，也不调用旧 Merge 合同。

## 固定评估对象

- DEV40 manifest：`/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_m0_m2_eval_manifest_v1.json`
- manifest SHA256：`abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`
- 40 个有序 `(task_id, eval_seed, eval_slot)` 槽位，不替换、不重排。
- Task97 冻结 TRAIN10 与这 10 个 DEV 任务按 task ID 验证不重叠。
- N20 evaluator core SHA256：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`
- Task86 paired harness SHA256：`3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`

执行器复用冻结 Task86 core；只改模型身份、独立输出目录和来源回执，不改任务、奖励、解析器、Verifier 或推理语义。模型配置以 BF16、TP4、固定 temperature/top-p/top-k/min-p、每轮 4096 token、H8、36,608 输入 token 上限、原 stop strings 和最多 320 次请求运行。

## 历史对照身份

在评估前重新核验 M0、旧 M2、M3 的已封存 summary、trajectories、RUN_STARTED、模型身份、冻结 manifest、评估 core/harness、Tokenizer、提示词 token IDs、DEV SIF/源代码/Verifier 及任务顺序。固定历史成绩为：

| 对照 | 固定 DEV40 | Summary SHA256 | Trajectories SHA256 |
|---|---:|---|---|
| M0 | 20/40 (50%) | `67faed59ef3be2ed6889d8a2662563c0a90880aba9c92c1bca1e4fe45b4bb7be` | `662589fff453b02e571eb4fa26c827c97f1cd81f243d2de2f777649ad299d899` |
| 旧 M2 | 9/40 (22.5%) | `277fb44a51b9c32b76517a0ec733c2d726780e17c9fe27a2d4fe1a7ba2b7e99b` | `77459dddd06e8f3836f2ee1fe9f5539064d77126821063c9152c656c71fbba0d` |
| M3 | 24/40 (60%) | `c170db980de06c13769abdc06f5b94717e3fb0971e64becec975732dd3151516` | `dda9fbdd7fe53c3a1be1a12f4e05cd658ee42071f39015ef93c49c81a5d878d7` |

M0 的实时目录会在候选评估前重新逐文件计算并与冻结树 SHA `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` 比较。Task117 candidate、M0、M2、M3 的 Tokenizer 文件及 10 个 Task prompt token IDs 必须与历史 M0 一致。

### 历史推理运行时证据边界

M3 的 `RUN_STARTED.json` 未写入 paired-harness SHA。其 harness 身份仅在该运行文件中缺失时，由同一 M3 评估的持久化 `M3_PREFLIGHT.json` 与已消费 `M3_EVAL_CLAIM.json` 共同补证：两文件各自必须匹配冻结 SHA；两者均绑定相同的 DEV40 manifest、Task86 evaluator harness/core、M3 adapter 和模型树，claim 还绑定该 preflight 文件 SHA；M3 `RUN_STARTED` 则绑定该 claim SHA 与 manifest/core。若 `RUN_STARTED` 自带 harness SHA，则它必须与冻结值一致。该旁证不等于 M3 `RUN_STARTED` 自身记录了 harness SHA，审计收据会明确保留这个记录缺口。

历史 M0 的 RUN_STARTED 绑定了固定 Python 可执行文件/前缀、Python 版本、Task86 evaluator/harness、Python path、SkyRL commit 和 `func_timeout` 身份，但没有单独记录 vLLM 版本或整个推理依赖锁文件的哈希。

因此，当前预检将核验当前 vLLM 版本为 0.9.2，且 vLLM、Transformers、PyTorch、Tokenizers、Safetensors 的安装文件（含 distribution RECORD）ctime 均早于历史 M0 的 `started_unix`；同时核对当前模块路径、版本和完整评估代码身份。这能提供强的固定环境连续性证据，但不是事后恢复出的历史 package-lock 哈希。若现场核验发现运行时文件晚于 M0、版本不符或其他影响可比性的差异，必须在 claim 前停止为 `COMPARATOR_NOT_EQUIVALENT`。

## 一次性与结果边界

新 claim、资源快照、预检文件和 run root 均使用 Task118 独立路径。未完成所有门禁前不创建 claim、不加载候选模型、不调用 vLLM。claim 创建后只允许一次完整运行，禁止 retry/resume/补跑缺失槽位。

即使完成，结果也只是同一固定、已反复观察的 in-pool DEV40 上的开发诊断，不代表独立泛化、统计显著性，也不能把 Task115 改写为标准 SFT 完成。

## Task118 最终现场

Task118 的 revision-02 preflight 通过，但唯一正式 launch 在 vLLM engine configuration 的 CUDA device-capability 查询阶段失败。Claim SHA256 为 `f4b93df71e0b6780b75fe7de3c311b66d5bf921f3b392cf233e41a65d5290240`，failure receipt SHA256 为 `4a94bff06d2c7995390bf38b1157e194661d6ef195f5afe218f8d1a9eed9ecdc`。Task118 状态为 `FAILED / ONE_SHOT_CONSUMED`，候选模型结果为 `NOT EVALUATED`；不将本次记为 0/40。具体故障和各证据摘要见 [TASK118_DEV40_EVAL_REPORT.md](TASK118_DEV40_EVAL_REPORT.md) 与 [TASK118_EVAL_OUTCOME.json](TASK118_EVAL_OUTCOME.json)。任何后续评估需另行授权、另立任务和新 claim。
