# Task131｜生产阶段接口与状态机合同

## 目的

Task131 将 Task130 正式 runner 与工程 E2E 统一到同一套宿主编排逻辑。合成测试使用真实 Docker、pytest、Verifier adapter 和生产阶段校验函数；只替换测试文件与 reference action 为无业务含义的合成数据。正式和合成路径不得维护两份独立状态机。

## 接口

| 接口 | 输入/输出合同 |
|---|---|
| `prepare_phase(phase)` | 返回阶段上下文字典；可包含 `event_fields`，不得覆盖核心 `event`/`phase` 字段 |
| `execute_phase(phase, context)` | 必须返回匹配阶段的 `phase`、整数 `returncode`、`stop_reason`、`evidence_dir`、`logs_dir` |
| `validate_phase(phase, result, context)` | 必须返回该阶段规定的状态及规范化 snapshot；Pristine/Reference 还必须带经结构化合同重验的 Verifier 结果 |
| `persist_phase_result(phase, record)` | 对每阶段结果进行独占、持久化写入；写入失败则不得验证完成或推进后续阶段 |
| `emit_event(event)` | 追加 `phase_started` 与 `phase_validated` 等阶段记录 |
| `orchestrate_four_phases(...)` | 正式 runner 与 Task131 Docker E2E 共同调用的 fail-closed 状态机 |

启动阶段先通过 `validate_runtime_interfaces()` 检查实际加载的 verifier contract、host validator 和 orchestration callback 签名。正式 `preflight` 执行此检查，早于 Claim 创建。

## 固定状态顺序

```text
pristine → reference → reset-01 → reset-02 → summary
```

每一阶段按以下顺序执行：

1. 准备阶段目录与容器上下文。
2. 记录 `phase_started`。
3. 执行本阶段容器。
4. 检查阶段身份、返回码和 stop reason。
5. 使用生产阶段校验器验证输出。
6. 持久化阶段结果。
7. 写 `phase_validated`。

任何阶段的 API/签名、返回字段、身份、退出状态、验证结果或持久化失败，都立即停止后续阶段。Pristine 未通过则不开始 Reference；Reference 未通过则不开始 Reset。必须有四阶段的有效结果，且 Reference、Reset-01、Reset-02 的规范化快照均与 Pristine 相同，才允许生成 summary。

## Verifier 与快照语义

- 正式路径仍要求冻结测试文件 SHA 和冻结 reference solution SHA；Task131 没有改变 Task130 冻结测试或奖励合同。
- 合成路径必须显式传入 `TASK130_SYNTHETIC_CASE_V1`，case ID 以 `synthetic-task131-` 开头，测试文件 SHA、case identity、输出缺失白名单和 synthetic solution SHA 全部匹配。
- 合成 Pristine 的 reward=0、Reference 的 reward=1 只测试判分/编排接口，不是环境资格或任务成绩。
- Snapshot 必须符合冻结规范化合同。Reset 两次均作为不同新容器执行，不能复用 Reference 容器。

## Summary 与回执

- 正式候选 summary 使用 `TASK130_SINGLE_ENV_RESULT_V1` / `TASK130_SINGLE_ENV_QUALIFIED`，仅在共享状态机完整返回后生成。
- Task131 合成 summary 使用 `TASK131_SYNTHETIC_SUMMARY_V1` / `TASK131_SYNTHETIC_ENGINEERING_PASS`，必须含 `synthetic_only=true`、`formal_claim_created=false`、`run_started_created=false`。
- Summary 文件独占写入后重新解析并调用 validator；内存对象与磁盘对象必须完全相同。
- Summary 校验会检查 4 个阶段状态、Pristine/Reference reward、Reset 比较和 snapshot SHA；不得通过不完整字典或人工补字段生成成功结果。
- 未来正式 Claim 前，`validate_engineering_e2e_receipt()` 要求 Task131 E2E 回执、服务器 CPU 日志、运行时代码/测试身份、pytest dependency tree、summary、事件链及磁盘门槛均匹配。

## 资源隔离

Task131 Docker E2E 使用已存在的固定镜像，不 build/pull；每容器限 1 CPU、2 GiB 内存、256 pids，`network=none`，无 GPU、privileged、Docker socket 或宿主目录挂载。容器使用 Task131 专属名称和 owner label，清理只核验/停止本任务拥有的容器。

## 验证范围与限制

Task131 已用固定服务器 Python 3.12.14、真实 Docker 和真实 pytest/adapter 验证合成四阶段流程及失败停止分支。它没有运行冻结任务的测试/参考解，没有创建正式 Claim，没有证明 Task130 的原任务环境已通过资格，也没有启动模型、GPU 或评估。
