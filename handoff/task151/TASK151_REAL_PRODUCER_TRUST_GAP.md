# Task151｜真实回执生产端与信任边界

状态：`REAL_PRODUCER_CODE_CPU_INTEGRATION_PASS`；生产来源认证：`PRODUCTION_PROVENANCE_PENDING`。

## 当前实际接线

| 证据阶段 | 当前生产代码位置/职责 | Task150 已验证到哪里 | 尚缺什么 |
|---|---|---|---|
| 生成请求与响应 | Stage0A `Stage0AGenerator.agent_loop` 调用 inference client；Task150 capture 钩子记录输入快照、历史 observation 字节引用和响应 | Stage0A 真实循环代码接线；测试客户端是合成实现，无模型加载 | 真实 vLLM 请求进程身份、实际权重与采样配置的受信绑定 |
| action / observation | `TermiGenSkyRLEnv` 调用环境 adapter；capture 记录命令、stdout/stderr、退出码、timeout、observation 原始字节 | TermiGen wrapper 真实代码；FakeAdapter 提供合成事件 | 真实受控任务容器、真实 agent action 来源及容器身份回执 |
| 环境/episode 状态 | adapter reset/step/close 生命周期和稳定 episode ID | 合成 episode ID 与一条 synthetic action/observation | 生产调度器签发的 run/episode 身份，避免调用方自填身份字段 |
| 独立 Verifier | TermiGen `verify()` 返回结果，capture 写入 verifier artifact | VerifyResult 是合成数据；没有执行冻结任务 Verifier | 与环境容器隔离的真实 Verifier 服务、测试身份和原始输出签名 |
| closeout / slot | Task150 `finalize()` 校验 request-response 顺序、事件链、artifact hashes、episode 与 Verifier artifact；Task146 校验 receipt 关联 | CPU synthetic capture 完整往返、篡改拒绝；Task146 消费的是结构证据 | 生产签名 receipt、独立信任注册表及实际运行产生的认证 slot |

Task150 的事件 SHA 链证明文件之间的内部一致性，不证明事件来自声称的模型、容器或 Verifier。`identity.json` 的身份由调用方传入；文件哈希和 hash chain 不是数字签名。Task146 HMAC 测试密钥仅用于 `FIXTURE_ONLY`，不能签发 `OBSERVED_AUTHENTICATED`。Task145/146 的正式聚合合同仍是完整 3×96（288 槽）路径；Task151 preliminary schema 与之隔离。

## 建议的生产信任设计（尚未部署）

1. 由独立安全边界维护 producer registry：模型执行器、环境调度器、Verifier 各有独立身份与允许签发的事件范围；不能让 evaluator 自己签发 producer receipt。
2. 生产私钥置于隔离 signer/KMS/HSM 或独立签名服务，不进入仓库、容器镜像、用户 fixture 或评估器进程。签名输入绑定 run/slot、模型与环境身份、协议 SHA、父事件 SHA、artifact SHA、序号、退出与 timeout 结果。
3. 验证器读取只读、版本化、带撤销状态的 trust registry，检查签发者、key ID、trust domain、有效期、撤销状态和签名；信任 registry 自身由评估执行端外部固定 SHA。
4. 轮换采用短期新旧 key 重叠窗口；撤销立即阻止新验证，保留旧回执审计能力但不能把撤销后的新数据追认成已认证。
5. Verifier 独立签发测试结果。closeout 汇总各方签名及哈希引用，不替代各 producer 的签名，也不能仅凭 action 返回码推导任务 reward。

当前没有生产密钥、生产 producer registry、独立签名服务或固定 production trust root。本 Task151 builder 因此明确拒绝 `OBSERVED_AUTHENTICATED`；传入自定义 callback 不能改变此边界。`EXPLORATORY_UNAUTHENTICATED` 只检查证据文件字节哈希并保留未认证标签；fixture 只能作为 `SYNTHETIC_FIXTURE`。需要新的、独立审核的版本接入真实信任根后，才可认证观察数据。
