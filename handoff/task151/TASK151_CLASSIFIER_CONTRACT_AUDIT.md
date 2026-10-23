# Task151｜评分合同审计与修复

状态：`CLASSIFIER_CONTRACT_ENGINEERING_PASS`（CPU-only）

执行代码提交：`0e223e74065a9256a3c7350248efd9de3891c91d`  
基线：Task148–150 执行提交 `5d1f75ad7ae977725dd4a620f62e6b02759cf29a`；结案提交 `cd714633767db0b3c17a3e648798f9a7451e3684`。

## 修复

`handoff/task148/runtime/task148_contract.py` 做了两项最小调整：

1. Pristine 的所有冻结用例都通过时，分类器现在返回 `INVALID` 且不产生 reward。合法 `VALID_NEGATIVE / 0` 必须至少含一个按冻结策略预先定义、并由真实证据精确匹配的任务负例；意外失败仍由既有测试数、JUnit、控制台、退出码、用例身份及断言/路径绑定检查拒绝。
2. role / operation crosswalk 改为封闭词汇表。未知值即使与证据字符串完全相同也拒绝；既有合法 Task149 映射保留。

审核词汇：

- role：`TASK_OUTPUT` → `TASK_OUTPUT` / `TASK_OUTPUT_FILE` / `TASK_OUTPUT_DIRECTORY`；`PREEXISTING_INPUT_MODIFIED_BY_REFERENCE` 精确对应；`PREEXISTING_INPUT_DIRECTORY_ENUMERATION` → 两种已审查的初态目录枚举证据标签。
- operation：`iterdir`、`stat`（含 `os.stat` 证据别名）、`open`（含 `open-read` 证据别名）、`read_bytes`（含已审查的描述性别名）、`read_text`。

新增回归覆盖：Pristine 全通过拒绝、未知相同 role 拒绝、未知相同 operation 拒绝，以及进入生产分类函数时对未知策略词汇拒绝。Task148 已有 Task149 合法目录分支与文件缺失路径测试继续通过。没有改动 Task148/149 历史回执、策略真值或旧 Claim。

## 验证

固定服务器 Python 3.12.14 下相关 Task121、122、144–148、150、151 回归共 110 项：109 passed、1 skipped、0 failed。唯一跳过项需要精确冻结源树的外部只读副本；其余 Task148 pytest hook 专项测试在固定服务器实际运行并通过。最终代码提交日志：[`TASK151_SERVER_REGRESSION_0e223e7.log`](evidence/TASK151_SERVER_REGRESSION_0e223e7.log)，SHA256 `47863a511e974174e9e559914e89e9f339b0e8b64b77bbec2223898affb5fe03`。

本结论仅说明分类器合同可作为后续独立环境资格工程基线；不追认 Task148/149 正式运行，也不自动授权新 Claim。
