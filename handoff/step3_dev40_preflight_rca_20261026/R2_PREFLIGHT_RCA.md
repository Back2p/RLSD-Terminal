# Step3 DEV40 R2 preflight RCA

**结论：`CPU_PREMODEL_GATE_PASS`；R2 仍为 `FAILED_ONE_SHOT_CONSUMED / NOT_RUN`。** 本轮只核验 R2 的 preflight 序列化差异，并在服务器 CPU 环境运行固定 Core 的纯前置门禁。没有创建 R3/新 Claim，没有加载模型、启动 vLLM 或使用 GPU。

## R2 发生了什么

R2 `run_base()` 在模型和环境启动前，读取磁盘上的 `PREFLIGHT.json`，将其与内存中的 preflight 做严格比较；比较时只排除 `free_bytes` 与 `evaluator_script_sha256`。不一致时在 Core 第 424 行抛出 `N20 preflight record does not match current frozen task/environment identities`。R2 结案记录为 0 个模型调用、0/40 完成槽位；这不是模型的 `0/40` 成绩，成功率不可计算。

R2 原始 `PREFLIGHT.json` SHA256 为 `2c81e804bb2bf49c4c444ea0160a8a7baf5095d44ec0ca56172d4b7576cdc5da`，只读下载副本与服务器哈希一致。R2 旧执行代码 `d1a08586364d1d2265f866f732cf686dcdd084bd` 的 `_gpu_snapshot()` 把 `all_host_devices` 的 GPU index 作为整数键写入 Python 对象；JSON 对象键写盘后成为字符串。R2 保存的文件中，键为字符串 `"0"` 至 `"7"`。

## 完整差异核验的边界

R2 没有保存触发比较时的原始内存对象，因此无法对那一个已消失的对象做逐字节直接比对。为避免把推断写成原始证据，本次采用可复现的源代码重建：从 R2 保存的 preflight 深拷贝，只把 `resources.gpu.all_host_devices` 的 8 个字符串键转换回旧 `_gpu_snapshot()` 明确产生的整数键，再与保存文件做严格、类型敏感的递归比较。

结果：16 个差异全部位于 `$.resources.gpu.all_host_devices`，表现为 8 个整数键在持久化对象中缺失、对应 8 个字符串键为额外键；按键的字符串表示对应后，8 个设备值逐项相同。重建的整数键对象重新按生产 JSON 编码序列化后，SHA256 恰好回到保存的 R2 preflight SHA。没有观察到其它字段差异。该证据强力支持 GPU map 键类型是导致 R2 严格比较失败的确定性机制；由于原内存对象未保存，不能声称已直接证明那次比较不存在其它瞬时差异。

## 修复与验证

- GPU map 在构造时即使用十进制字符串键，设备索引仍以整数保留在每条设备记录的 `index` 字段。
- Run Plan、Execution Manifest 与 Preflight 在 Claim 前先拒绝非字符串 JSON 对象键；写盘后重新读取，逐类型比较对象、逐字节比较 JSON，并复算 SHA256。
- 新增 R2 历史重建回归、键类型错误负控、写入/回读损坏负控，以及固定 Core 纯前置调用正反控。
- 本地 Python 3.14 定向测试 24/24 通过；授权服务器 `lh4090-node031`、Python 3.12.14 定向测试 24/24 通过，`py_compile` 与 `git diff --check` 通过。
- 服务器真实 Runner `--cpu-check` 返回 `STEP3_DEV40_CPU_PREMODEL_GATE_PASS`。它使用新 checkout 和临时 scratch root，调用真实固定 Core `run_base()` 的纯前置段，确认序列化读回与 Core 比较一致，并在 Core 首个推理导入语句前拦截退出。

## 历史与结论边界

- R1 Claim SHA256 仍为 `067b8ad3d669f1ac6c4e1f1c464c7b5fa1051a2dd4790ad1e57608b2e4f4701b`。
- R2 Claim SHA256 仍为 `6fc15dc7130168ad4891ce358fc58d004cdb8394264f38c6bd32e74a1089a44e`；R2 preflight 与 failure SHA256 仍分别为 `2c81e804bb2bf49c4c444ea0160a8a7baf5095d44ec0ca56172d4b7576cdc5da` 和 `34bedb1a2b8b75e0a7e4b58e17cbcded02d7752a75da51094944c3dff3b939f7`。
- R2 `run/` 与 `RUN_STARTED.json` 仍不存在。CPU 检查使用的临时目录已移除；生产 R2 根目录未触碰。
- 本次证明的是固定 Core 在模型前纯门禁与序列化合同；没有验证 vLLM BF16/TP=4 初始化、GPU 运行、真实环境注册执行、模型推理或 DEV40。没有授权或启动 R3。Step3 能力仍未验证，状态继续是 `NOT_RUN`，且 `INIT_IDENTITY_UNPROVEN` 不变。

## 执行身份

- 分支：`codex/step3-r2-preflight-rca-20261026`
- 执行代码提交：`69dbd314801f2bab5b37c6a39870a11a87062881`
- R2 冻结配置 SHA256：`0aefafe9474cca729894f940396e4c1a186075a3e10b69a34d63042c63b3b4e3`
- 固定 Core SHA256：`bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`
- R2 保存 preflight SHA256：`2c81e804bb2bf49c4c444ea0160a8a7baf5095d44ec0ca56172d4b7576cdc5da`
- 唯一服务器 CPU checkout：`/mnt/data/ywj/task117_v12_r2_preflight_rca_cpu_69dbd31`
