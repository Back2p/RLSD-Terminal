# 交付验收（2026-12-15）
- Mac 上使用已有 PyTorch 2.14.0：CPU smoke PASS；`tests/test_terminal_rlsd.py` 8/8。
- 独立的 SkyRL fc591709 副本：补丁正向检查、实际应用、反向检查与字节级六文件一致性 PASS。
- 用安全的合成数值任务元数据、空模型描述做 launcher 的**参数生成**：shared dataset/patch hash；两个 arm 仅开关与两个输出路径不同，不生成 run root，不启动训练。
- 故意把老师提示复制进学生 prompt：拒绝；故意改动已打补丁的同一个文件：拒绝。验证只针对所测输入，不宣称语义泄漏分析完整。
- 预检并未加载权重、构建 Linux/Hydra/GPU 或验证任意集群参数；项目方仍需在兼容环境运行 compose 和真实 canary。

## Centered 版本
- CPU：原有 8 项与新增 7 项参数化用例均通过。覆盖一致偏移、同轨迹重分配、符号/幅度/质量守恒、观测掩码、异常退化、FP32/BF16/FP64。
- 新的 pinned SkyRL 副本，补丁正/反检查、应用和实际 launcher 字节级 ready 检查均通过。
- 同一合成 Parquet 三臂生成：baseline → rlsd 除输出路径外只切 enable，rlsd → rlsd-centered 只切 mode；无训练输出目录。
- CPU smoke 不用于证明最终任务成功率。未启动模型或集群训练。

## 算法审计版本
- 19/19 CPU 单测通过；包括模板/sidecar/错误排名/安慰提示用例。
- 三臂配置在合成输入上通过实际 Hydra composition 和 pinned SkyRL validate_cfg（未运行 Linux entrypoint）。
- 区分旧模板和新 matched 模板各自的实验结果；没有新 GPU 收益结论。
