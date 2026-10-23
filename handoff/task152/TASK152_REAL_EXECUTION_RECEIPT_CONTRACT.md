# Task152｜真实执行回执合同与信任边界

## 适用范围

Task152 当前实现的是独立 schema `TASK152_REAL_EXECUTION_ENGINEERING_CANARY_V1`。它与 Task151 preliminary builder、Task146 正式 288 槽合同隔离，不能互相升级或互相冒充。

**重要缺口：该 V1 是工程 Canary receipt，不是可承载真实模型运行的 preliminary receipt。** 它的校验器刻意要求 `model_loaded=false`、`gpu_used=false`、`claim_created=false`，并将 generation 来源固定为 `SYNTHETIC_FIXTURE`。因此即使 Task152 的 verifier 链修复后通过，它也不能用于记录未来 M0/三模型 GPU 执行。真实执行需新建版本化 schema 和独立 builder/validator；不得通过改写 V1 字段或把 synthetic 改标为 observed 来复用。

Task152 的证据类别为 `EXPLORATORY_UNAUTHENTICATED`。该 schema 只允许记录工程 Canary：固定任务身份、执行提交、运行时文件哈希、Docker 身份/限制、action/observation 文件摘要、Verifier adapter 结果和明确的限制说明。它不能表达已签名的真实观察，不能创建 Claim，也不产生模型分数。

## 事件来源

| 事实 | 生产组件/来源 | Task152 的实际来源 |
|---|---|---|
| generation request/response | vLLM/inference producer | 明确标记 `SYNTHETIC_FIXTURE` 的测试客户端 |
| action 解析 | Stage0A production loop/parser | 生产代码，输入为合成响应 |
| action 执行 | Task152 Docker adapter | 真实受限 Docker CPU 容器 |
| stdout/stderr 与 observation | 容器执行结果及 TermiGen wrapper | `run-003` 真实产生，但只覆盖合成安全 action |
| verifier outcome | 冻结 Task132 verifier adapter / pytest | adapter 被调用，但在 pytest 启动前 INVALID；没有任务结果 |
| closeout | Task150 capture producer | 本次未完成有效 capture manifest；不构成完整回执 |

## 必须保持的分类

- `SYNTHETIC_FIXTURE`：合成推理/事件，仅测试代码和合同。
- `EXPLORATORY_UNAUTHENTICATED`：真实组件运行的未认证探索证据；必须说明哪些数据来自真实容器、哪些来自合成推理。
- `OBSERVED_AUTHENTICATED`：只有受信任、独立注册的 producer 签发并由独立 verifier 校验后才可使用。Task152 无签名、无生产信任根，不得产生该类别。

验证器不能自签、不能用自己构造的证明来认证其调用；fixture key 不可签发 OBSERVED；Task152 的 receipt digest 只是完整性摘要，不是来源真实性证明。

## 当前 V1 成功回执的条件

Task152 V1 的工程成功封套仅在完整 action、observation、真实冻结 Verifier 结果、capture manifest、事件链、资源/容器事实及身份字段都齐全且哈希校验通过时才可生成。Verifier 启动错误、JUnit/XML 缺失、pytest 未运行或 reward 未产生时必须返回失败/无效状态，不得以 reward=0 代替。

## 真实 exploratory receipt 的待建合同

未来独立版本至少应绑定：新 Claim/授权身份、执行 commit、Task151 冻结 protocol SHA 与 24 槽原定顺序、每槽 model/task/seed/slot、重新核验的模型与 tokenizer SHA、GPU/运行时身份、环境镜像与任务源 SHA、generation/action/observation/Verifier/closeout 证据哈希，以及 `PARSER_FAILURE`、`RUNTIME_FAILURE`、`TIMEOUT`、`INVALID_ENVIRONMENT`、`NOT_RUN` 与 Verifier 二值结果的区分。若无独立 signer，只能标记 `EXPLORATORY_UNAUTHENTICATED`；receipt digest 不能证明来源真实性，且任何输入为 `SYNTHETIC_FIXTURE` 的记录都必须被真实执行 builder 拒绝。此版本未实现或验证上述真实执行 schema。

## 本次实际回执状态

`run-003` 没有生成 `TASK152_CPU_DOCKER_CANARY_RESULT.json` 成功回执。独立结案文件记录为 `VERIFIER_PREEXECUTION_INVALID`，reward=null。最后的 `05887c2` 修复了容器环境传递并通过固定服务器 CPU 回归，但真实 Docker 验证仍未重跑。因此当前可信来源接线为：

- 生产 action/parser、真实 Docker command/observation：已在合成 inference 驱动下实际调用。
- 真实模型 generation：未接入/未执行。
- 冻结 Verifier 的有效终局结果：未取得。
- 独立生产 signer、注册/轮换/撤销机制：未实现，仍为 `PRODUCTION_PROVENANCE_PENDING`。
- authenticated observed receipt：未签发。

