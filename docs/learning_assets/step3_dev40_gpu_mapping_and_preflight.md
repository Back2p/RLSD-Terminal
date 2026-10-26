# 工程复盘：GPU 身份映射与 Claim 前序列化门禁

## 事件

Step3 DEV40 的 R1/R2/R3 在模型推理前消耗了独立 Claim。R3 的运行时问题涉及把 GPU UUID 直接写入 vLLM 0.9.2 的 `CUDA_VISIBLE_DEVICES`；R2 还暴露了内存对象和 JSON 读回对象之间的键类型差异（整数 GPU 索引在 JSON 中变成字符串）。这些是两层不同的问题，不能只修当前报错后就假设启动链路安全。

## 可复用规则

1. GPU UUID 用于授权和识别物理卡；运行时可见设备使用运行时要求的十进制索引。必须保存并核对 `host index ↔ UUID ↔ TP rank ↔ worker PID/NVML` 映射，不能把 UUID 和运行时编号混为一谈。
2. 对将持久化并由程序严格比较的 preflight/manifest，Claim 前必须完成真实 JSON 序列化、读回和严格比较。不要只比较写入前的 Python 对象。
3. 固定 Core 的确定性 pre-model 路径应在 Claim 前执行，并明确记录是否初始化 CUDA、加载模型、创建正式运行目录或调用 evaluator。
4. 每个 Claim 一次性消费；失败历史保持不可变。只有得到新授权且使用独立运行身份，才可继续整个研究目标。

## 回归证据与边界

Q4 独立 GPU Qualification 验证了 BF16/TP=4、`enforce_eager=True` 以及四个 worker 的设备身份映射。R4 在新身份下完成固定 DEV40，40/40 槽位顺序和唯一性通过核对。R1/R2/R3 仍为 `NOT_RUN`，不因 R4 成功而改写。

本复盘是工程流程经验，不证明 Step3 的初始化权重与历史 SFT 相同，也不构成 Hindsight+RLSD 因果效果结论。
