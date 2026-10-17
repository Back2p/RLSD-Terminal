# Task86 data and split audit

Status: `DATA_READY / SFT_PREFLIGHT_PASS`; this is data qualification, not a model-effect result.

## Frozen inputs

- Reward-independent split: `task86_split_eval_manifest.json`, SHA256 `b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e`.
- Source Task83 training parquet SHA256: `bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff`.
- Task83 rollout provenance SHA256: `2c8b1f89edaec6b4a8437261bd6f1dd8ef14c1586e617c05fd172d22b40e6b30`.
- Generated SFT examples SHA256: `11f52c2d62e69085d1c877e8e6313e45856e7fe99431b0cd0c7dc9149fae9563`.
- Aggregate data manifest SHA256: `9e1c44d6820ef2279496c43b767577b2be5ad95b2e6359e2a5d0e9a12b75e3ab`.
- Task86 split: 10 fitting tasks and 10 heldout-for-this-run tasks; task-ID intersection is empty. The split was committed before success outcomes were inspected.

## Eligible SFT material

The audited Task83 source contains 80 rollout records. The 40 records belonging to Task86 heldout task IDs were excluded. Of the 40 fitting-task records, 24 are complete verifier-positive rollouts, covering 9 of the 10 fitting tasks. The one uncovered fitting task contributes no fabricated or relabeled example. These rollouts yield 135 parser-valid action-turn examples: 117 commands and 18 terminal `done` actions. Five invalid-parser turns are context-only and never supervised. The 135 examples cover 135 unique `(rollout_id, turn_index)` pairs; none is truncated. Maximum serialized sequence length is 4,377 tokens.

The builder binds each trajectory to its raw assistant-output record by rollout ID, checks the positive verifier receipt, command journal, parser result, raw action text, and historical action mask. The target is the parser-valid full `<command>…</command>` or canonical `<action>done</action>` plus one assistant end token. Private reasoning, prompts, and observations have label `-100` / loss mask zero. Raw prompts and action text remain on the server and are not published in this handoff.

## Evaluation boundary

All 10 frozen heldout-for-Task86 IDs are excluded from SFT and the new GRPO fitting data. The one-row SFT example in M0 has task ID `task_000000_789a0093`, outside this heldout set. This is a task-pool holdout for the Task86 incremental fitting, not an external benchmark or a claim that the tasks have never appeared in any historical project run. Any M0/M2/M3 result is preliminary and must not be described as generalization.

M0 is the existing Task83 merged-SFT initialization, not raw Qwen3-8B: 14 files / 16,397,432,912 bytes, receipt SHA256 `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`, tree inventory SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`. The new SFT starts from those exact bytes. Historical Task83 BASE/GRPO endpoint percentages are not inserted as comparable results.

## Model-free status

The actual Task83 Python 3.12.14 environment loaded the local Qwen fast tokenizer on CPU. Data manifest reports `model_loads=0`, `generation=0`, `optimizer_updates=0`, `evaluation=0`, `cuda_initialized=false`. The server-side Task86 preflight independently rechecked all 14 M0 files and all data/split hashes. No Task86 SFT claim or run root existed at that preflight.
