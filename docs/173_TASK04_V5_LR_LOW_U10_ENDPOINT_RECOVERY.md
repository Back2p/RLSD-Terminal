# Protocol173 — TASK04 V5 LR-LOW U10 Frozen Endpoint Recovery

Source attachment SHA256: `6eb980fa9b3709dd6d67569b96641e4ba11dc415639e55002e6e7083bfac6711`.

---

# 目标

只对已经完成并封存的 V5 LR-LOW U10 模型做一次冻结 endpoint evaluation。

**绝对不重新训练。**

最终只允许两个状态：

```text
SUCCESS:
40/40 frozen endpoint trajectories 完成，得到 LR-LOW endpoint success count。

FAIL-CLOSED:
endpoint recovery 在首次模型推理之前或执行过程中出现无法在冻结评估语义内解决的问题，保存证据并停止。
```

---

# 当前权威状态

GitHub main：

```text
1ccd937988680be539c04bfd040da5f7d551c0a1
```

Protocol172 training：

```text
fresh rollouts       = 160/160
optimizer updates    = 10/10
generation attempts  = 1020
training reward      = 72/160
critic               = 0
teacher              = 0
runner exit           = 0
```

U10 export：

```text
.../runs/lr_low_recovery169_v5/exports/global_step_10/policy
```

已经：

```text
7 weight shards PASS
17 files recorded
structural verifier PASS
AutoConfig PASS
tokenizer PASS
no model inference during validation
```

Protocol172 `DISPATCH_CLAIM` 已消费。

因此：

```text
NO retraining
NO resume
NO second scientific dispatch
NO V6
```

---

# 1. 本协议不是训练授权

Protocol173 只授权：

```text
existing frozen U10
→ compatibility preparation
→ frozen endpoint evaluation
→ endpoint result seal
```

禁止：

```text
optimizer step
training rollout
training generation
checkpoint modification
export modification
resume
retraining
LR-HIGH
extra seed
blind
Terminal-Bench
```

---

# 2. 保持 Protocol172 fail-closed 证据 immutable

以下证据保持原样：

```text
task04_v5_fail_closed_endpoint_path_mismatch.json
DISPATCH_CLAIM
DISPATCH_ACCEPTED
LAUNCHER_ENTERED
SCIENTIFIC_LAUNCHER_EXIT
runner.log
accounting
optimizer events
U10 export
```

不要覆盖或重新解释历史记录。

Protocol172 的结论仍然是：

```text
training PASS
endpoint NOT STARTED
```

Protocol173 的结果作为独立后续记录。

---

# 3. 冻结 evaluation semantics

必须继续使用原 TASK03 evaluator：

```text
TASK03 evaluator SHA256 =
f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476
```

不得修改 TASK03 evaluator。

继续使用原冻结：

```text
endpoint manifest SHA256 =
c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864
```

保持：

```text
same tasks
same seeds
same H8
same verifier
same evaluator
same train/eval auxiliary data
same condition semantics
```

只允许修正：

```text
model filesystem path
endpoint output filesystem path
```

也就是 operational routing，不允许改变 evaluation logic。

---

# 4. 不修改旧 task04_eval_dispatch.py

旧 wrapper：

```text
SHA256 =
aaeecb0dcb9731975b8cc305ac6cd81cc8ec05ba20a1945aa5867e5fd9450d52
```

保持 immutable。

不要直接改它。

新建一个明确的 recovery wrapper，例如：

```text
task04_v5_endpoint_recovery_dispatch.py
```

它应最大程度复制旧 wrapper。

除了 LOW 的 filesystem mapping 外，逻辑 diff 必须为 0。

HIGH 不授权执行。

---

# 5. LOW mapping 的唯一允许修改

旧：

```text
model:
TASK04_ROOT / "compat/lr_low_update10/policy"

run:
TASK04_ROOT / "runs/lr_low_endpoint"
```

新 recovery routing 必须指向 Protocol172 authorization-bound roots：

```text
compatibility root:
TASK04_ROOT / "compat/lr_low_recovery169_v5_update10"

endpoint root:
TASK04_ROOT / "runs/lr_low_recovery169_v5_endpoint"
```

model 的最终具体 policy path 必须遵循已经存在的 TASK04 compatibility layout。

如果历史 compatibility contract 的布局是：

```text
<compatibility_root>/policy
```

则使用：

```text
TASK04_ROOT /
"compat/lr_low_recovery169_v5_update10/policy"
```

**不要凭猜测创造新的目录结构。**

先审计历史 compatibility-copy implementation/layout。

如果无法证明 exact compatibility layout：

```text
STOP before inference
```

---

# 6. Compatibility copy

当前：

```text
compatibility_copy_created = false
```

因此先基于已验证的 U10 export 创建 recovery169 compatibility copy。

来源唯一为：

```text
runs/lr_low_recovery169_v5/exports/global_step_10/policy
```

目标唯一为：

```text
compat/lr_low_recovery169_v5_update10
```

必须使用项目原本已经冻结/验证过的：

```text
metadata-only compatibility semantics
```

不得：

```text
modify model weights
convert weights
merge weights
requantize
resave model
change config semantics
```

创建后验证：

```text
weight shard identity
index identity
config/tokenizer identity
source → compatibility provenance
```

如果 compatibility procedure 会改变模型权重字节：

```text
STOP
```

---

# 7. Endpoint Recovery Authorization

创建一个全新的、独立的授权记录。

不要复用：

```text
TASK04_LR_LOW_MODEL_CALL_AUTHORIZED_V5
```

建议状态名称：

```text
TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED
```

它只授权：

```text
one frozen endpoint evaluation
40 trajectories
existing U10 only
no training
```

至少绑定：

```text
Protocol172 fail-closed record SHA
U10 export file inventory/hashes
compatibility provenance/hash
new endpoint recovery wrapper SHA
old frozen TASK03 evaluator SHA
endpoint manifest SHA
train/eval auxiliary parquet SHA
endpoint root
model path
condition
H8
40-trajectory budget
```

并明确：

```text
optimizer_updates = 0
training_rollouts = 0
critic = 0
teacher = 0
training_resume = forbidden
training_dispatch = forbidden
```

---

# 8. 独立 endpoint one-shot boundary

Protocol172 的 training claim 不再参与本次控制。

为 Protocol173 建立独立 evaluation state，例如：

```text
status/v5_endpoint_recovery/<AUTH_SHA_PREFIX>/
```

消费边界：

```text
ENDPOINT_EVAL_CLAIM
```

要求 exclusive create + fsync。

在该 marker 创建前，可以进行 model-free plumbing 修复。

创建后：

```text
NO evaluator source changes
NO path changes
NO manifest changes
NO endpoint retry
```

---

# 9. Pre-eval model-free qualification

在 `ENDPOINT_EVAL_CLAIM` 前验证：

```text
U10 original export hashes unchanged
7 shard hashes unchanged
config/tokenizer unchanged
Protocol172 training evidence unchanged

compatibility source identity PASS

new wrapper imports PASS
pinned TASK03 evaluator SHA PASS
endpoint manifest SHA PASS

LOW model path == authorized V5 compatibility policy
LOW run path == authorized V5 endpoint root

endpoint root absent
```

同时确认 recovery wrapper 与旧 wrapper semantic diff：

```text
only LOW model/run path mapping
```

其它变化为 0。

---

# 10. Fresh host audit

执行前检查：

```text
8 × RTX4090 available
no conflicting TASK03/TASK04 eval process
endpoint root absent
no previous ENDPOINT_EVAL_CLAIM
```

磁盘满足正常 evaluator 运行要求。

不要清理历史 evidence。

不要触碰：

```text
docker_registry_proxy_20260901
```

---

# 11. 正式 endpoint

然后只执行：

```text
TASK04_GRPO_LR_LOW_U10
```

一次。

目标：

```text
40/40 canonical endpoint trajectories
```

禁止：

```text
LR-HIGH
其它 condition
更换 task
更换 seed
补失败 trajectory
结果不好重跑
```

---

# 12. Endpoint 成功条件

只有：

```text
40/40 endpoint trajectories recorded
all canonical task/seed identities match frozen manifest
evaluator completed normally
```

才算：

```text
TASK04 V5 LR-LOW ENDPOINT SUCCESS
```

最终报告：

```text
LR-LOW endpoint = X / 40
```

---

# 13. 不要把 training reward 当 endpoint

最终同时保留两个不同指标：

```text
training rollout reward:
72 / 160
```

和：

```text
frozen endpoint:
X / 40
```

明确说明二者属于不同数据、不同阶段，不直接等价。

---

# 14. Endpoint 出错规则

如果 `ENDPOINT_EVAL_CLAIM` 前发现纯路径/metadata plumbing 问题：

可以在不改变 evaluation semantics 的情况下最小修复、重新封存 authorization，然后继续。

如果需要修改：

```text
TASK03 evaluator
manifest
tasks
seeds
verifier
H8
model weights
generation/evaluation semantics
```

则 STOP。

一旦 `ENDPOINT_EVAL_CLAIM` 已存在，任何错误：

```text
preserve evidence
NO retry
STOP
```

---

# 15. Closeout

无论 SUCCESS 或 FAIL-CLOSED，提交新的独立 closeout。

SUCCESS 至少记录：

```text
Protocol172 source/run identity
U10 export hashes
compatibility provenance
endpoint-recovery auth SHA
recovery wrapper SHA
TASK03 evaluator SHA
manifest SHA
ENDPOINT_EVAL_CLAIM SHA/time
40 trajectory identities
success count X/40
GPU/process final state
```

然后 GitHub：

```text
commit
push
reverse-fetch
hash verify
STOP
```

---

# 16. 明确禁止事项

Protocol173 不授权：

```text
重新训练 LR-LOW
resume LR-LOW
V6
第二次 training dispatch
LR-HIGH
额外 seed
blind
Terminal-Bench
Hindsight
RLSD
cleanup
```

Protocol173 唯一目标：

> 使用已经完成且不可变的 V5 U10 权重，通过与历史完全相同的 evaluator/manifest/seed/verifier，仅修正错误的 filesystem routing，取得缺失的 40-trajectory LR-LOW endpoint 结果。