# Task106 Verifier 结果

| 控制 | 执行状态 | Verifier 返回码 | Reward | 判定 |
|---|---|---:|---:|---|
| Pristine negative | 已完成一次真实 SIF/TermiGen 执行；模型回复 done，没有 shell command | 0 | 0.0 | 与负控制预期一致；未把空白初始状态误判为任务成功 |
| Certified reference positive | 未完成；没有完整 receipt 或控制结果文件 | UNKNOWN | UNKNOWN | 不得判定通过；one-shot 失败后停止 |

Pristine 的 returncode 为 0 但 reward 为 0.0。这再次说明 shell/verifier 进程正常退出码不能代替任务成功判定，必须读取实际 Verifier reward/receipt。

由于正控制没有完整执行结果，本轮不满足“两控制均符合契约”的总体验收条件。不得把已有 Task83 的历史成功 reward 当成本次 TermiGen SIF 的正控制结果。

## 总体判定

`BLOCKED / ONE_SHOT_CONSUMED`。负控制局部通过，正控制未验证，Task106 整体不能报告 PASS。保留失败现场；不恢复、不清理、不重试。
