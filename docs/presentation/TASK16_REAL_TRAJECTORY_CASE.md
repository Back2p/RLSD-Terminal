# Task16 真实 Hierarchical-Credit 轨迹案例

> 历史只读取证；不是新实验、不是统计结论。原始 provenance、RLSD evidence、task/container/config 哈希见文末。

## 结论摘要

- 选中：hierarchical / seed 17 / optimizer update 3 / task_000000_23614fef / rollout 2d1b01a9ba29498eaed6b97f3f57f9b6。
- 4 个真实 turn；terminal reward=1.0；trajectory advantage=0.4999989867210388；critic_valid=true，fallback 为 0。
- critic scores=[-1.0, -1.0, 1.0, -1.0]，因此重算得到不同的 A_turn。
- student response token IDs 与 teacher target response IDs 935/935 完全一致。
- RLSD evidence 是 Turn 0 action span 中 sequence columns 3..66 的 64-token 片段；其中 34/64 个 clipped weight 非 1，证明 token refinement 非恒等。
- 该轨迹的 termination_reason=length；不要把 reward=1 解读成“最后一个显示的 mkdir 单独证明了完整任务因果成功”。

## 1. 任务 instruction（原文）

~~~text
Organize the Markdown notes under the directory `/home/user/docs` into a structured file system with a deterministic index file. The index file should list the titles and file paths of all Markdown notes in a flat structure, without any nested directories. All Markdown files must be named using a standardized naming convention that reflects their content and ensures uniqueness. The index file should be a plain text file with one line per note, containing the file path and the first line of the Markdown content (which is assumed to be the title). Only regular files and directories should be used, and no root access, network connectivity, or ownership checks should be required for the task. The notes should be placed in specific subdirectories under `/home/user/docs` to maintain a logical hierarchy without requiring additional configuration or checks. The index file should be named `index.md` and should be placed in the root of the `/home/user/docs` directory. The structure of the directory should include the following:

- `/home/user/docs/notes/`
  - `/home/user/docs/notes/animals/`
    - `/home/user/docs/notes/animals/dogs.md`
    - `/home/user/docs/notes/animals/cats.md`
  - `/home/user/docs/notes/scientific/`
    - `/home/user/docs/notes/scientific/physics.md`
    - `/home/user/docs/notes/scientific/chemistry.md`
  - `/home/user/docs/notes/culture/`
    - `/home/user/docs/notes/culture/music.md`
    - `/home/user/docs/notes/culture/art.md`

Each Markdown file should contain a title as the first line, followed by the note content. The index file should list each Markdown file in the format: `<file_path> <title>`. The index file should be readable and writable by the user without requiring any special permissions.

For example, the file `/home/user/docs/notes/animals/dogs.md` should contain the following content:
```
Dogs
This is a note about dogs.
```

The corresponding line in the index file should be:
```
/home/user/docs/notes/animals/dogs.md Dogs
```

Ensure that all directories and files have the appropriate read and write permissions for the user, and that the structure is deterministic so that the index file can be regenerated consistently.
~~~

## 2. 教师 guideline（teacher-only，不对 student 可见）

- 来源：docs/evidence/task16/task16_teacher_guidelines.json
- SHA256：d67b289865572270abbf82b1f7ea0367f6155967cb6eef779ad2eb6c73dd5241
- teacher_only=true；其推导只使用 task truth/reference identity，不使用 student rollout、reward 或 successful trace。

~~~text
Build the deterministic /home/user/docs tree with notes/animals, notes/scientific, notes/culture, the six named Markdown files and exact titles/content. Write /home/user/docs/index.md with one path-and-title line per note in required order; use ordinary user-readable files and no network or root access.
~~~

## 3. 真实多轮 action / observation

### Turn 1（turn_index=0）

- action span：[3, 260)；observation span：[260, 296)
- action SHA256：8a54b1c01d581d9cd25596a727486e7df0b8ea7ea284ad7525d93ee3a804fd39
- observation SHA256：33311774483f3b09b5f3e1f290222d2a45d6d59cbe6e57c2a8417b96133493cb

Action（verbatim）:

~~~text
<think>
Okay, let's tackle this problem step by step. The user wants to organize their Markdown notes into a specific directory structure with an index file. First, I need to understand exactly what's required.

The main points are:

1. Create a structured file system under /home/user/docs with specific directories: notes/animals, notes/scientific, notes/culture. Each of these will have subdirectories and Markdown files.
2. All Markdown files must have a standardized naming convention that reflects their content and ensures uniqueness. The example given has files like dogs.md, cats.md, etc. So maybe the naming is based on the title, but how to ensure uniqueness? Maybe the title is used as the filename without spaces or special characters.
3. The index file, index.md, should list each Markdown file's path and title. The index should be in the root of /home/user/docs.
4. Each Markdown file's first line is the title. The index line should be <file_path> <title>.
5. Directories and files need appropriate permissions, but since the user is the owner, default permissions should suffice unless specified otherwise.

First, I need to create the directory structure. The structure is predefined, so I can create the directories using mkdir.
~~~

Observation（verbatim）:

~~~text
Could not parse a single <command>...</command> or <action>done</action>. Please respond with exactly one of those.
~~~

### Turn 2（turn_index=1）

- action span：[296, 553)；observation span：[553, 589)
- action SHA256：142a59872c3e90a0d2b7c49b68e6d378ba48cdb919539e81302a7d3aa3cd9fc5
- observation SHA256：33311774483f3b09b5f3e1f290222d2a45d6d59cbe6e57c2a8417b96133493cb

Action（verbatim）:

~~~text
<think>
Okay, let me think through this again. The user wants me to organize their Markdown notes into a specific directory structure with an index file. The first step is to create the necessary directories. The structure given is:

/home/user/docs/notes/
  /home/user/docs/notes/animals/
    dogs.md
    cats.md
  /home/user/docs/notes/scientific/
    physics.md
    chemistry.md
  /home/user/docs/notes/culture/
    music.md
    art.md

So I need to create these directories. The main directories are notes, animals, scientific, culture, etc. But wait, the example shows that the files are placed in subdirectories under notes. So the first command should be to create the notes directory and its subdirectories.

But the user mentioned that all Markdown files must be named with a standardized convention. The example files are dogs.md, cats.md, etc. So maybe the filenames are based on the title, but the problem says the index file should list the file path and title. So the filenames are already determined, and the task is to place them in the correct directories.

Wait, the user says the notes should be placed in specific subdirectories under /home/user/docs. So the structure
~~~

Observation（verbatim）:

~~~text
Could not parse a single <command>...</command> or <action>done</action>. Please respond with exactly one of those.
~~~

### Turn 3（turn_index=2）

- action span：[589, 624)；observation span：[624, 645)
- action SHA256：84eac566160b4457ab66b298d235d67d80406503a62015c15db999aa4737dbc2
- observation SHA256：c24e1a41ccd19dd28bbcda89fb0bff1d59efd3a27123a259888d5c496cc24b4d

Action（verbatim）:

~~~text
<think>
</think>

<command>mkdir -p /home/user/docs/notes/animals /home/user/docs/notes/scientific /home/user/docs/notes/culture</command>
~~~

Observation（verbatim）:

~~~text
Command executed successfully. Output:

(exit_code=0)
~~~

### Turn 4（turn_index=3）

- action span：[645, 902)；observation span：[902, 935)
- action SHA256：0ba4ed03195e2d115a383a451da40c325954795e6c3420d74a5c01173a6658c8
- observation SHA256：33311774483f3b09b5f3e1f290222d2a45d6d59cbe6e57c2a8417b96133493cb

Action（verbatim）:

~~~text
<think>
Okay, the first step was to create the necessary directories. The user's structure requires the notes directory with subdirectories for animals, scientific, and culture. The mkdir -p command was used to create those paths, and it succeeded. Now, the next step is to create the Markdown files in each of these directories.

Looking at the example, each subdirectory has two files. For instance, animals has dogs.md and cats.md. The filenames are straightforward, but the user mentioned that the naming convention should reflect the content and ensure uniqueness. Since the example uses simple names, I'll follow that pattern.

So, I need to create the files in each subdirectory. Let's list them:

- /home/user/docs/notes/animals/dogs.md
- /home/user/docs/notes/animals/cats.md
- /home/user/docs/notes/scientific/physics.md
- /home/user/docs/notes/scientific/chemistry.md
- /home/user/docs/notes/culture/music.md
- /home/user/docs/notes/culture/art.md

For each of these files, the first line should be the title, followed by the note content. The example shows "Dogs" as the title for dogs.md. So I'll
~~~

Observation（verbatim）:

~~~text
Could not parse a single <command>...</command> or <action>done</action>. Please respond with exactly one of those.
~~~

## 4. Hindsight turn credit

冻结公式：z_turn = clip((score - mean(score)) / (std(score) + 1e-6), -1, 1)；A_turn = A_episode × (1 + 0.5 × z_turn)。这里使用 population standard deviation（分母为 turn 数），与实现一致。

| Turn | critic score | z_turn | A_episode | A_turn |
|---:|---:|---:|---:|---:|
| 1 | -1.0 | -0.577349602524 | 0.4999989867210388 | 0.3556618785982093 |
| 2 | -1.0 | -0.577349602524 | 0.4999989867210388 | 0.3556618785982093 |
| 3 | 1.0 | 1.000000000000 | 0.4999989867210388 | 0.7499984800815582 |
| 4 | -1.0 | -0.577349602524 | 0.4999989867210388 | 0.3556618785982093 |

说明：selected provenance 的 per-turn critic_score 与 turn_advantage 字段为 null；上表的 critic score 来自同一 record 的 metadata.critic_scores，A_turn 标记为 RECOMPUTED_FROM_FROZEN_FORMULA。

## 5. RLSD token-level evidence

- 原始 evidence：/mnt/data/ywj/task16_hierarchical_gate_v1/runs/hierarchical/seed_17/metrics/terminal_rlsd_evidence/terminal_rlsd_evidence_step_3_rank_2_local_0.json
- SHA256：e75ac2c8836b36b5ad05e4fef7848738bf0a596bdccf03eb071e3f9dc36e77b2
- sign_source=A_turn；teacher detached；teacher target IDs 与 student IDs 相等。
- 该文件记录的是 Turn 0 action span 内的 64-token slice，不代表整条轨迹的全部 token。
- TOKEN_TEXT_ALIGNMENT_NOT_RETAINED：以下 token 以 token ID/sequence position 展示，不把 token ID 猜译成文字。

| seq col | turn-local pos | token id | delta=teacher-student | raw weight | clipped weight | multiplier | A_token |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 | 9 | 3019 | 0.306274414062 | 1.358355045 | 1.200000048 | 1.100000024 | 0.391228074938 |
| 21 | 18 | 862 | -0.423316955566 | 0.654871047 | 0.800000012 | 0.900000006 | 0.320095692858 |
| 10 | 7 | 419 | 0.000011444092 | 1.000011444 | 1.000011444 | 1.000005722 | 0.355663913712 |

上表的 multiplier 与 A_token 是依据 frozen transform 从原始 clipped_weight/A_turn 重算；原始 64-token arrays 完整保存在 accompanying JSON。

## 6. 可复核 provenance

| Artifact | SHA256 |
|---|---|
| task_json (/mnt/data/ywj/task16_hierarchical_gate_v1/generation/recovery_extension_v1/task_000000_23614fef/task.json) | 0404ad921a41202ecdd11750dadb36782ceb25db0389180f478cddfd6e5b642f |
| container_def (/mnt/data/ywj/task16_hierarchical_gate_v1/generation/recovery_extension_v1/task_000000_23614fef/container.def) | 059b4e682ba9fcc4d86c2ca8a45e54074de4cd8da5b801615fd93bf6abee233b |
| container_sif (/mnt/data/ywj/task16_hierarchical_gate_v1/generation/recovery_extension_v1/task_000000_23614fef/container.sif) | fabca3798bd6e12111b231c283e4a7ee57bd10cd067d8aba2bccc6f0f01d09e1 |
| reference_solution (/mnt/data/ywj/task16_hierarchical_gate_v1/generation/recovery_extension_v1/task_000000_23614fef/solution/solve.sh) | e332b5fefde75dafccf74533a7efd1d78cd032a6f8dd6cb13c59becbf24f70ec |
| reference_summary (/mnt/data/ywj/task16_hierarchical_gate_v1/generation/recovery_extension_v1/task_000000_23614fef/solutions/summary.json) | 44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a |
| provenance (/mnt/data/ywj/task16_hierarchical_gate_v1/runs/hierarchical/seed_17/metrics/provenance.jsonl) | dd007414b1da072dfe0b1ae9b5bd0ad54b92b93c04b031b735879362e2d2ff89 |
| rlsd_token_evidence (/mnt/data/ywj/task16_hierarchical_gate_v1/runs/hierarchical/seed_17/metrics/terminal_rlsd_evidence/terminal_rlsd_evidence_step_3_rank_2_local_0.json) | e75ac2c8836b36b5ad05e4fef7848738bf0a596bdccf03eb071e3f9dc36e77b2 |
| resolved_runtime_config (/mnt/data/ywj/task16_hierarchical_gate_v1/runtime/configs/hierarchical_seed17.json) | abe4e82bff330d892d31fb5a49be701b049c7324d5ddca94d55ca5f9bd00cf4d |
| teacher_guidelines (docs/evidence/task16/task16_teacher_guidelines.json) | d67b289865572270abbf82b1f7ea0367f6155967cb6eef779ad2eb6c73dd5241 |
| training_schedule (docs/evidence/task16/task16_training_schedule.json) | c4b7856b221d5e336494fdf67be5fa59e6529c6ba8490023c5e7bf352c5d85cf |
| training_pool_manifest (docs/evidence/task16/task16_training_pool_manifest.json) | 746e1fde72526119651a3cea597a1d34bf89e37aadd5cf5a595b5643a268d3db |
| task15_hierarchical_preregistration (docs/33_TASK15_HIERARCHICAL_COMBINATION_PREREGISTRATION.md) | f1ddf04021894a7e78211ebeffb62c73161eeaf7421036d607a3123443186c9c |
| task16_extension_provenance (docs/evidence/task16/task16_extension_provenance.json) | ec63baab55645801038a421cc576272fe2a50ae251a25c5d055ea65ab86e4cc2 |

模型/运行时：Qwen3-8B；resolved config 为 hierarchical_seed17.json；Task16 execution-order freeze commit 为 e573f9eec1c6617124e0ed73f32de6bc1149aa1f，final evidence archive commit 为 31b46ef1a5d79f97167e5b327634adb7b2b0c979。

## 7. 边界与真实性声明

- 本文件只封存已有 Task16 产物，没有启动 Qwen、critic、teacher、optimizer 或 evaluation。
- reward、action、observation、token IDs 和原始 RLSD 数值均来自已有服务器证据；没有补写缺失的 turn-level raw fields。
- 这是一个帮助讲解 trajectory → turn → token 的真实案例，不是单条轨迹证明 Hierarchical 方法优于 GRPO/Hindsight 的统计证据。
