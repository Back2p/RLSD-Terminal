# Task152｜单次 M0 GPU Canary 准入建议

## 决定：NO-GO（本轮未获执行许可，也未启动）

Task152 尚未在最终代码上证明真实 Docker Verifier 能完成启动。最后一次容器执行使用 `c936c24`，在 pytest 启动前因缺少 frozen pytest metadata 环境失败；修复提交 `05887c2` 只完成固定服务器 CPU 回归，未做 Docker 复验。因此现在还不能认为模型加载之外的执行链已经闭环。

此外，当前没有 M0 实际加载/vLLM 兼容结果，没有本轮 GPU UUID 独占权核实，也没有针对 GPU/模型 Canary 的新授权。上一次空闲快照既已过时，也不能替代资源持有人确认。

## 通过哪些门槛后再申请

1. 用 `05887c2` 在真实 CPU Docker 路径复验：生产环境变量、Verifier adapter、pytest 启动、JUnit/console/return code 一致及有效结果持久化；不运行 Reference。
2. 复验容器退出与本任务自有资源清理，只读核对 Docker 根盘及其他任务资源未受影响。
3. 在任何模型启动前重算 M0/tokenizer/chat template 和运行时身份；对 vLLM、权重格式、并行配置做兼容性门禁。
4. 现场重新核实目标 GPU UUID、compute PID、显存、主机 RAM、磁盘和输出空间，取得明确的独占授权。
5. 由用户/Supervisor 单独授权：仅 M0、index134 工程 Canary、最多 1 rollout/8 generation requests、无重试、明确失败状态和输出路径。该结果只用于验证真实模型与环境协同，不进入 Task151 两任务 preliminary 分数。
6. 为真实执行建立独立版本的 exploratory receipt schema：如无独立 signer，只能是 `EXPLORATORY_UNAUTHENTICATED`；必须拒绝标记为 `SYNTHETIC_FIXTURE` 的输入进入真实执行记录，并明确该合同本身不能证明来源真实性。

## 与 preliminary 的距离

单次 M0 Canary 即使通过，也不等于三模型对比就绪。后续 24 槽 exploratory preliminary 仍需独立授权，并要求 index135/136 的冻结环境与模型协议身份重核、三模型 live tree 重新哈希、每槽真实生成—action/observation—独立 Verifier—closeout 记录，以及明确保留 M3 PARTIAL、M2 post-hoc 来源边界。若回执未认证，只能保留 `EXPLORATORY_UNAUTHENTICATED`，不得升级成 `OBSERVED_AUTHENTICATED`。

