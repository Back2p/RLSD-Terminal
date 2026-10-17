# Task85 G0 SamplerFix — CPU-only handoff

本目录记录 Task85 固定 B0/B1 sampler 的最小修复、CPU 验收和运行时身份核对。

**状态：SamplerFix CPU/model-free 验收通过；Task85 GPU 诊断仍未启动，当前交付等待 Supervisor 审查。** 本交付不包含 GPU 执行授权、one-shot claim 或 run root。

从 `CLOSEOUT.md` 开始；测试命令和边界见 `TEST_RESULTS.md`；远端 Python/模块/资源快照见 `RUNTIME_IDENTITY.json`；52 个逻辑源码文件的逐文件哈希见 `COMPOSED_SOURCE_SHA256SUMS.txt`；仅代码改动的 unified diff 见 `TASK85_SAMPLERFIX.patch`。

代码改动位于上一版独立组合树：

- `../task85-final-preflight/source/task85_composed/skyrl_train/trainer.py`
- `../task85-final-preflight/source/task85_composed/skyrl_train/task85_diagnostic_sampler.py`
- `../task85-final-preflight/tests/test_task85_fixed_sampler.py`

它们与本交付一起纳入独立分支；Task83 历史源码、训练数据、checkpoint、模型权重及其他用户容器未修改。
