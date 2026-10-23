# Task156｜下一次 Canary 准入建议

## 建议

**CPU 工程 Canary：有条件建议 GO，需 Supervisor 单独授权。**

Task156 已在 one-shot 边界前验证 Capture identity 的真实生产 schema、Task150 create/open/readback、Stage0A/adapter 初始化，并以真实生产函数完成合成 Capture→Reward Bridge→Receipt 闭环。Task155 的原始多字段错误被注入后，会在 marker、RUN_STARTED 和 run root 创建前稳定阻断。

但本任务没有运行真实 Docker，也没有执行冻结 pytest。因此，Task154 修复后的组件能否在同一真实容器中完成 Capture finalize 和最终 receipt，仍未得到实测。若批准新 CPU Canary，必须使用全新 namespace、run root、授权记录和 one-shot marker；不得重用 Task153/155 或将它们历史失败改判。

## GPU / 模型 Canary

**NO-GO。** Task156 未加载模型、未使用 GPU，也未验证模型生成端与真实终端运行的完整执行。先完成单次独立 CPU Docker closeout，再单独审核模型身份、GPU 资源独占、生成上限和授权。

## 本任务状态

Task156 仅交付修复与无消耗工程证据；没有自动启动任何 Canary。Task153 和 Task155 的历史失败状态与 one-shot 消费事实保持不变。
