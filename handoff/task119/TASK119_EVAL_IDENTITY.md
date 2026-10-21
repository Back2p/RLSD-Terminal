# Task119｜评估输入身份与执行边界

## 输入身份

| 输入 | 冻结身份 |
|---|---|
| Task118 根因基线 | `2791a2227cc308a458177316ac65aa4e549286e8` |
| 新执行分支 | `codex/task119-vllm-gpu-device-map-20261021` |
| 候选模型 | `M2_POSTHOC_CANDIDATE`，树 SHA256 `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` |
| Task117 独立 Merge receipt | SHA256 `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9`，状态 `POSTHOC_CPU_MERGE_COMPLETE` |
| Task116 Adapter verdict | SHA256 `284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d`，`ARTIFACT_CANDIDATE_VERIFIED` |
| Task115 | `FAILED / ONE_SHOT_CONSUMED`；原始 SFT completion receipt 缺失；不伪造或补写 |
| DEV40 manifest | SHA256 `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` |
| Evaluator harness | SHA256 `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4` |
| Frozen N20 evaluator core | SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272` |

Task117 receipt和候选路径会在服务器正式预检中重新读取并逐文件计算 SHA；上表固定值不是对当前服务器文件状态的替代。

## Task118 与 Task119 隔离

Task118 原 claim SHA256：`f4b93df71e0b6780b75fe7de3c311b66d5bf921f3b392cf233e41a65d5290240`，永久封存。Task119 使用完全独立的根目录 `/mnt/data/ywj/task119_posthoc_sft_dev40_20261021/`、状态路径、claim、运行目录和完成回执。Task119 部署不得写入 Task118 目录，也不得把 Task118 失败记录变成 Task119 的成功证据。

## 冻结评估范围

- 相同的 40 个 Task86 配对 DEV 槽位、任务镜像、Verifier、生成参数和 tokenizer。
- H8、TP4、BF16；最多 320 次生成请求。
- 唯一一次候选模型评估；禁止 retry、resume、补跑或自动更换设备。
- 不执行 SFT、Merge、GRPO 或其他模型训练。
- 这是反复观察过的 in-pool DEV40 开发诊断，不是独立 blind 泛化结论。

## Task119 独立授权记录

按用户提供的 Supervisor 指令记录为单次、有条件的 DEV40 评估授权；GPU 使用权依据用户此前确认服务器 GPU 可供其使用的许可。运行记录中的 `authorization_id` 只作为 Task119 的执行追踪编号，不宣称管理员签发或管理员批准。若无法确认八张 GPU 独占可用，必须在 claim 前停止。

## 当前执行阶段

服务器固定 Python 3.12.14 下的 Task119 CPU 回归为 14/14，Task118 回归为 24/24；model-free preflight 通过，候选、DEV40 manifest、运行时和资源门禁符合该时点冻结值。

真实 vLLM 0.9.2 设备探针因 CUDA Driver API PCI 身份与 `nvidia-smi` PCI 字符串比较未通过而退出。探针没有完成 capability/TP4 验证，故 Task119 当前为 `PRECLAIM_BLOCKED`。Task119 claim 和 runs 目录均未创建，模型加载 0、生成请求 0，候选仍为 `NOT EVALUATED`。Task118 原 claim 与现场未改动。详见 `TASK119_PRECLAIM_REPORT.md`。
