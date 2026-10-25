# Step3 DEV40 R2 JSON preflight 差异复盘

- **现象：** R2 已消费 one-shot，但固定 Core 在模型推理前拒绝 preflight；真实评估为 `NOT_RUN`，不是模型 `0/40`。
- **故障层：** Python 内存对象到 JSON 文件的序列化边界。
- **原因证据：** R2 旧 `_gpu_snapshot()` 用整数 `0..7` 作为 GPU map 键；JSON 落盘后键变为字符串。对保存 preflight 的可复现反向重建得到 16 个类型敏感键差异，设备值一致；重新序列化哈希精确回到 R2 文件 SHA。原失败进程的内存对象未保存，因此结论是强证据支持，而非直接逐字节比较原对象。
- **修复：** 构造阶段使用字符串键；Claim 前对 Execution Manifest、Run Plan 和 Preflight 进行严格键型检查、写盘、读回、类型敏感比较、字节与 SHA 校验；再调用固定 Core 的纯前置 `run_base()` 路径。
- **验证：** 本地和 Python 3.12.14 服务器定向回归各 24/24；固定 Core CPU 前置门禁通过。R1/R2 Claim SHA 和 R2 preflight/failure SHA 均不变；无新 Claim、模型加载或 GPU 使用。
- **边界：** 未验证 vLLM TP=4、BF16 GPU 初始化、真实环境执行或 DEV40。R1/R2 继续封存，Step3 能力仍 `NOT_RUN`，没有 R3 授权。
- **可迁移原则：** 涉及整数键的 Python dict 不应直接作为 JSON 身份对象比较；在 one-shot 消费前必须用生产序列化器写盘、读回，并让固定消费者对读回对象执行真实的纯前置校验。

## 面试表达

我处理过一个评估流程的 one-shot 启动故障：资源与资产检查通过后，评估器仍在模型初始化前拒绝运行。通过只读保存的 preflight 和固定 Core 源码，我定位到 Python 整数字典键落入 JSON 后被转成字符串，破坏了严格比较。由于原进程内存快照没有保存，我没有把反向重建说成直接证明；而是列出全部可重现差异并匹配文件哈希。随后把 JSON 写入—读回—类型敏感比较以及真实 Core 纯前置调用放到 Claim 前，并用服务器 Python 3.12.14 做了正反回归。旧 Claim 保持封存，CPU 通过也没有被夸大成模型评估成功。
