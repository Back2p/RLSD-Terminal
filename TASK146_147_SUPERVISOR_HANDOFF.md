# Task146–147｜Supervisor 交接

日期：2026-10-23

总体结论：Task146 的回执认证与任务聚类统计通过固定服务器 CPU 集成验证，但尚未接入真实生产回执签发端；Task147 完成 index138/139 的冻结源树与静态策略复核，两项仍因本轮禁止 Docker build/run 而处于 `PRECLAIM_BLOCKED`。本轮未新增合格环境、未创建正式 Claim、未运行模型或 GPU。

## 结果摘要

| 工作 | 静态/工程门禁 | 正式 Claim | 环境/模型结果 | 状态 |
|---|---|---:|---|---|
| Task146 evaluator | 服务器 Python 3.12.14 / pytest 8.4.1；69/69 回归通过；13/13 receipt 认证测试通过；合成 288 槽配对及 bootstrap 链路通过 | 未创建 | 未加载模型；无真实推理、环境、Verifier 或 GPU 回执 | `PRODUCTION_EVALUATOR_CPU_INTEGRATION_PASS`，限 CPU 合同 |
| index138 | 10 文件源树 SHA 匹配；9 个函数展开为 11 个 testcase；5 个初态 testcase；固定服务器静态回归通过 | 未创建 | Docker 身份、UID/GID、capability、挂载及 Verifier/Reference 未运行 | `STATIC_SEMANTICS_QUALIFIED` / `PRECLAIM_BLOCKED` |
| index139 | 10 文件源树 SHA 匹配；4 个 Verifier testcase；2 个初态 testcase；条件目录规则保持 fail-closed | 未创建 | Docker USER 数值 UID/GID、写权限、capability、挂载及 Verifier/Reference 未运行 | `STATIC_SEMANTICS_QUALIFIED` / `PRECLAIM_BLOCKED` |
| index137 | 冻结源树身份再次匹配 | 未创建 | Reference/Verifier 两次追加与单结果要求冲突 | 原 `STATIC_PRECLAIM_BLOCKED` 不变 |

现有合格 PRIMARY 仍为 2（index135/Task140、index136/Task142）；工程 Canary index134 与 index150 不计入。Task141 仍为 `FAILED / ONE_SHOT_CONSUMED`。Task144 原始策略文件、Task145 合成合同和 Task140–145 历史记录均未改动。

## Task146：实际交付与边界

新增 [receipt authentication adapter](handoff/task146/runtime/task146_receipt_auth.py)，为生成、交互、环境、Verifier、解析/失败和 closeout 阶段定义可校验的签名回执 envelope。验证器重算文件 SHA、拒绝越界/符号链接 artifact，校验 episode、交互 hash chain、命令/stdout/stderr、observation，以及下一轮输入确实包含先前 observation 的字节；Verifier 才能决定 reward。未完成槽保留为非评分状态。

固定服务器测试由当前分支执行提交 `dfebca9aa3ea97695575ba9ad4a0d00d2aa89468` 运行，69/69 全通过、0 skip。回归还在固定服务器直接读取 Task120 历史轨迹以完成 Task121 原回归；该轨迹未复制进仓库或 GitHub。远程临时测试目录在成功退出时清理。

限制必须明确：288 条全是 `SYNTHETIC_AUTHENTICATION_FIXTURE`，不能标为 observed。没有真实 generator、Task104/105 recorder、environment adapter 或 Verifier producer 集成；没有生产密钥配置；没有模型/vLLM/GPU；也没有可覆盖冻结 24 个任务的合格环境 registry。HMAC 方案的信任强度依赖独立的签发者身份和密钥保管；验证端持有的共享 HMAC 密钥本身不能证明实际事件来自指定进程。因而这是一项 CPU 集成结果，不是生产评估器“上线就绪”。

Bootstrap JSON 展示的是为了检查统计流水线而构造的合成奖励，CI 和配对四格都不具有科学含义。未来实际运行若使用少于冻结 24 个任务的子集，必须先冻结独立版本协议，不可静默缩小 Task122 分母。

## Task147：为什么还不能建 Claim

index138/139 的源树、policy 与 evidence SHA 匹配；测试展开数、静态读取/负例和权限约束与冻结材料一致。index138 没有静态 UID 断言且 Dockerfile 未声明 USER，但不能由此推定实际容器访问权限合格。index139 声明 `USER user`，但实际数值 UID/GID、可写目录和挂载权限仍未知。

本阶段明确未授权 Docker 构建或运行。因此没有任务镜像、装配探针、真实 capability/挂载检查或目标结构 Docker E2E；这些是 Claim 前剩余硬门槛，不能用 CPU 合同测试替代。最近只读 Docker 根盘快照约 47.5 GiB 可用，属于 2026-10-23 的时点读数，不是未来构建额度保证。

## 到首次真实配对模型比较还缺什么

1. 新授权一个任务的 Docker build/run 与一次性环境资格 Claim；按冻结顺序先 index138，再 index139，逐任务完成生产装配、Pristine、Reference、两次 Reset。不能把静态合格计成环境合格。
2. 把 Task146 schema 接到真实推理、交互记录器、环境和 Verifier 签发端；采用受控签名密钥/签发者登记；固定一份真实端到端 receipt 的 server regression。
3. 确认 M0/M3/M2_POSTHOC_CANDIDATE 三者的 checkpoint 与 tokenizer 路径和 SHA 可读、协议可统一执行，并保留 M0 非原始 Qwen3-8B、M3 来源 PARTIAL、M2 为 post-hoc 候选的身份限制。
4. 当前完整 Task122 协议要求 24 任务 × 4 槽；需要更多已资格环境。若先做 preliminary 子集，必须在看到模型输出前冻结子集、分母、缺失/失败处理与配对分析版本。任务簇少于 10 时，Task146 只输出描述性估计，不报告 bootstrap CI。
5. 上述条件满足后，另行取得独立 GPU/模型评估授权。本轮没有该授权。

## 建议的下一步

优先申请 index138 的单任务 Docker 构建与资格执行授权，同时并行完成 Task146 的真实 receipt producer 接线设计和可复核的密钥登记方案；index138 若通过，再按原冻结顺序处理 index139。只有形成足够且预先固定的任务集合、生产 evaluator 真正消费过一条真实 receipt 后，再申请三模型配对推理。不要把这轮 CPU 合成指标作为模型证据。

执行提交：`dfebca9aa3ea97695575ba9ad4a0d00d2aa89468`

结案提交：见本分支最新提交；SHA 清单位于 `SHA256SUMS.txt`。
