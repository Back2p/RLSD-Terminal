# Task150｜真实回执生产端 CPU 集成结果

**状态：REAL_PRODUCER_CODE_CPU_INTEGRATION_PASS**  
**来源认证状态：PRODUCTION_PROVENANCE_PENDING**

## 实际接入范围

CPU 测试接入仓库现有 Stage0A generation loop 和 TermiGen SkyRL environment/adapter 生产代码。推理客户端与环境 adapter 使用合成实现，不加载模型，也不启动真实任务容器。

合成回合产生并验证：

- 2 次 generation request/response；
- 1 条工具 action，含 stdout、stderr、return code、timeout；
- 1 条 observation；
- 下一轮 generation 输入包含此前 observation 的实际字节；
- episode 身份和 Verifier 结果；
- 完整、可重算的 unsigned event hash chain。

Task146 的生产交互日志 validator 接受该 capture 的结构和事件关联。对 artifact 篡改和将 unsigned capture 改标为 OBSERVED_AUTHENTICATED 的尝试均拒绝。

## 不能声称的内容

本实现没有生产签名密钥，也不具备发放 OBSERVED 的能力。测试使用的推理客户端、环境 adapter 和数据都是合成 fixture；fixture 身份不能签发真实证据。生产 producer 身份注册、独立签名服务/密钥托管、轮换与撤销、以及验证端的信任域绑定尚未完成。

因此，当前成果是“真实组件代码的 CPU 接线与合成事件验证”，不是一次真实模型轨迹，也不是生产回执来源认证。未运行模型、GPU、Docker 环境资格或正式评估。

## 后续准入

在真实模型对比前，仍需由独立安全边界建立生产 producer 身份和签名能力；之后还需将真实推理、环境交互及独立 Verifier 回执接入 Task146/145 builder→validator，并在固定服务器上验证完整持久化链。不得通过验证端自行签发回执绕过这一要求。
