# Task102 证据索引与限制

服务器根目录：`/mnt/data/ywj/task86_sft_grpo_20261018`。本索引只列只读证据位置、摘要哈希及字段覆盖，不复制完整assistant原文、API凭据或大型轨迹。

## 运行目录和主结果文件

| 模型 | Run root（相对服务器任务根） | summary SHA256 | trajectories SHA256 | assistant_outputs SHA256 |
|---|---|---|---|---|
| M0 | `runs/task86_m0_m2_eval_v1/M0` | `67faed59ef3be2ed6889d8a2662563c0a90880aba9c92c1bca1e4fe45b4bb7be` | `662589fff453b02e571eb4fa26c827c97f1cd81f243d2de2f777649ad299d899` | `df0af46ff62a4e8a9a9bc09f36f81fa894ccd517f3e52599e1f8ffbb116e8646` |
| M2 | `runs/task86_m0_m2_eval_v1/M2` | `277fb44a51b9c32b76517a0ec733c2d726780e17c9fe27a2d4fe1a7ba2b7e99b` | `77459dddd06e8f3836f2ee1fe9f5539064d77126821063c9152c656c71fbba0d` | `bc5db9244127f21b994d3ec706ac2411dfb5cb03a1094cbf5b54a37bda64cd93` |
| M3 | `runs/task86_m3_eval_v2/M3` | `c170db980de06c13769abdc06f5b94717e3fb0971e64becec975732dd3151516` | `dda9fbdd7fe53c3a1be1a12f4e05cd658ee42071f39015ef93c49c81a5d878d7` | `d5a92f5b33a32dc16c7c8342f883138bd69e2798891c85938c9523b0fefcf798` |
| Qwen3-8B | `raw_qwen3_8b_dev40_v1/run` | `3a76aac61d16c8c7c483653b07bb1289bdd7dbcc3e4fb5b87fd2d1a778711cef` | `6538632cf0e21b1ff59f2b77ddefeead02c4d92f329e01f4981ce4e9a07a4d89` | `cc7d97c378f8fd97329c67babf5cb728e16c0fb91f9ce0b2bba67e55551d27cf` |
| DeepSeek Flash | `deepseek_flash_dev40_v2/run` | `04908541facba02de695b07c306cac476b11713db3cf3704ba295612b4aa87e2` | `d9bccd5bf3c8337cf04a19b95f1230c2eceaa53cdba9af837b6717fbc53f3f41` | `d5f918459847c27e95734eceb5c288c0d94eb49fab6b7e8acd4bb83c2f2ecea` |
| DeepSeek V4 Pro | `deepseek_v4_pro_dev40_v1/run` | `fdcf26dd648bf7aa2ae012cdb759d382a671543cef46c120831d37e8940c68c0` | `6e7100a3a084c671d353f951d377d082bbd1eaa5f304c63c3d06f66f86b7c125` | `8c58bda7f9016ff2c5ad9b0a04ccf0f5fb88ca566fb396baf280b9037a5b84dc` |

assistant output hashes仅作完整性索引。原始文件含模型文本，不包含在GitHub handoff中。

## Evaluator、manifest与模型身份

- Task86冻结源manifest SHA256：`abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`。
- 标准Qwen评估manifest SHA256：`7a6c892f57dccb326184bcae24390e1ace13edb8017c64a5f61c4e001652f0b9`。文件哈希不同，但40个`(task_id, eval_seed, eval_slot)`键经核对完全一致。
- M0/M2/M3/Qwen共享的本地 evaluator core SHA256：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`。
- API run-start记录提供provider/model alias、claim和manifest信息，但未独立证明Evaluator源SHA完全相同。因此槽位可配对；API执行器等价性为PARTIAL。
- Qwen checkpoint：`/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`；tree SHA `573fd0c07b9e94208f7dccbd9cd54eefc1791693d47010aaea87e7317aeede89`；config SHA `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`。这是标准`Qwen3-8B`，非`Qwen3-8B-Base`，且上游revision未固定。
- M0：`/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17`。
- M2：`/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03`。
- M3：`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy`。

## 轨迹/journal字段覆盖

六次运行的动作journal含`action_type`、`command`、`effective_seed`、`episode_id`、`raw_assistant_text`、`rollout_slot`、`screen_rank`、`task_id`、`tests_exposed_to_student`、`timestamp`、`turn_index`等。检查字段并集时未找到stdout、stderr、observation、verifier receipt、returncode或exit_code；trajectory另存有部分turn级metadata（包括return code、parser/invalid-action计数、finish/termination和reward）。

Journal文件数：M0 40、M2 40、M3 40、Qwen 40、Flash 39、V4 Pro 36。缺journal不代表缺trajectory；最终计分以完整summary/trajectory为准。API原始assistant输出留在服务器。

因此，命令字符串与turn级rc只能支持有限行为描述，不能证明环境状态或Verifier为何拒绝；非零rc可能随后恢复；parser事件可能最终成功。最小缺失证据：准确prompt/每轮observation、stdout/stderr、cwd/mount身份、与原始输出关联的parser结果、终态文件/状态、verifier断言及receipt。

## API usage

| API模型 | Requests | Prompt tokens | Cache hit | Cache miss | Completion tokens | 总token | Runner上界估算 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Flash | 262 | 363,660 | 293,632 | 70,028 | 74,893 | 438,553 | ¥1.326464 |
| V4 Pro | 168 | 208,030 | 168,320 | 39,710 | 338,345 | 546,375 | ¥16.144458 |

费用是运行器账本上界估算，不是供应商账单。未把API教师分数解释成蒸馏结果，也未将API轨迹视为合格训练集。

## 数据边界

该包只含aggregate score、文件hash、有限代表命令和字段摘要。不要把完整prompt/assistant文本上传为训练数据。未来训练前必须另外确认TRAIN-only来源、环境与Verifier认证、动作span和完整反馈；不能将反复查看的DEV40结果用于训练后仍以旧DEV40宣称独立效果。
