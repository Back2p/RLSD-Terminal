# Step3 DEV40 启动边界修复结案

**结果：`CPU_LAUNCH_BOUNDARY_PASS`。** 本轮只修复与验证 CPU 启动边界；未启动模型、vLLM、环境或 GPU，也没有创建 Claim。原 DEV40 Claim 保持已消费，不能复用或重试；本交付不授予第二次 DEV40。

## 根因与固定 Core 语义

原 Runner 在 Claim 创建后执行：

```python
core.EXPECTED_PARQUET_SHA256 = core.EXPECTED_TRAIN_PARQUET_SHA256
```

固定 Core 没有 `EXPECTED_TRAIN_PARQUET_SHA256`。只把右侧属性换成一个“看起来相似”的名字不足以确认语义，故先对照服务器上 SHA 与配置固定值匹配的真实源码：

- 固定 Core 的 `TRAIN_PARQUET` 指向 `.../data/train20_seed17.parquet`，`EXPECTED_PARQUET_SHA256` 定义为 `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`；Core 用它核验该训练 Parquet，并在运行回执中标记 `training_parquet_sha256`。
- 固定 Task86 Harness 的 `N20_TRAIN_PARQUET` 指向同一文件，`EXPECTED_TRAIN_PARQUET_SHA256` 定义为同一摘要；Harness 的既有配置路径负责将该值绑定给 Core。
- 它不是 Step3 DEV40 的 paired manifest 哈希（`abe54595…d5f96d4`）。修复从 Harness 读取训练 Parquet 路径和摘要，并在启动前核对 Harness 与 Core 两侧一致；没有将 DEV40 manifest 摘要写进训练 Parquet 字段。

服务器固定源码身份：Core SHA256 `bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272`；Task86 Harness SHA256 `3807279904802829709846ed27d7f085ebf054f167e12ee86e018764e03e24f4`。

## 修复与 Claim 顺序

在旧 `--run-once` 路径创建输出目录或 Claim 之前，现在会构造并校验纯数据 `STEP3_DEV40_CORE_BINDING_PLAN_V1`：解析全部运行时配置字段；确认 Core 的既有/允许动态绑定面；核对训练 Parquet 路径和 SHA；校验 `run_base` 可调用且接受四个实际位置参数；并验证所有 held-out task ID 都能映射到运行行。

只有预绑定通过后，执行路径才创建独立输出目录和 Claim。Claim 后的配置应用只消费已验证计划，不再从 Core 读取可能缺失的属性。计划摘要随 RUN_PLAN、PREFLIGHT 和 Claim 保存。CPU 检查对已消费身份使用临时目录，并在退出后恢复环境变量与 `sys.path`；不会访问、修改或根据旧 Claim 推断 CPU 检查状态。

## 验证证据

- Mac 标准库定向测试：`14/14 PASS`；`py_compile` 和 `git diff --check` 通过。该 Mac 环境没有 `pytest`，测试文件用 Python `unittest` 直接执行。
- 授权服务器 `lh4090-node031`，Python 3.12.14，执行真实 Runner `--cpu-check`。固定 Core/Harness 按配置 SHA 加载，40 槽、Step3 tokenizer/prompt 检查通过；`core_binding_plan_sha256=dcb2e516dc81aa2a79d0ea73d6c4903860dbabd1e16d2140b156aa32839079a4`。
- 训练 Parquet 绑定通过：Core/Harness 路径相同；两者期望 SHA 都为 `bc060010…08161ff`。
- `cuda_initialized=false`、`model_loaded=false`、`environment_instantiated=false`、`run_base_called=false`、`claim_created=false`；临时 scratch root 已移除。
- 原 Claim SHA 只读复核仍为 `067b8ad3d669f1ac6c4e1f1c464c7b5fa1051a2dd4790ad1e57608b2e4f4701b`；与 CPU 检查前一致。原评估仍为 `NOT_RUN`，没有成功率。
- 远端 CPU 检查首次调用的命令参数曾误指模型导出目录下不存在的配置文件，在 Runner 解析参数前退出；未触碰 Claim/输出目录。随即改为新 checkout 中冻结配置路径并完成上述检查。

## 执行身份

- 修复代码提交：`4961a15b91603aac720f3445ece6d33934d46f8e`，基于原执行源码 `42d29cdcca436b764d21dec361df995a9b554591`。
- 分支：`codex/step3-dev40-launch-fix-20261026`。
- Runner SHA256：`9135e64addf50a578a2bc0d4b58ac7857c5dbed682a27fae698656b9c9b3a310`。
- 冻结 config SHA256：`a7b09bc4e6ca454e93915830dd16bbadf7f921ec884d0e566c29f1d3f977800a`（未修改）。
- 服务器 CPU 检查时间：2026-10-26 00:40:17（UTC+8）。

详细机器回执见 [`CPU_LAUNCH_BOUNDARY.json`](CPU_LAUNCH_BOUNDARY.json)。代码精确 old→new diff 可由提交 `42d29cd..4961a15` 查看。

## 权限边界与科研结论

旧 one-shot 永久保持已消费。CPU 修复通过不等于模型评估通过，也不自动批准新的 Run ID、Claim 或 DEV40。若未来继续评估，需要 Supervisor 对独立身份和新方案另行作出明确授权。当前仍为 `STEP3_DEV40_NOT_RUN`、`INIT_IDENTITY_UNPROVEN`；历史 28/40 和 24/40 只能作背景，不能据本次启动修复作收益或退化判断。
