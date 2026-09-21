# Task16 presentation-quality real trajectory audit

## 结论

- 状态：FOUND_TIER3_READABILITY_FALLBACK_TOKEN_SLICE_LIMITED
- 这是 Task16 hierarchical arm 的真实历史轨迹，只读取既有服务器证据，没有新实验。
- Tier 1 HARD gate：160 条全量扫描，0 条通过。
- Tier 2：160 条全量扫描，0 条通过。
- Tier 3：160 条全量扫描，5 条通过；按固定顺序选第一条，即扫描位置 5。
- 选中：seed 17 / optimizer update 1 / task_000000_c29fe900 / rollout 8be525b90ed443abb0f9dc7244d38d15。
- **不能直接替换 PPT 中完整的 Episode → Turn → Token 案例页。** 这条轨迹符合预声明的 Tier 3 fallback，但历史 RLSD token slice 只保留了 parser-invalid 的 Turn 0，未保留 valid-command turn 的 token slice。

这不是统计效果证据，也不支持 Hierarchical 优于 Hindsight 或 GRPO 的结论。

## 选择规则与前置拒绝

固定顺序为：

1. seed 17，再 seed 41；
2. optimizer update 1 到 5；
3. Task16 冻结任务顺序：8f0f80f8、c29fe900、23614fef、4f4cab71；
4. 每个 task 内 local rollout 0 到 3。

选中前 4 条的机械拒绝原因：

| 位置 | task | rollout | 拒绝原因 |
| ---: | --- | --- | --- |
| 1 | task_000000_8f0f80f8 | d14f2493ff5e4b92b65d5f80171083ce | valid command < 3；executed command < 3；parser-invalid > 1；commands not distinct |
| 2 | task_000000_8f0f80f8 | f7d2bfc20da84a508129f024a6400646 | valid command < 3；executed command < 3；parser-invalid > 1；commands not distinct；no informative observation；no critic score variation；no turn advantage variation |
| 3 | task_000000_8f0f80f8 | 85c6b93c51f14730849a7d3e369b6c18 | valid command < 3；executed command < 3；parser-invalid > 1；commands not distinct；no informative observation；no critic score variation；no turn advantage variation |
| 4 | task_000000_8f0f80f8 | 67e48e652c8a4b09a9e041eadbc18b91 | valid command < 3；executed command < 3；parser-invalid > 1；commands not distinct |

## Task

中文概括：在 /home/user/tools 下创建固定内容的 shell script、配置文件和 validation report，并保持规定权限；任务不依赖 root、网络或外部服务。

历史 base-model screening：3/8。

Teacher-only guideline：

> Under /home/user/tools, create run_script.sh with the exact required success-message shell content, config.conf with the exact [config] key/value, and validation_report.txt with the prescribed expected-versus-actual report. Keep stated permissions and use only local unprivileged filesystem operations.

完整 instruction、truth、guideline 原文保存在同目录的 machine-readable evidence JSON 中。

## Real trajectory

历史 provenance 中 environment_action_text 字段为 null，因此“命令确实执行”只在保守意义上根据保留 observation 中的 Command executed successfully 和 exit_code 重建；没有把缺失字段补写成原始字段。

### Turn 1 — Think-only

Parser class：parser_invalid。没有执行命令。

Observation：

~~~text
Could not parse a single <command>...</command> or <action>done</action>. Please respond with exactly one of those.
~~~

### Turn 2 — Modify

Parser class：valid_command。由保留 observation 推断 exit_code=0。

真实 command：

~~~bash
mkdir -p /home/user/tools && chmod 755 /home/user/tools && echo '#!/bin/bash
echo "Hello from the script!"' > /home/user/tools/script.sh && echo 'config_key=example_value' > /home/user/tools/config.txt && echo 'Validation Report:\n- script.sh contains: Hello from the script!\n- config.txt contains: config_key=example_value' > /home/user/tools/validate.txt
~~~

Observation：

~~~text
Command executed successfully. Output:

(exit_code=0)
~~~

### Turn 3 — Think-only

Parser class：parser_invalid。没有执行命令。

Observation：

~~~text
Could not parse a single <command>...</command> or <action>done</action>. Please respond with exactly one of those.
~~~

### Turn 4 — Verify

Parser class：valid_command。由保留 observation 推断 exit_code=0。

真实 command：

~~~bash
cat /home/user/tools/script.sh /home/user/tools/config.txt > /home/user/tools/validate.txt && echo 'Validation complete. Files created and contents verified.' >> /home/user/tools/validate.txt
~~~

Observation：

~~~text
Command executed successfully. Output:

(exit_code=0)
~~~

摘要：

- terminal reward：1.0
- A_episode：0.4999989867210388
- turn count：4
- valid command count：2
- inferred executed command count：2
- parser-invalid count：2
- 两个 command 不同，且 observation informative

## Hindsight turn credit

使用 Task16 frozen formula：

~~~text
z_turn = clip((score - mean(score)) / (population_std(score) + 1e-6), -1, 1)
A_turn = A_episode × (1 + 0.5 × z_turn)
~~~

provenance 的 per-turn critic_score / turn_advantage 字段为 null；以下数值从同一条记录的 metadata critic_scores 按 frozen formula 重算，并明确标记为 RECOMPUTED_FROM_FROZEN_FORMULA。

| Turn | critic score | z_turn | A_episode | A_turn | label |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | -1.0 | -0.577349602524 | 0.499998986721 | 0.250970678924 | lower turn credit |
| 2 | 0.5 | 0.577349602524 | 0.499998986721 | 0.717898756044 | higher turn credit |
| 3 | -1.0 | -0.577349602524 | 0.499998986721 | 0.250970678924 | lower turn credit |
| 4 | 0.7 | 1.000000000000 | 0.499998986721 | 0.749998480082 | higher turn credit |

critic_valid=true，fallback=null；teacher target IDs 与 student response IDs 完全相等，长度均为 776。

## RLSD token evidence

原始文件：

/mnt/data/ywj/task16_hierarchical_gate_v1/runs/hierarchical/seed_17/metrics/terminal_rlsd_evidence/terminal_rlsd_evidence_step_1_rank_1_local_0.json

重要边界：

- 该文件完整保留的是 Turn 0 action span 的 64-token slice。
- Turn 0 是 parser-invalid 的 think-only turn，不是 valid command turn。
- 因此这里可以证明同一历史轨迹中存在真实的非恒等 token refinement，但不能把它包装成 valid-command-turn 的干净 PPT 案例。
- token text 未保留；不根据 token ID 猜 token 字符串。
- 以下三行是机械挑出的示例：multiplier 约等于 1、大于 1、小于 1。完整 64 行在 JSON evidence 中。

| seq col | turn-local pos | token id | delta | clipped weight | effective multiplier | recomputed A_token |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 3 | 0 | 151667 | 0 | 1 | 1 | 0.250970679 |
| 8 | 5 | 8388 | 0.0704574585 | 1.07299888 | 1.03649944 | 0.260124 |
| 11 | 8 | 8388 | -5.07054138 | 0.8 | 0.9 | 0.225873611 |

这些 token 数值来自真实 RLSD evidence；A_token 是把该文件的 clipped weight 按 frozen transform、用 Turn 0 重算的展示值。原始 artifact_raw_A / artifact_A_hat 也完整保存在 JSON 中，没有被覆盖。

## Teacher / student distinction

Student saw：

- task instruction；
- previous actions；
- environment observations。

Teacher saw：

- 同一条 student trajectory/history；
- frozen privileged guideline。

Teacher 没有生成 replacement trajectory，而是对 exact student-generated target tokens 打分。

- response IDs 长度：776
- teacher target IDs 长度：776
- alignment：PASS
- sign source：A_turn
- teacher detached：true

## 科学边界

This is a real historical Task16 training trajectory selected by a predeclared readability/mechanism gate for presentation purposes.

它只能用于 mechanism visualization，不能用于 efficacy claim。若要直接替换现有 PPT 的 nginx 教学示例，仍需要一条保留了 valid-command turn token evidence 的历史 artifact；本任务不授权新 rollout。

## 核心 hashes

| Artifact | SHA256 |
| --- | --- |
| task.json | 68c5a76939cd100c866200840bf666122fbbc01e402ea7044cfe1d01556be842 |
| container.def | 2a8429a63392ebf442afb185cd0c1735c3a7111dad83aeb2b12e3e209f5f5897 |
| container.sif | 7f5f54f5f94d9a0ec4ef62119af1987ea78800cb504d507e061a81ee1bb5c1cd |
| solve.sh | 46cb09db9bf99c26e4b37aeba1ebf67f79ef8fbf1502d5dd1cedb00855c96c4d |
| summary.json | 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a |
| provenance.jsonl | dd007414b1da072dfe0b1ae9b5bd0ad54b92b93c04b031b735879362e2d2ff89 |
| RLSD evidence | 8b5b0969a8800378c1c2ebc29c1819a192bad4e60a653fd9fefb445c7d1e9623 |
| resolved config | abe4e82bff330d892d31fb5a49be701b049c7324d5ddca94d55ca5f9bd00cf4d |

完整 machine-readable evidence：

docs/presentation/evidence/task16_presentation_quality_trajectory.json
