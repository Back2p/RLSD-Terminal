# Task142｜index136 PRIMARY 环境资格结案

## 结论

`TASK142_PRIMARY_ENV_QUALIFIED`。Task122 冻结顺序中的 index136（PRIMARY）在唯一一次 Task142 Claim 中完成 Pristine、Reference-positive、Reset-01、Reset-02。Claim 已关闭；本次没有加载模型、使用 GPU、训练或进行模型能力评估。

本夜间授权的正式环境资格 Claim 已用满 **3/3**：Task140 成功、Task141 失败并封存、Task142 成功。不得再创建本轮新的正式资格 Claim。Task141 的失败状态保持不变。

## 身份与证据

| 项目 | 结果 |
|---|---|
| 任务 | index136 / `task_000000_edfab650` / PRIMARY |
| Task122 源树 SHA256 | `51571584ee99d669ab38efe07c28c3c1f5a33c3b4204ddccb38cbce520c9efca` |
| Verifier SHA256 | `7bec989ffd2726a11221b0350078522cb9aaac12969f365ce9aa0e85f0671e9d` |
| 初态测试 SHA256 | `7b73379998c11879343d4abd607c225d11b6ac59f470c6279676382f5d4ce268` |
| Reference SHA256 | `4bca6445b21a08526a454be911203b13f23fd0279e012088fe6ab7673631d7c5` |
| Docker 镜像 ID | `sha256:03ed35d28662ad58aad8f07b23debc7bcb2fb1c022d4f90577d37ddba2e95402` |
| 执行代码 commit | `bcce1ea730234438763d5d5a98cc438c637f2eac` |
| 正式结果 SHA256 | `14adc9e57d226240a6bb8d46b0083407cff0cf0bc1021ea6372dfd4ba68b4199` |
| Summary SHA256 | `cbfc0befd622b59e0eac4eddad4614809d40362037d6b24a8c9fc470e1d5d4c4` |
| Claim | 已消费并关闭；`one_shot=true`、`retry_allowed=false` |

原始 pytest 输出、Verifier 回执、参考动作输出及完整快照保留在受控服务器；未上传仓库。以上公开交付仅包含阶段状态、身份与脱敏证据摘要。

## 正式阶段结果

| 阶段 | 结果 |
|---|---|
| Pristine 初态测试 | 5/5 PASS |
| Pristine 冻结 Verifier | 3 项完整执行，`VALID_NEGATIVE`，reward=0 |
| Reference 执行 | SHA 匹配，退出码 0 |
| Reference 冻结 Verifier | 3/3 PASS，`VALID_POSITIVE`，reward=1 |
| Reference 执行前初态 | 与 Pristine 一致 |
| Reset-01 / Reset-02 | 均与 Pristine 一致 |
| 规范化初态快照 | 四阶段均为 `a21473ea84dd7390dde4054f4ea7a1580692c54a1b987a6533a668d81aa07816` |
| 事件链 | 11 个事件，哈希链验证通过 |
| 最终 Summary | 写入后重新读取并通过校验 |
| Claim 终态 | `CLOSED_QUALIFIED` |

Verifier 的 3 项测试数是本任务冻结合同的实际数量；不是 index135 的 5 项合同。Pristine pytest 退出码 1 来自预期任务负例，adapter 已按冻结语义合同判为合法 reward=0；Reference 的 pytest 退出码为 0。

## Claim 前工程门禁与自主修复

固定服务器 Python 3.12.14 的最终回归为 17 个套件、418 项测试通过。生产挂载探针、Pristine 与 Reference 源码探针以及同一执行 commit 下的 Docker 合成四阶段 E2E 均通过。合成 E2E 写入并复验 Summary，正式状态机与工程流程共用同一编排核心。

执行前的工程阶段发现并修复了四个不同问题，均发生在 Claim 创建之前：

1. 按测试函数聚合参数化用例，避免同一测试中的两个文件访问被错误当作重复 testcase。
2. 将 Reference shell `printf` 格式绑定到冻结源码摘要，并对格式占位符与归档名称做负向校验。
3. 兼容旧回归夹具中缺失的可选 capability 字段；未知 capability 仍被拒绝。
4. 允许冻结 Dockerfile 未声明语法版本时使用 Docker 默认 frontend；只接受合同允许的显式 directive。

每个问题均有对应回归测试。最终工程门禁与正式运行均绑定执行 commit `bcce1ea`，早期工程阻断没有消费正式 Claim。

## 资源与安全

容器使用 UID/GID 1002、无 Linux capability、无网络、无 GPU、无 Docker socket；冻结输入按合同只读挂载。执行结束后没有 Task142 残留容器。Docker 根盘在运行期间维持约 47.43 GiB 可用，高于 44 GiB 警戒线；没有 build/pull 后的共享资产清理，也没有触碰既有其他容器。

## 科研边界

Task142 证明 index136 环境可执行、Verifier 正反例有效、初态可重置。它不是模型成绩。该任务属于 Task122 预留 PRIMARY，且模型尚未在其上评估；但 Task87 已向研究者暴露过任务源与参考解，Task122 又看过 prompt。因此只能称为**模型-held-out 候选环境**，不能称为研究者盲测或全新外部基准。

Task142 成功不会改变 Task122 `INDEPENDENT_POOL_NOT_READY` 的总体状态；24 任务池尚未全部取得当前环境资格，Task121 键规范化也尚未接入并通过未来生产评估器的服务器集成回归。未获新授权前不加载 M0、M3 或扩展 SFT 候选。
