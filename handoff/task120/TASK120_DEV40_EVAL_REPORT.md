# Task120 固定 DEV40 评估报告

状态：`NOT STARTED`。Task120 尚未创建评估 claim、加载候选模型或发送生成请求。

本文件将在真实 vLLM 探针及所有新鲜模型、评估器、资源、授权和路径门禁通过后更新。若任一前置条件失败，记录 `PRECLAIM_BLOCKED / NOT EVALUATED`；这不等于 0/40。若 claim 已消费后发生错误，记录 `FAILED / ONE_SHOT_CONSUMED`，不得重试。

候选模型：`M2_POSTHOC_CANDIDATE`。冻结比较：M0 20/40、旧 M2 9/40、M3 24/40。评估目标为冻结 Task86 DEV40 的 40 个槽位，保持原采样、环境及 Verifier。

最终报告将区分中间轨迹数与最终 40 槽结果，附任务级成绩、配对转移、Claim/summary/trajectory/event 身份和 SHA256。所有结果仅代表单次、已反复观察的 in-pool DEV 诊断，不代表外部泛化。
