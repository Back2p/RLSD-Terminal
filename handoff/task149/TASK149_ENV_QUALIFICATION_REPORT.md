# Task149｜index139 环境资格结案

**终态：FAILED / ONE_SHOT_CONSUMED**  
目标：index139 / task_000000_8113449f  
正式执行代码提交：5f670906996d78bb7dd461aff9378f64f45e74ce

## 结果

Claim 前预检和同提交 Docker 合成四阶段 E2E 通过。最终镜像为 sha256:e95cecf8295b592e3d0738ef00e753e88600f0f4070c26028a7935f2676b535a。正式 Pristine 初态检查 2/2 通过；冻结 Verifier 的 4 个 testcase 均执行，JUnit 为 4 failures、0 errors、0 skipped，pytest 返回码为 1。

正式 adapter 因失败点与冻结策略/静态证据无法匹配而返回 INVALID，未写 reward。Reference、Reset-01、Reset-02 均为 NOT_RUN，因此没有环境资格结果。

## 根因与只读后验回放

冻结语义策略与静态访问证据采用不同粒度的术语：例如策略用 stat、open 描述允许的源操作，静态证据则记录 os.stat、open-read；目录枚举的策略角色也比静态证据角色更具体。旧分类器要求字符串完全相等，因此拒绝了与冻结源码行、路径摘要及异常路径均吻合的两处输出缺失证据，以及目录枚举分支。

修复提交 5d1f75ad7ae977725dd4a620f62e6b02759cf29a 在生产分类器中加入封闭的角色/操作 crosswalk。没有改变冻结 Policy、异常集合、源码行、断言摘要或目标路径，也没有放宽 FileNotFoundError 的范围。未知映射仍 fail-closed。

修复后使用 Task149 已封存的真实 Pristine JUnit、console、call-report、路径状态、策略和源码，通过正式 classify_result() 做了只读工程回放。分类器返回 VALID_NEGATIVE / reward=0；受保护的 Claim、RUN_STARTED、事件和失败回执前后哈希一致，历史 reward 文件仍不存在。

**此回放不是 Task149 正式 reward，也没有追认资格。** 它只证明修复后的分类器可以正确消费该次不可变证据。正式 Claim 已消费且保持失败。

## 状态边界

- Claim：已消费并封存。
- 正式 Pristine reward：未取得；后验分类器回放值不得当作正式 reward。
- Reference / Reset：未运行。
- 模型/GPU：未使用。
- 不得使用 Task149 的 Pristine 后验回放与其他 Claim 的阶段拼接资格结果。

原始 pytest 内容及任务私有路径留在受控服务器；公开材料仅保留状态、计数及 SHA256。
