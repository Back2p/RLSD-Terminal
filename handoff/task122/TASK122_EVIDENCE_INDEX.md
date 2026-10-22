# Task122 证据索引

| 证据 | 身份 / 内容 | 使用方式与边界 |
|---|---|---|
| Task121 commit | `5911f1e9138f6201a7da23e814876c26cb9242a2` | 本地 checkout 基线；Task121 已接受 `POSTHOC_EVAL_DATA_ACCEPTED` |
| Task87 plan/report | commit `a451f2f2b6d61deb544e0c3824470ceb0c567c66`; `handoff/task87/TASK87_DATA_SUPPLY_AUDIT.md` | 读取候选池、历史资格、SIF 缺失与 split 决定；source/reference 已研究者暴露 |
| Task87 universe | `obiwan96/endless-terminals`, revision `26ecf78458e7f756e4d06780d5fbf3dd78e91815`; universe SHA `398faa239d1ab49954ea6275bd0b2337c4dc08814b134af2e2a7281c34cc1dfc` | 冻结 24 候选 source universe |
| Task87 24 ID identity digest | `71f6cfd76bad368c595b35e87d327876b2193040a7eda38b951c1f1485fb3625` | 历史 PRIMARY+ALTERNATE 集合身份 |
| Task86 evaluation manifest | SHA `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` | 旧 10-task DEV40 与模型历史对照；不是新池 |
| Task86 evaluator harness/core | `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4` / `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272` | 前瞻协议参考；并未在新 pool 上运行 |
| Task97 selected dataset manifest | SHA `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`; data SHA `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` | 48 条、265 Action、10 个任务的训练泄漏比对 |
| Task86 M3 preflight | server path `/mnt/data/ywj/task86_sft_grpo_20261018/status/task86_m3_eval_v2/M3_PREFLIGHT.json`; SHA `65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7` | 只读取得 M3 export path/tree SHA 与历史 evaluator binding；没有加载模型 |
| Task121 frozen helper projection | `handoff/task121/evidence/TASK121_FROZEN_BASELINE_HELPER_OUTPUT.json` | 测试输入来自真实冻结 helper 历史投影；40 个 list key、奖励位串；不是新池内容 |
| Task121 validator | `handoff/task121/runtime/task121_posthoc_validator.py` | 复用其 `normalize_key()`；实测发现原合同硬编码 40 keys |
| Task122 server manifest reads | Task86 eval/SFT、Task97 selected dataset、Task86 M3 preflight | 只读 Python JSON 查询；服务器 Python 3.12 环境未启动模型/GPU/容器/Verifier |
| Task122 local CPU contract tests | `tests/test_task122_eval_key_contract.py`; `evidence/TASK122_LOCAL_CPU_TESTS.log` | 本机 Python 3.14.6，14 项标准库测试；合成轨迹 + Task121 冻结 helper 投影，无任务执行 |
| Task122 server fixed-Python smoke | `evidence/TASK122_SERVER_FIXED_PYTHON_SMOKE.log` | 服务器 Python 3.12.14；按 SHA 在内存加载实际 Task121/122 源码，40-key 历史 helper 投影及 96 条合成轨迹 builder→validator 通过；不等价于 production runner 集成 |

候选 24 项的逐任务哈希、资格记录及状态在 `TASK122_FROZEN_EVAL_MANIFEST.json`。完整 prompt、truth、reference solution、模型输出与受控服务器原始日志均未加入该交付。
