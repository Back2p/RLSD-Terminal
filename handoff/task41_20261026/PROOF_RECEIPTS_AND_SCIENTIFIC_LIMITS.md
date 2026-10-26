# 删除证据与科研边界

Task03 run `/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04/runs/task03_grpo_seed17_fullft_20updates` 已正常结束：exit code 0，optimizer 指标到 global_step 20，step20 checkpoint 存在。Step5、10、20 HF 导出索引各有 399 个键、7 个分片且缺失数为 0，config/tokenizer 存在；全部保留。限定范围的 Task03 文本/配置搜索没有发现对 step5/step10 恢复路径的引用；无活跃 Task03/Task39 训练进程。

初次 `lsof +D` 输出没有候选路径，但报告 Docker overlay 的全局扫描警告，故不单独依赖它。2026-10-26T15:33:11Z 通过 `/proc/*/fd` 对两个精确候选根逐一检查，未发现指向候选文件的打开句柄。

拟删 28 个普通文件，包括 FSDP 模型训练分片、optimizer 分片、extra state、trainer/data state。不可逆后果是不能从 step5 或 step10 恢复训练。保留同一步 HF 推理导出和最终 step20 训练 checkpoint。HF 导出不等同于可恢复的 FSDP optimizer 状态，本报告不作字节等价声明。

所有服务器删除前元数据以 DRY_RUN_MANIFEST 为基线，删除后真实释放量以 df 差值为准。

