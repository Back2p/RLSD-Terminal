# Task155 CPU Canary 结案

## 结论

Task155 的服务器 preflight 与固定 Python 回归通过，但唯一正式工程 Canary 在 Stage0A 初始化 Task150 Capture 时失败，结案状态为 ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED。本次没有启动 Docker 容器、没有执行 action、没有启动 pytest，因此没有 Verifier reward，也没有 Capture manifest 或最终回执。

Task153 仍保持 ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED，其原始证据未变。

## 已完成门禁

- 服务器身份：lh4090-node031；Python：3.12.14。
- 执行 checkout：febae7b129b99b3eacd7cc802ae7562024d4259f，运行前及测试后均为干净工作树。
- 固定服务器回归：58/58 通过，日志 SHA256：ee8cee90658901452feee172d09b3d916c7560107402abe9e4229bf1718d99c2。
- Task155 preflight：PRECLAIM_PASS；报告 SHA256：a7187b04df65ae13575a3cead36a2f001b06c4318dd862e2585b955faa17bdd6。
- 冻结 Task132 镜像：sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334；依赖树 SHA256：ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443。
- preflight 时 Docker 根盘可用空间：51,010,392,064 bytes，高于 44 GiB 警戒线；Task152、Task153、Task155 所有权标签容器均为 0。
- Task153 只读 replay：POSTHOC_READ_ONLY_REPLAY_PASS，13 项冻结文件哈希一致，26 文件运行树前后摘要一致，消费标记摘要前后相同。

## 失败阶段与根因

Task155 runner 进入生产 Stage0A 的 agent_loop() 后，Task150 Capture 在开始推理、创建环境或启动容器之前拒绝了 capture identity。Task155 构造的身份对象多带了 execution_commit；Task150 的冻结校验要求字段集合精确匹配，不接受额外字段。

这是 Task155 与 Task150 的接口接线错误，不是 Docker、pytest、Verifier 或 reward bridge 失败。失败回执确认 pytest_started=false，且本次 adapter 列表为空。远程运行目录中没有 Docker evidence、pytest 文件、Capture manifest 或 Task155 最终 receipt。

## one-shot 与现场

Task155 消费标记与 RUN_STARTED.json 均已创建，SHA256 都为 37f83fb8074c239bc3bb3038b5c18c1d126c0d316af0cf33c2655c01d0282dba。Task155 失败回执 SHA256 为 53236d071408bf3b6a22012710a19743bfc5fa649b144f06689a9e15bb353122。

失败后 Task155 容器数为 0，Docker 根盘可用空间为 51,010,383,872 bytes。未清理任何共享 Docker 资产。不得重试、resume 或补写成功回执。

后续若另行授权工程修复，Capture identity 应严格使用 Task150 固定字段集合；执行提交、授权记录及运行身份应保存在各自的 manifest/receipt 字段中，不要塞入 Capture identity。该建议不改变本次冻结执行代码或已消费状态。
