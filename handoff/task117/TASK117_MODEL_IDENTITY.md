# Task117 模型身份与来源链

## 身份链

| 节点 | 身份 / 状态 | SHA256 |
|---|---|---|
| M0 初始化模型 | 服务器冻结目录，14 个文件 | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` |
| M0 receipt | Task83 merge recovery receipt | `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402` |
| Task115 Adapter | 11 个文件，46,603,507 bytes；候选来源 | `7588c5f71f47f186aef538cbe20b52d0eba2cde0ee4df44222e050631440733b` |
| Adapter safetensors | `adapter_model.safetensors` | `aa397321f813d8b332b86d0ccb87bb307f5d58cef2267a7880286608634678c6` |
| Task116 verdict | `ARTIFACT_CANDIDATE_VERIFIED` | `284379da3398c9fb18eec505a0f1470411d9915609228804294152c3f346929d` |
| Task117 runner source | commit `57738d48a290540a554e7a05f4c20dcfa82a91b6` | runner SHA `a59b461272a1a1fb8ff58908993c08cd2d51ad1d81790b308fc73c4d231810ed` |
| Task117 claim | `TASK117_POSTHOC_MERGE_CLAIM_V1`, consumed once | `225a8e03e68173dfebdbfa25054ee1ee732e1163687aa0e58a7326bc127f5671` |
| Merged output | `M2_POSTHOC_CANDIDATE`, 14 files | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` |
| Task117 merge receipt | `POSTHOC_CPU_MERGE_COMPLETE` | `09d53fd3aa3ccbbb94dd1b5c651c028d27c394f3e8291586eb2a746f669bb3a9` |

## 产物位置

- 模型目录：`/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/models/M2_POSTHOC_CANDIDATE`
- Receipt：`/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/status/TASK117_MERGE_RECEIPT.json`
- Claim：`/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/status/TASK117_POSTHOC_MERGE_CLAIM.json`
- 事件日志：`/mnt/data/ywj/task117_posthoc_cpu_merge_20261021/evidence/TASK117_MERGE_EVENTS.jsonl`

大型权重保留在受控服务器；本分支不包含模型权重，只提交小型身份 receipt 和证据摘要。

## 明确不代表什么

- Task115 仍是 `FAILED / ONE_SHOT_CONSUMED`；原始 SFT completion receipt 缺失，不能补造。
- Task117 是基于 Task116 post-hoc verdict 的新 Merge 合同，不是 Task115 原合同的成功延续。
- 产物不得命名或登记为标准 `M2′` / `SFT_ONLY_COMPLETE`。
- 没有执行 forward、generation、GRPO、DEV40 或其他能力评估；尚无新模型成功率结果。
