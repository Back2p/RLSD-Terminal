# Task145｜96-key Evaluator Builder→Validator Integration

执行代码提交：`56a75c04ff4e4b931b8d063eb4f405f32be328ba`；`task145_eval_contract.py` SHA256：`54056c5bf098da7cdb9cf8e8ad68b07ea340d357ca66d4336727c99456823f5f`。

## 结论

状态：`TASK145_FUTURE_PRODUCTION_CONTRACT_CPU_LOCAL_PASS`。

Task145 新增了一份版本化的 96-key builder→validator 合同，并用 Task122 冻结 manifest 中的真实 key 顺序和三种模型身份完成纯合成 CPU 流水线测试。它是未来生产执行器可复用的合同，不是已接入的 GPU evaluator，也不代表模型评估已经具备运行条件。

## 代码基线与旧组件关系

- Task121 `normalize_key()` 被直接加载并复用；Task145 在它外层统一异常类型，不改变其严格规则：只接受长度为 3 的 list/tuple、非空字符串 task ID、精确 `int` seed/slot（拒绝 `bool`）。Task121 源码 SHA256：`ec38631e94be593b6249ae1ff756e3aeec91beb769dfe337e89ef6f0922e4d2c`。
- Task121 的 `validate_key_contract()` 固定要求 40 个 key，本合同不调用它作为 96-key validator。回归再次确认旧 40-key 校验器会拒绝 96-key grid。
- Task122 的 `build_ordered_slot_keys()` 和 Task145 对冻结 manifest 的展开结果逐项比对；96 个有序 key、唯一性及 key-order SHA 一致。Task122 helper SHA256：`2f8d9d485003ac2f21e105434d5e9113f4b5e1bb7baf90abf60657dfaa04b7c9`。
- 输入 manifest SHA256：`8f383867b3ed9d9e567ab74eda3b7ca36dcd17c59f3cec73dcfbef919e5770a4`；protocol SHA256：`08e835dd042c1f168fe57d1432aaae622d757cfc1358a2525cc51460d0245596`。
- 本次检查到的 Task118 evaluator 是冻结 DEV40 / 40-key 路径；Task121/122 提供的是离线验证 helper。仓库没有正式接入 Task122 24-task、96-key 计划的 GPU evaluator。Task145 因而新增 future-production contract，没有修改旧 runner，也不宣称已经接通 GPU 推理入口。

## 新合同做什么

入口位于 `runtime/task145_eval_contract.py`：

1. `load_frozen_contract()` 校验 Task122 manifest、protocol、Task121 normalizer 与 Task122 helper 的冻结 SHA；从 manifest 读取并校验 24 个任务、每任务 4 个槽、每模型 96 个 key、三模型共 288 个条件/key 记录，以及冻结生成参数和请求上限。
2. `build_eval_run()` 要求三个模型条件各提供完整、有序的 96 个记录；规范化 list/tuple key，绑定模型树身份、manifest/protocol/helper/key-order/runtime SHA，并为 envelope 生成内容 SHA。
3. `validate_eval_run()` 独立重验字段、身份、顺序、唯一性、阶段/状态组合和 reward 规则，然后计算三个条件的成功数、槽位观察率、逐任务结果、完整覆盖时的任务等权宏平均，以及所有三种模型配对的四格表。

当前 Task145 builder 和 validator 仅接受 `SYNTHETIC`。仅把输入标成 `OBSERVED` 不足以建立真实来源链，所以无回执认证的 observed 输入会被拒绝；未来真实 evaluator 需单独接入并认证每槽运行与 Verifier 回执，再扩展合同。

执行状态合同：

| 状态 | 合法阶段 | reward 规则 |
|---|---|---|
| `TASK_SUCCESS` | `VERIFIER` | 必须为精确整数 `1` |
| `TASK_FAILURE` | `VERIFIER` | 必须为精确整数 `0` |
| `PARSER_FAILURE` | `PARSER` | 必须为 `null` |
| `RUNTIME_FAILURE` | `MODEL_LOAD` / `GENERATION` / `ENVIRONMENT` / `VERIFIER` | 必须为 `null` |
| `TIMEOUT` | `MODEL_LOAD` / `GENERATION` / `ENVIRONMENT` / `VERIFIER` | 必须为 `null` |
| `INVALID_ENVIRONMENT` | `PREFLIGHT` / `ENVIRONMENT` | 必须为 `null` |
| `NOT_RUN` | `NOT_STARTED` | 必须为 `null` |

缺少记录、重复记录、错误 task/seed/slot、错序、非法阶段或 schema 外字段均拒绝。`NOT_RUN` 必须显式占据预期 key 且不带 reward；没有该 key 的记录则拒绝。执行故障从不自动转为任务失败。任务宏平均只在每个任务的 4 个槽均为有效 `TASK_SUCCESS/FAILURE` 时生成；否则该指标为 `null`。配对四格只使用双方均有有效二值结果的相同 key，并单列被排除的非计分状态。

## 三模型身份与只读配置核验

Task145 只读取冻结 manifest 的模型角色、树 SHA 和生成参数，没有访问模型目录或加载权重。

- M0：Task83 merged-SFT 初始化，**不是原始 Qwen3-8B**；manifest 树 SHA `54d03d…e43db`。
- M3：Task86 SFT+GRPO；来源证据 **PARTIAL**；manifest 树 SHA `e80c0f…604ab`。
- `M2_POSTHOC_CANDIDATE`：Task115 仍为 `FAILED / ONE_SHOT_CONSUMED`，Task116 事后候选验收、Task117 CPU Merge；不是标准成功 SFT completion；manifest 树 SHA `56cf8b…fd075e`。

本地核验了 H8、TP4、BF16、temperature/top-k/top-p/min-p、stop strings、token/input/output 限制、batch 参数、GPU memory utilization、`trust_remote_code` 及 768/模型、2304 总请求上限与 manifest 一致。模型当前文件树、tokenizer、实际 vLLM 加载兼容性均未验证。

## 本地合成流水线结果

测试生成了 288 条确定性合成记录：24 个冻结 task ID × 4 个冻结槽 × 3 个模型条件。合成 reward 只由测试内的周期公式生成，既不读取历史模型 reward，也不使用任务真值；每条记录和 envelope 均显式标记 `SYNTHETIC`。本报告/机器结果中的合成比例仅用于证明统计流水线执行，不是模型成绩。

测试还注入了 timeout、parser failure、runtime failure、invalid environment 与 not-run：它们均保留 `null` reward；有效分母只统计剩余的任务终态。缺失 key 则拒绝，不生成成功率或零分。

## 验证范围与未验证项

- Task145 本地 CPU：13/13 PASS，在 Python 3.12.13 与 3.14.6 两种本机解释器下均通过。
- Task121 原回归：12/12 PASS；Task122 原回归：14/14 PASS。三组合计 39/39 PASS。
- 本机 Python：3.12.13、3.14.6。服务器固定 Python 3.12.14 下运行 Task145 新代码：`NOT_VERIFIED`。
- Docker、Verifier、Reference、GPU、模型加载、真实生成及 claim：均未运行/未创建。
- 没有 Task122 GPU evaluator，因此尚不存在生产启动入口、实际 Verifier receipt 到 outcome 的可信转换、正式持久化链路或 GPU 配置装载验证。
- Task122 原协议还要求按任务聚类的 bootstrap 区间；正式执行前仍需冻结 bootstrap seed/重复次数，并把区间计算纳入完整分析管线。

所以本次结论仅为：**96-key 身份与统计合同已在本机合成 builder→validator 路径通过；生产模型评估仍未就绪。**
