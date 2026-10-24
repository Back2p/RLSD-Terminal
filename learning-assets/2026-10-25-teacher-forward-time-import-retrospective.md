# Teacher forward 的缺失导入复盘

- 日期：2026-10-25（Asia/Shanghai）
- 项目：RLSD-Terminal / Task117-Rebuild-C v8→v9
- 故障层：Actor Worker 运行时依赖
- 状态：代码修复与 CPU 分支验证；GPU 训练未运行

## 现象与原因

v8 已完成 16 条 Episode，Verifier 成功 11/16，Critic 16/16 解析有效并记录 100 条 Turn Credit；进入 Teacher no-grad forward 前，Actor Worker 调用 `time.perf_counter()`，但 `turn_credit_pilot_train.py` 顶层未导入 `time`，因此 Teacher、RLSD 和 optimizer 均未执行。

启动检查与静态配置校验没有执行这个 Actor Worker 分支，所以没有发现缺失名称。

## 修复与验证边界

在训练模块增加 `import time`，并把生产 Teacher forward 与耗时测量收拢到一个小函数；Actor Worker 调用该函数。CPU fixture 走同一函数、验证 no-grad、输出形状、Teacher/Student 原始 Action target 对齐，并把 Teacher 分数送入生产 RLSD objective。

该测试仅证明 Python 分支和 CPU 目标函数合同可运行，不证明 Ray Worker、GPU 模型 forward、真实 Teacher 或 optimizer update 成功。

## 可复用教训

生产启动检查不能代替分支覆盖。对一次真实运行中才会执行的 Worker 代码，应该用轻量 fixture 直接覆盖真实共享实现；保持实际调用边界，而不是复制一段相似测试逻辑。
