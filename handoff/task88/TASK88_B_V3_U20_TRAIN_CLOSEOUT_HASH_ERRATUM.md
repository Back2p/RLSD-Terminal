# Task88 B-v3 U20 closeout — SHA256 transcription erratum

This erratum supplements, but does not modify or replace, the immutable closeout committed at `664854798e303c197497f02a0baaff580a3557fd` (Git blob `5014ca788ad6e406d7110c09f7c988ef3006ed47`).

The closeout's per-file table contains two SHA256 transcription errors. The export files themselves were not changed. Fresh `sha256sum` results on `lh4090-node031` are:

| File | Bytes | Correct SHA256 |
|---|---:|---|
| `tokenizer_config.json` | 5,404 | `443bfa629eb16387a12edbf92a76f6a6f10b2af3b53d87ba1550adfcf45f7fa0` |
| `vocab.json` | 2,776,833 | `ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910` |

These corrected digests match the already-recorded U20 export-tree inventories; the seven weight-shard hashes, index hash, tokenizer JSON hash, and aggregate export-tree hashes remain unchanged. This is a documentation correction only, not a model/export modification.

The exact runtime Task86 M3 evaluator adapter used as the frozen evaluator reference is `/mnt/data/ywj/task86_sft_grpo_20261018/runtime/task86_m3_eval_bdf9c0f/task86_m3_eval.py`, SHA256 `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a`. Its embedded Task86 harness, N20 evaluator core, and manifest digests remain separately pinned by that adapter.
