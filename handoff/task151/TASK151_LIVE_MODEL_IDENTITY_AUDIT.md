# Task151｜模型与环境身份只读核验

核验时间：2026-10-23（服务器固定环境；只读文件哈希和元数据核查，无模型加载、Tokenizer API 调用或 GPU 使用）。

## 模型资产

| 条件 | 当前树身份 | 文件数 / 字节 | 配置身份 | Tokenizer/chat template | 结论与来源边界 |
|---|---|---:|---|---|---|
| M0 | `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db` | 14 / 16,397,432,912 | config `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` | 与下方共同哈希一致 | 文件树与 Task122/Task117 身份一致；Task83 merged-SFT 初始化，不是原始 Qwen3-8B。 |
| M3 | `e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab` | 17 / 32,778,904,174 | config `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8` | 与下方共同哈希一致 | 按 Task86 冻结算法独立重算并匹配。历史 Task86 SFT+GRPO 身份材料已核对，但 Supervisor 标注的来源证据仍是 PARTIAL；身份匹配不补齐训练来源缺口。 |
| M2_POSTHOC_CANDIDATE | `56cf8bc142166988e12f51a191177fef2dd70dd61701916e68a28bc638fd075e` | 14 / 16,397,433,728 | config `434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4` | 与下方共同哈希一致 | Task115 FAILED / ONE_SHOT_CONSUMED；Task116 接受为 `ARTIFACT_CANDIDATE_VERIFIED`；Task117 `POSTHOC_CPU_MERGE_COMPLETE`。这是失败后事后保全的候选，不是标准 SFT completion。现有记录未证明它按 Task120 分数筛选；但 Task120 是已观察过的 in-pool DEV，不能把该候选的 28/40 当作前瞻注册或独立泛化证据。 |

三者共同 tokenizer/chat 文件 SHA256：

| 文件 | SHA256 |
|---|---|
| `added_tokens.json` | `c0284b582e14987fbd3d5a2cb2bd139084371ed9acbae488829a1c900833c680` |
| `chat_template.jinja` | `a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8` |
| `generation_config.json` | `427565fe9c01ac08f4a0baaeb536322779193d8d28ba723831b49ed5ae778587` |
| `special_tokens_map.json` | `76862e765266b85aa9459767e33cbaf13970f327a0e88d1c65846c2ddd3a1ecd` |
| `tokenizer.json` | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` |
| `tokenizer_config.json` | `443bfa629eb16387a12edbf92a76f6a6f10b2af3b53d87ba1550adfcf45f7fa0` |

## M3 摘要算法复核

Task122 冻结 M3 SHA 来自 Task86 M3 preflight 文件（原始文件 SHA256 `65af6cd5b546c374f784e16ea611110cb5dd27d50900f8d5f2f73292ba8db3d7`）。其模型树身份按冻结的 Task86 `task86_merged_tree_inventory()` 计算：对排序后的文件生成 `relative_path<TAB>size_bytes<TAB>file_sha256<NEWLINE>` 字节流，再对完整字节流做 SHA256。算法源码 `task86_grpo_preflight.py` SHA256 为 `b950f79feed56c1a9704a192d9f0a8f01aff3754e1cffe8032dae5db4d5e70e9`；M3 preflight adapter SHA256 为 `3bf806123707dfa024b0fca030186ddcec835bf5b1d0f0437ee0ebeb2048125a`。

本次从当前 M3 目录重新读取 17 个文件并按该算法复算，得到冻结值 `e80c0f…`。使用 JSON inventory 序列化的诊断摘要为 `7fe01f8fe040a8d2651a5d56a8cb81a51a340f6fde17d4e999b56dcacd6cd737`；它是不同算法的摘要，不应用来替换 Task122 冻结身份。M3 preflight JSON 内另有自校验字段 `preflight_sha256=d094ef39a130f26117809ee5eceefe9803ca30626b165749b0ba7a27f6ff9801`；该字段不是 preflight 文件原始 SHA，二者含义不同。

M0/M2 现场树按各自 Task83 receipt / Task117 merge receipt 绑定的算法核验，均与 Task122 冻结值匹配。未来加载前仍需按各自来源合同再次校验；本 Task151 是一次只读快照，不能替代启动前门禁。

## 环境凭据

- index135 / Task140：`TASK140_PRIMARY_ENV_QUALIFIED`；Task140 结果文件 SHA `b4b60b31d3b7b2ef952017cd6c467aa9e91034c8af41f874bede6e60e8cb1822`；Pristine 0、Reference 1、Reference 前状态及两次 Reset 一致；环境镜像与源树身份见 preliminary protocol JSON。
- index136 / Task142：`TASK142_PRIMARY_ENV_QUALIFIED`；Task142 结果文件 SHA `2e66c7e1350d2fd61b1e688d78b2c852ace2feaa8ca8e0f1bceb7538d02253b5`；summary SHA `cbfc0befd622b59e0eac4eddad4614809d40362037d6b24a8c9fc470e1d5d4c4`；Pristine 0、Reference 1、两次 Reset 一致；保留 Task142 专属 UID/GID 合同。

两环境凭据仅证明环境资格，不包含模型运行成绩。三模型均未加载；模型加载授权仍为 false。
