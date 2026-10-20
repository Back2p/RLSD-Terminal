# Task107｜CPU 验证结果

## 最终结果

固定服务器 Python **3.12.14**、pytest **8.4.1**，运行于独立 Task107 staging。最终回归为 **49 passed in 0.91s**。完整原始日志：[`task107_cpu_regression.log`](evidence/task107_cpu_regression.log)。

覆盖的测试文件：

- `tests/test_task106_real_env_smoke.py`（含 5 项 Task107 新增测试）
- `tests/test_task105_pinned_skyrl_agent_loop.py`
- `tests/test_interaction_recorder.py`
- `tests/test_termigen_env.py`
- `tests/test_termigen_skyrl_env.py`
- `tests/test_termigen_stdio_lifecycle.py`

Task107 新增检查覆盖：

1. 两控制按 Pristine → Positive 顺序在临时运行根下完成独立目录装配；检查两组 assembly、receipt、runtime、缓存及 Apptainer 路径均不同，并经 fake inference 与 synthetic adapter 路径。
2. 已存在的 control 目录被拒绝，哨兵文件保持原样。
3. 已存在的 runtime assembly 被拒绝，且不触碰其内容。
4. 旧版共享 assembly `mkdir` 操作在第二组确定性复现 `FileExistsError`。
5. 合成 assembly 异常写出准确 phase；再次写入 failure marker 被拒绝且原字节不变。

Task105 回归继续直接调用 pinned SkyRL 的真实 `agent_loop()` 方法，使用既有 fake inference、受控 tokenizer 和 synthetic adapter；其本身不是模型推理或真实容器测试。

## 初次测试记录

首次整组运行得到 **48 passed / 1 failed**。唯一失败来自新测试夹具没有创建临时 run root，触发了预期的输入目录身份拒绝；不是生产代码回归。夹具改为先建立临时根后，最终整组 **49/49 通过**。初次完整日志也保留为 [`task107_cpu_regression_initial_fail.log`](evidence/task107_cpu_regression_initial_fail.log)，未覆盖。

## 运行命令与边界

在远端固定环境执行：

```sh
TASK105_PINNED_SKYRL_SOURCE=/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train/skyrl_train/generators/skyrl_gym_generator.py \
PYTHONPATH=/mnt/data/ywj/task107_task106_fileexists_rca_20261020/src \
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -m pytest -q \
  tests/test_interaction_recorder.py \
  tests/test_termigen_env.py \
  tests/test_termigen_skyrl_env.py \
  tests/test_task105_pinned_skyrl_agent_loop.py \
  tests/test_task106_real_env_smoke.py \
  tests/test_termigen_stdio_lifecycle.py
```

Pinned SkyRL 输入 SHA256 为 `1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b`，与冻结版本一致。测试仅用 CPU、临时目录和合成对象；未启动真实 Apptainer、Ray、Qwen、GPU、训练或评估。此结果只证明定向代码与 CPU 接口回归，不证明真实 TermiGen positive control 已通过。
