# Task108｜真实交互证据摘要

原始完整事件文件只保存在受控服务器：

`/mnt/data/ywj/task108_positive_env_smoke_20261020/controls/certified_reference_positive/receipts/episode_fea643c54c584434aef6c59a39fb85bb.jsonl`

receipt SHA256：`22c5b328382ef43bf2feab4a2ed03f28845a6d730176268ca51a44afa5b0f2fe`。GitHub 不包含原始 assistant 文本、命令文本、stdout、stderr 或 observation 原文。

## 记录核验

- 共 11 个事件：`episode_started`、两次 `model_input`、两次 `assistant_action`、一次实际 `tool_feedback`、两次 `generator_feedback`、一次 `verifier_result`、一次 `generator_result_completed`。
- 每个事件的顺序、previous hash 和 event SHA256 均重新核验通过；生成器完成事件恰好 1 个且位于末尾。
- 实际执行命令数为 1；命令 SHA256 为 `fabe6531b35b9ef9671530e3fce86dcf1526be972a320799d295ef583da218b0`，与冻结 Task83 reference 一致。
- stdout：84 字符，SHA256 `11af493cda332be676581d72c72e4747238137f5df009c50f51f3cf94c705ccf`。stderr：123 字符，SHA256 `b9e707e918b4a108c338f6949a61a666ecdd8f1d99e4a16442d17ccdd7115412`。原文仅在服务器 receipt 中。
- returncode `0`；timeout `false`。Parser action 记录为一条 command，之后为 done；后续未再发 shell command。
- TermiGen observation SHA256 `17766962ee694b63488d645aaaf5c2c5541744cf8cbec4c46b95e4e53d8629b4`。逐值核验：与记录器保存的 `generator_feedback.observation` 一致，也与第二次 fake inference 请求最后一条 user message 一致。
- 两次 fake inference 请求对应同一个新 episode UID `fea643c54c584434aef6c59a39fb85bb`，不复用认证参考 rollout UID。
- Token 输出 1,896 个；response token ID、loss mask 与 prompt token ID 的摘要保存在受控 summary 中。

## 未观测字段

`cwd` 为 `NOT_CAPTURED`（Task105 wrapper 未暴露该字段），不能据此声称已核验工作目录。Verifier 隐藏断言为 `NOT_EXPOSED`；没有尝试读取或推断隐藏测试内容。
