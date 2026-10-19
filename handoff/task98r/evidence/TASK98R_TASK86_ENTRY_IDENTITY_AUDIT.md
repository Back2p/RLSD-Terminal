# Task98-R：Task86 成功入口身份审计

审计目的：只读核对 Task86 已完成 SFT、GRPO 和 M3 DEV40 评估的实际 claim/receipt 与入口源码 SHA，为 Task98 生产 runner 设计提供可信参考。本文记录 Task86 身份，不授权复用 Task86 的固定路径、claim、模型产物或评估计划。

## 结论摘要

| 阶段 | 服务器证据与入口 SHA | 判定 |
|---|---|---|
| SFT Recovery-03 | claim 中 runner SHA `79abc7aac96c6b5b8786b2c36753abe729c8d5878c4132c1b00c4b09d37cd307` 与服务器入口一致；SFT receipt `7769a88fcce5322be6014b6e2dfa5508f9ad11c461d751a6752fa8435fc96aa9`；17 updates、135 Action examples、1 zero-weight pad | VERIFIED |
| Adapter 与 merge | adapter tree `86c321bd9efea2cb42517117ad3c3b5c4e0a686504e800c15c9112a013cd611f`；merge claim `7cfba55fe587fa3d2de6eac9822cf35d4bf147c1a78b4f1a4d5cd3733941374c`；merge receipt `1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00`，绑定同一 adapter、冻结 M0 和 M2 tree `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6` | VERIFIED |
| GRPO Recovery-04 RayChildFix | runner `2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd`；preflight `e0ab293f262f7ce13c27b0db725196808c827f48286fe866cfe5e33bca0fd51c`；Ray hook `c3aa1764dbb06b7a61a21e98dc2730bcde59b3da7210f57cf1d8188e18950ebb`；template override `a563a8382b9af12d80c9747f84bcb1f508191483e841e13d10270ff17501cb5f`；Task83 trainer `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915` | VERIFIED |
| GRPO plan/authorization/claim | execution plan `4778f1360e9a3326fe6b54d72dc4bb2afd3907e7f188b7a0cfc90aff84ee4b97`；authorization `2efcaf25101db1842e9df466608a343461825d4e90d6a8dc7338b6ea47933208`；claim `a4e3e7d325dde719e6d7980571bc26abe5bcde82e2cea4ca20a692829cdb364c`。Plan path/SHA 与服务器实际 runner 相符，claim/worker/exit 绑定同一 plan | VERIFIED |
| GRPO 最终导出 | 5/5 updates、80/80 rollout；accounting 记录 `global_step_6` semantic export；M3 tree `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` 在后续 evaluation preflight、claim、summary 中一致 | PARTIAL：没有找到独立命名的 GRPO export receipt；导出身份由 accounting 事件与后续评估的 tree SHA 交叉绑定，不把它称作独立 receipt |
| M3 DEV40 评估 | 实际适配器 `task86_m3_eval.py` SHA `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a`；Task83 evaluator core `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`；manifest `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4`；preflight `65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7`；claim `451e25436354af4181e599c20584981871f5f34f07ac5d79758baa8552eb7ab4`；完成 summary 绑定该 claim 和模型树 | VERIFIED |

## 实际路径摘要（服务器）

- Recovery-03 SFT runner：`/mnt/data/ywj/task86_sft_grpo_20261018/scripts/handoff/task86/recovery03/task86_train_sft_recovery03.py`
- Recovery-03 SFT claim / receipt：`/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_SFT_RECOVERY03_CLAIM.json`；`/mnt/data/ywj/task86_sft_grpo_20261018/runs/sft_terminal_action_lora_seed17_recovery03/TASK86_SFT_RECEIPT.json`
- Recovery-04 GRPO runner/preflight：`/mnt/data/ywj/task86_sft_grpo_20261018/recovery04_raychildfix/task86_grpo_runner.py`；同目录 `task86_grpo_preflight.py`
- Recovery-04 Ray child hook / model-template override：`/mnt/data/ywj/task86_sft_grpo_20261018/recovery04_raychildfix/task86_ray_child_template_hook.py`；`/mnt/data/ywj/task86_sft_grpo_20261018/recovery04_raychildfix/task86_m2_qwen3_template_override.py`
- GRPO 实际加载的 Task83 N20 trainer：`/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/turn_credit_pilot_train.py`；SHA256 `001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915`
- GRPO plan 与 claim：run root 中 `execution_plan.json` 及 `/mnt/data/ywj/task86_sft_grpo_20261018/status/TASK86_GRPO_RAY_CHILDFIX_MODEL_CALL_AUTH.json`；实际 claim 位于同一 status 根的 GRPO claim 文件。
- M3 export：`/mnt/data/ywj/task86_sft_grpo_20261018/runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy`
- M3 evaluation adapter：`/mnt/data/ywj/task86_sft_grpo_20261018/runtime/task86_m3_eval_bdf9c0f/task86_m3_eval.py`
- Evaluation summary 与 claim：`/mnt/data/ywj/task86_sft_grpo_20261018/status/task86_m3_eval_v2/`。

## 已确认的不可复用边界

Task86 的入口把 Task86 数据、模型、运行目录、claim、评估输出和 manifest 写入固定路径。Task98 不可直接调用这些入口作为 Task98 执行器，不可复用 Task86 claim/receipt 充当 Task98 完成回执，不可将 Task86 的 M2/M3 路径当作 Task98 新 M2′/GRPO final。只能把经核验的算法与运行实现作为设计参考；Task98 必须有独立入口、配置、artifact root、claims 和回执。

## 新发现的评估适配器身份冲突

任务书锁定的成功 Task86 M3 evaluator adapter SHA 是 `3bf806...8125a`。当前 Task98-R `task98_eval_adapter.py` 却将 `EVALUATOR_ADAPTER_SHA256` 固定为 `76931fd558b4a55fd37adaeefa73e56ef7229874011606a12987843c63a2cdf2`。在当前交付源码/历史 git 对象中，未找到 `76931f...` 对应的成功运行入口文件；Task98-R 既有证据只把它作为常量使用。两者不能视作同一文件。

因此，Task86 成功评估入口身份已 VERIFIED，但 Task98-R 当前 evaluator adapter 常量与该成功入口的对应关系为 **IDENTITY_UNRESOLVED**。本轮不改冻结常量、不生成新模型调用，也不据此声称 Task98 evaluator 已接通。下一版 Task98 评估执行器须明确选择并固定 Task98 专属 adapter；若依赖 Task86 实际成功代码作参考，应以 `3bf806...8125a` 对应源码为可追溯起点，并在 Task98 路径/config 下重新实现和独立哈希。

## 审计边界

本审计为服务器文件、claim/receipt 字段和 SHA256 的只读身份核验；没有导入生产模块、加载模型、启动 Ray/vLLM、创建 claim/run root、执行训练、merge、generation、optimizer 或 evaluation。SHA256/本地 receipt 绑定是内容一致性证据，不是抗拥有写权限者的数字签名。
