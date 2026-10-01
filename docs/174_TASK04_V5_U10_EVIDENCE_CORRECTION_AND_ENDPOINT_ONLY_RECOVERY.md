# Protocol174 — TASK04 V5 U10 Evidence Correction and Endpoint-Only Recovery

当前 GitHub authoritative main：

`103770b35f5d4966ed844eeba9dc7d2f308c4851`

Protocol172 training 保持 CLOSED：

- 160/160 fresh training rollouts
- 10/10 finite optimizer updates
- U10 export complete
- runner exit 0
- no retraining
- no resume
- no V6

Protocol173 保持原 fail-closed 结论：

- compatibility copy not created
- endpoint authorization absent
- `ENDPOINT_EVAL_CLAIM` absent
- endpoint 0/40
- endpoint model calls = 0

本协议**不重开 Protocol173**。

本协议建立新的 evidence-correction chain，并在证据修复成立后授权一次新的 endpoint-only evaluation。

---

## 1. 已确认的 evidence defect

Protocol172 frozen closeout 和 Protocol173 derived inventory 中记录：

```text
special_tokens_map.json
bytes = 613

recorded "sha256":
76862e765266b85aa9459767e33cbaf13970f327e88d1c65846c2ddd3a1ecd
```

该字符串长度：

```text
62
```

因此它不是合法 SHA256。

当前原始 U10 export 文件：

```text
runs/lr_low_recovery169_v5/exports/global_step_10/policy/special_tokens_map.json
```

计算：

```text
bytes = 613

sha256 =
76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd
```

长度：

```text
64
```

且：

```text
current_64_sha
删除第 41–42 位 "a0"
==
historical_62_char_record
```

这构成明确的 two-character omission pattern。

---

# 2. 历史证据禁止修改

严禁改写：

```text
Protocol172 closeout
task04_v5_fail_closed_endpoint_path_mismatch.json

Protocol173 inventory
task04_v5_u10_export_inventory.json

Protocol173 fail-closed record
task04_v5_u10_endpoint_recovery_fail_closed.json

旧 inventory digest
旧 Git commits
```

它们必须继续作为历史原始证据存在。

尤其：

**不要把旧 62 位值原地改成 64 位。**

---

# 3. 创建独立 forensic correction record

创建新的独立记录，例如：

```text
task04_v5_u10_export_hash_erratum_protocol174.json
```

状态建议：

```text
TASK04_V5_U10_EXPORT_HASH_RECORD_ERRATUM
```

记录：

```text
path
file size
historical malformed value
historical value length = 62
current actual SHA256
current actual length = 64
missing substring = "a0"
deletion offset = 40 zero-based
```

并绑定：

```text
Protocol172 closeout raw SHA
Protocol173 frozen inventory raw SHA
Protocol173 fail-closed raw SHA
current source-file stat
```

明确分类：

```text
candidate_recording_transcription_defect
```

此时先不要称它为最终 resolved。

---

# 4. 独立 forensic verification

在任何 compatibility copy 或 endpoint authorization 前，完成以下验证。

## A. 全量 17-file rehash

重新只读 hash 当前 U10 export 的全部 17 个文件。

不要遇到 special_tokens mismatch 就提前退出。

生成完整报告。

要求：

```text
16 files:
size == frozen record
sha256 == frozen record
```

对于 special_tokens_map.json：

```text
size == 613
historical recorded hash length == 62
current hash length == 64
```

如果除了该文件之外**任何文件**发生 mismatch：

```text
FAIL-CLOSED
STOP
```

---

## B. Base-model independent reference

只读检查 pristine frozen model：

```text
/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B/
```

如果存在：

```text
special_tokens_map.json
```

计算：

```text
size
sha256
byte-for-byte comparison
```

期望：

```text
base model special_tokens_map.json
==
current U10 export special_tokens_map.json
```

即：

```text
SHA256 =
76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd
```

如果 base file 存在但 byte identity 不成立：

```text
STOP
```

不要自行解释。

如果 base model 中没有该文件，则不要因此失败，继续下面的其它独立证据。

---

## C. Search other immutable historical exports if available

只读搜索已有 sealed exports / model manifests 中的：

```text
special_tokens_map.json
```

尤其优先：

```text
TASK02 final export
TASK03 exports
other Qwen3-8B frozen semantic exports
```

只使用已经存在、早于 Protocol174 的资产。

如果找到独立副本，记录：

```text
path
mtime
size
sha256
byte identity
```

如果至少一个独立历史副本与当前 U10 文件完全一致：

作为额外交叉证据。

不要为了制造证明而生成新 export。

---

## D. Timestamp/provenance audit

记录当前 U10 file：

```text
mtime
ctime if useful
size
inode metadata if useful
```

与：

```text
U10 export completion timestamp
runner end timestamp
```

对比。

当前已知 mtime：

```text
2026-09-30T22:57:50.636136513Z
```

应明确说明它发生于原 V5 training/export 生命周期内，而不是 Protocol173 之后。

---

# 5. Evidence correction PASS 条件

只有满足：

```text
1. historical recorded hash length == 62
2. actual current hash is valid 64-char SHA256
3. historical 62-char string ==
   actual hash with exactly "a0" removed
4. file size remains 613
5. all other 16 U10 export files match historical frozen evidence
6. no evidence of post-export modification
```

并且至少满足以下一种独立 corroboration：

```text
A. pristine Qwen3-8B copy byte-identical
or
B. another pre-existing sealed export copy byte-identical
```

才可以将结论升级为：

```text
TASK04_V5_U10_SPECIAL_TOKENS_HASH_TRANSCRIPTION_ERROR_CONFIRMED
```

如果没有独立 corroboration：

```text
STOP
```

不要仅凭字符串形状继续 endpoint。

---

# 6. Corrected inventory

Evidence correction PASS 后，创建：

```text
task04_v5_u10_export_inventory_protocol174_corrected.json
```

它是新的 inventory，不覆盖旧 inventory。

17 个文件必须全部由**当前原始 U10 export 重新计算**。

不得从旧 JSON 文本直接复制 hash。

特别：

```text
special_tokens_map.json =
76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd
```

生成：

```text
raw SHA256
canonical SHA256
```

并创建 digest sidecar。

corrected inventory 必须显式链接：

```text
supersedes_for_future_verification_only:
old Protocol173 inventory

does_not_modify:
Protocol172 closeout
Protocol173 fail-closed evidence
```

---

# 7. Corrected inventory qualification

使用 corrected inventory 对原 U10 source：

```text
17/17
size PASS
SHA256 PASS
file-set PASS
no symlink PASS
total bytes PASS
```

必须完整执行。

不能 special-case 跳过 `special_tokens_map.json`。

---

# 8. Compatibility copy

仅在 corrected inventory 17/17 PASS 后重新开始 compatibility preparation。

仍然：

```text
SOURCE =
runs/lr_low_recovery169_v5/exports/global_step_10/policy

TARGET =
compat/lr_low_recovery169_v5_update10/policy
```

保持 Protocol173 已授权 semantics：

唯一允许 metadata change：

```text
config.json.architectures:

["FSDPQwen3ForCausalLM"]
→
["Qwen3ForCausalLM"]
```

其它：

```text
all weight shards byte-identical
tokenizer files byte-identical
special_tokens_map.json byte-identical
index byte-identical
```

禁止：

```text
weight conversion
merge
resave
quantization
tokenizer rewrite
```

---

# 9. Protocol173 已失败的旧 builder

不要覆盖旧失败证据。

允许：

- 修复 builder 使其绑定 corrected Protocol174 inventory；
- 或创建新的 Protocol174 builder。

推荐新文件，避免历史歧义：

```text
task04_v5_build_compatibility_copy_protocol174.py
```

其行为除了 inventory source 外，应与 Protocol173 builder 保持一致。

---

# 10. 新 endpoint authorization

Protocol173 没有创建 endpoint auth，所以不存在 endpoint slot consumption。

创建新的：

```text
TASK04_V5_U10_ENDPOINT_RECOVERY_AUTHORIZED_PROTOCOL174
```

只授权：

```text
existing V5 U10
one frozen LOW endpoint
40 trajectories
no training
```

绑定：

```text
Protocol172 training closeout SHA
Protocol173 fail-closed SHA
Protocol174 erratum SHA
Protocol174 corrected inventory SHA
compatibility provenance SHA
recovery wrapper SHA
TASK03 evaluator SHA
endpoint manifest SHA
train parquet SHA
model path
endpoint root
condition
H8
```

明确：

```text
training_rollouts = 0
optimizer_updates = 0
critic = 0
teacher = 0
resume = forbidden
training_dispatch = forbidden
```

---

# 11. 新独立 endpoint one-shot state

Protocol174 使用新的独立 identity/state。

例如：

```text
status/v5_endpoint_recovery_protocol174/<AUTH_SHA_PREFIX>/
```

消费边界：

```text
ENDPOINT_EVAL_CLAIM
```

exclusive create + fsync。

Protocol172 training `DISPATCH_CLAIM`：

**不重置、不删除、不复用。**

---

# 12. Claim 前 Goal Mode

在 Protocol174 `ENDPOINT_EVAL_CLAIM` 出现之前：

Codex 可以自行修复：

```text
path typo
argument plumbing
inventory reference
digest sidecar reference
stdlib validation bug
evidence file path
```

条件是：

- 不改变 evaluator；
- 不改变 endpoint manifest；
- 不改变 tasks/seeds/H8；
- 不改变 model weights；
- 不改变 generation/evaluation semantics。

任何 source change：

```text
test
→ commit
→ GitHub reverse verify
→ rebuild authorization if binding changed
```

不需要为普通 preclaim plumbing 再回来请求用户。

---

# 13. Claim 前最终检查

必须 PASS：

```text
Protocol172 U10 weights unchanged
corrected inventory 17/17 PASS
compatibility provenance PASS

TASK03 evaluator SHA =
f93b649863b0c9707d64cb61b7ddfdeade274ffd2c3ff5159d5dfb75d8db0476

endpoint manifest SHA =
c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864

condition =
TASK04_GRPO_LR_LOW_U10

endpoint root absent
Protocol174 claim absent
```

GPU/process state clean。

---

# 14. Endpoint execution

然后创建唯一：

```text
ENDPOINT_EVAL_CLAIM
```

从此：

```text
NO source change
NO auth change
NO path fix
NO endpoint retry
```

执行：

```text
TASK04_GRPO_LR_LOW_U10
```

目标：

```text
40/40 canonical trajectories
```

禁止 HIGH。

禁止补跑。

禁止换 seed/task。

---

# 15. Endpoint 成功判定

要求：

```text
40/40 trajectory identities match manifest
normal evaluator completion
one execution only
```

记录：

```text
successes = X/40
```

该值才可以与历史：

```text
BASE = 22/40
GRPO = 25/40
```

并列描述。

不要把：

```text
training reward = 72/160
```

作为 endpoint 能力结果。

---

# 16. Endpoint claim 后失败

任何错误：

```text
FAIL-CLOSED
preserve evidence
NO retry
NO second Protocol174 claim
NO V6
```

---

# 17. Closeout

最终 seal：

```text
Protocol174 forensic report
old malformed 62-char record
correct 64-char actual SHA
independent corroboration
corrected inventory
compatibility provenance
endpoint auth SHA
ENDPOINT_EVAL_CLAIM SHA/time
40 task/seed identities
X/40 result
GPU/process state
```

GitHub：

```text
commit
push
reverse-fetch
hash verify
```

然后 STOP。

---

# Scientific interpretation rule

Protocol174 不改变训练，也不改变 evaluator、tasks、seeds 或 verifier。

它只纠正一个**语法上不可能成立的 62-character SHA256 evidence record**，并要求独立历史副本对当前 613-byte file 做 byte-level corroboration。

因此只有 forensic gate PASS 后，endpoint 才可恢复。

若 forensic gate FAIL：

保持 Protocol173 fail-closed，永不运行 endpoint。