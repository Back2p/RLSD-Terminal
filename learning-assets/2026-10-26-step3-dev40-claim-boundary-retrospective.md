# Step3 DEV40 Claim 边界故障复盘

- **现象：** 评估器已消费 Claim，随后在调用固定 Core 前因读取不存在的 `EXPECTED_TRAIN_PARQUET_SHA256` 而退出；模型、环境和 40 个槽位都没有启动。
- **根因层：** Runner 到冻结 Harness/Core 的适配层；Runner 从 `core` 取了本应从 Task86 Harness 读取的训练 Parquet 字段。
- **关键证据：** 固定 Core 的 `EXPECTED_PARQUET_SHA256` 对应 N20 `train20_seed17.parquet`；Task86 Harness 中的 `EXPECTED_TRAIN_PARQUET_SHA256` 与 Core 路径和摘要一致。两者均不同于 DEV40 paired manifest 的摘要。
- **修复与验证：** 将绑定构造拆成无副作用 plan/build validation，并在创建输出目录和 Claim 前检查字段、数据路径与摘要、Core 可调用接口及 held-out 行映射。固定 Core 的真实 CPU 边界检查通过；14/14 定向测试通过；不调用 `run_base`，不加载模型/GPU。旧 Claim SHA 未变。
- **可迁移原则：** one-shot Claim 之前应执行与生产路径相同的纯配置绑定，并把任何可确定的名称、类型、字段和调用签名错误留在 preclaim 阶段；生产运行仅应用已验证计划。
