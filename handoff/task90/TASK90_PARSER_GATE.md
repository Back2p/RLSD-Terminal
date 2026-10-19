# Task90 Parser Gate — Phase A CPU-only Closeout

**判定：`TASK90_GATE PASS`（仅 Phase A）**  
**Phase B：未启动；需完成独立的新鲜 evaluator/resource/claim 预检后，才执行 Issue #5 条件授权的一次评估。**

日期：2026-10-19（Asia/Shanghai）

## 1. 结论与边界

Task86 M3 和 Task89 的封存 **TRAIN** provenance 中都存在可由窄规则恢复的格式错误动作。规则只在冻结 strict parser 返回 `invalid` 后启用；它只接受 `</think>` 后、以一个终止 `<|im_end|>` 结尾的单行命令载荷，要求载荷没有协议/结构标签、可由 `shlex` 分词且命令头属于训练数据支持的窄白名单。恢复时只把原载荷包入 `<command>…</command>` 后重新调用同一个 strict parser；不会生成、改写、搜索或挑选命令。

严格解析器对所有原本可解析的 command/done 输出原样返回。没有从 DEV 原始输出、DEV 失败标签、task ID 或期望答案导出规则；Phase A 仅读取历史聚合统计作背景。命令的语义正确性仍由原 frozen verifier 判定，`bash -n` 只证明 shell 语法可解析，不证明命令能完成任务。

Task90 不是训练改进：M3 权重不变，prompt、采样、stop、H8、context、SIF、Verifier 和环境均计划保持不变。若 Phase B 达到或未达到 25/40，结果都只能称为“已观察 DEV 上的 parser/inference-system 对照”，不能称为 RL 提升、blind 或泛化结果。

## 2. 数据证据（仅 TRAIN）

| 来源 | action records | strict command | strict done | strict invalid | 窄规则恢复 | 恢复所在 rollout | `bash -n` 通过 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Task86 M3 TRAIN | 420 | 341 | 64 | 15 | 9 turn | 9 个不同 rollout | 9/9 |
| Task89 TRAIN | 403 | 315 | 70 | 18 | 13 turn | 12 个不同 rollout | 13/13 |

合计为 22 个候选 turn、21 个不同 rollout。数字是 parser 事件/训练轨迹计数，不是 DEV 成功槽数，也不意味着这些命令在任务语义上正确。

一个可复核的 Task86 M3 TRAIN 正例：U1，`task_000000_86043975`，rollout `fcdc51a89370463ab3432ac86d8b322f`，turn 5。原 action text SHA256 为 `fe17666825afc9ca47a0be567876546ae4d1137d453c0446d010b554daa712d1`；严格解析结果为 `invalid`；候选载荷 SHA256 为 `d918f7f9fb36895a7182c18c58865c04c994d6dc388f20fc8fd0aa283ba56fca`，长度 174，命令头 `mkdir`，`bash -n` 返回 0。未在报告或测试中保存模型思维文本。

Task89 TRAIN 也有正例：U4，`task_000000_ed4f1aa3`，rollout `12cf9979611e4e119077df10ddb19a32`，turn 2。完整 action text SHA256 `0ebe066a77200b7d67acf5bc34652d692a7798d348b9e4c6e6ec708c7f86ce97`；恢复候选长度 85、SHA256 `b897d67f329eeb450f3e75d35dbde369f30ba4b63c6ba6b20fa8b0474b5a6a1e`，`bash -n` 返回 0。思维文本未保存到本交付件。

### 固定规则

1. strict parser 先运行；任何 `command` 或 `done` 结果完全不变。
2. 仅检查最后一个字面 `</think>` 后的尾部；必须有且仅有一个终止消息边界 `<|im_end|>`（内部结构 token 会被拒绝）。
3. 去掉尾部空白和该终止边界后，载荷必须非空、单行、无代码围栏/协议标签。
4. `shlex.split` 必须成功；命令头仅限 `cd`、`mkdir`、`python3`。白名单是严格有效 M3 TRAIN 头集合的窄子集，并且三者均出现在可审计训练正例中；未纳入的头（包括 `sudo`、`bash`）一律不恢复。
5. 载荷不做 shell 展开、拼接、参数修正或执行。使用原 strict parser 解析包装后的字符串；不满足时保持 `invalid`。

规则 ID：`task90_raw_single_line_command_after_final_think_v1`  
白名单规范 SHA256（排序 JSON、紧凑编码）：`69ffb3d258c4eccfa84bab556b342749a4b52cd7b988ffbcda8bca904f4f50a6`

## 3. Parser 等价与 CPU 测试

- 本机 parser 单元测试：7/7 PASS。
- 服务器 Task86 实际 Python 3.12.14 环境：8/8 PASS，其中包括 7 项 parser 测试和 1 项实际 `TermiGenSkyRLEnv.step()` 注入测试。
- 覆盖：合法 command/done 结果等价；Task86 M3 与 Task89 TRAIN 正例；2048 次重复解析无状态漂移；多标签严格行为不变；缺失/重复边界、无终止 marker、多行、代码围栏、未知命令头、未闭合引号、协议标签和 token-injection 负例 fail-closed。
- 实际调用点为冻结 runtime `terminal_rlsd.termigen_skyrl_env.TermiGenSkyRLEnv.step()` 中 `extract_terminal_action(model_output)`。测试导入了真实模块并替换其模块属性，用 fake adapter 接收恢复后的字符串；未启动 SIF、容器、模型或 GPU。
- 该测试证明真实 Python 模块的 parser 注入和 step 调用路径可行；它**不**证明 Qwen/vLLM 运行、DEV verifier、GPU资源门或评估 runner 已通过。

## 4. 冻结身份和哈希

| 项目 | 身份 / SHA256 |
|---|---|
| M3 export tree | `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` |
| M3 config | `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8` |
| Task86 frozen 40-slot manifest | `abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4` |
| Task86 M3 evaluator adapter | `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a` |
| Task86 paired evaluator harness | `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4` |
| Pinned N20 evaluator core | `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272` |
| Task86 M3 TRAIN provenance | `84a846973b38ffd93d2325cafdf348491b67cc8ecbead9a9a2371e53fb28bb3c` |
| Task89 TRAIN provenance | `0cce7b42d4763fbf2559d3f9a13d0f9903633821d76a690f3ff5cd499199d6f2` |
| strict parser runtime file | `416ff8d7d1c72aeac8a856c4024c22533889a0ff845bfd3ef7890a52ff47d7ce` |
| SkyRL pinned commit | `fc591709e31e215c0147db748cb03208bb1c9e8b` |
| Python runtime | `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14 |
| Task90 helper | `2664826d88831051f84f8f07ffef5cc49f382de623b728c9f8b34dee56430e86` |
| Parser tests | `54ea1f60a0c9e78eaae237f70a0bcb8b30746df6ed31ff44152b4320a638e9ac` |
| Runtime injection test | `d586eb9f736a9e2208720107600e722bc4eac601cbcc94cab7a8a88d37d945a9` |

The shared runtime overlay directory has no Git metadata, so no overlay commit can be asserted; its imported parser file is bound by the SHA above. The local checkout is stale/dirty and was not used as an execution source; existing user files were left untouched.

## 5. Runtime calls, claims, and next gate

At Phase A closeout: model loads = 0; generation/model calls = 0; optimizer = 0; evaluation trajectories = 0; Task90 evaluation claim = **ABSENT**; Task90 run root = **ABSENT**. The only Task90 server writes so far are the isolated parser/test files under `/mnt/data/ywj/task90_parser_20261019/phase_a/`.

Phase B remains conditional. Before any claim, the Task90-only runner must import the frozen evaluator, patch and verify the exact parser module used by the evaluator-registered `N20TermiGenSkyRLEnv`, validate the unchanged frozen manifest/M3 tree/runtime, ensure fresh independent status/run paths, and take a fresh 8-GPU UUID/compute-PID/RAM/disk snapshot. If any gate fails, no claim and no model call. If all pass, create one exclusive fsync claim, run exactly one 40-slot DEV evaluation (≤320 generation request attempts, ≤8 turns/slot, optimizer/critic/teacher all zero), and stop after completion or any post-claim error; no retry, resume, alternate checkpoint, or additional evaluation.

Phase A does not certify expected success gain. The closeout is a parser-gate result only, not a Task90 capability result.
