# Task85 preflight — model-free startup review

**Disposition: PREPARATION ONLY / GPU DIAGNOSTIC NOT AUTHORIZED.**

This report checks the five suggested startup-preparation items without
starting a model, generation, rollout, optimizer, evaluation, or GPU workload.
The only model-adjacent operation was local-only Qwen3 tokenizer loading with
CUDA hidden and offline flags. No files on the server were changed.

## Evidence summary

| Gate | Result | Evidence / limitation |
|---|---|---|
| GitHub collaboration | PASS | GitHub API read branch `codex/task84-r2a-review-20261017` at `0fc6acaa0bbcd659696102bfc952789320bee55d`; Task84-R2a closeout and 64/64 recorded CPU test result were readable. |
| Real Qwen3 tokenizer, synthetic offset mapping | PARTIAL PASS | The server tokenizer and the exact Task84-R2a `qwen3_message_char_regions` / `token_regions_from_offsets` functions were checked on a synthetic three-message exchange. See `TOKENIZER_OFFSET_PROBE.json`. No real rollout/sample IDs were supplied, so production G1 remains UNKNOWN. |
| Task83 V2 provenance | PARTIAL PASS | Task83 bundle records SkyRL commit `fc591709e31e215c0147db748cb03208bb1c9e8b`, run-plan SHA `a963cada0ddd09f28162b8208bb06af3253b85b1943e0105afd089bb448d12de`, and resolved-config canonical SHA `c5dcd6c813073c848108ec7cf501b31bc6611a8daefa01fa2f81382ae3db8b26`. Worker and PPO utility import attestations match their expected hashes. The Task84-R2a candidate itself is not installed on the server; it must not be described as the current runtime. |
| Runtime/config assembly for Task85 | BLOCKED pending review | Task83 uses a frozen source root plus task-specific overlays/container environment. The host project's linked Python is 3.10.12, while Task83's reviewed execution record describes Python 3.12.14. A complete Task85 composed-runtime inventory and hash binding has not been sealed. |
| Current resource snapshot | OBSERVED, not reserved | At `2026-10-17T08:24:21Z`, eight RTX 4090s reported 0 MiB; GPUs 0–6 showed 0%, GPU 7 showed 2%; no CUDA compute-app rows were reported. Available RAM was 528,342,265,856 bytes; `/mnt/data/ywj` had 929,280,647,168 bytes free. This is a point-in-time observation, not exclusive-use permission or a reservation. |
| Task85 one-shot boundary | NOT CREATED | The expected Task85 preflight/run roots were absent. No claim, `RUN_STARTED`, authorization, or Task85 runner exists as a result of this task. |

## Tokenizer/offset check

The probe used the already-present Qwen3-8B tokenizer files with
`local_files_only=True`, `trust_remote_code=False`, `use_fast=True`, offline
mode, `PYTHONDONTWRITEBYTECODE=1`, and an empty `CUDA_VISIBLE_DEVICES`.
AutoTokenizer resolved to `Qwen2TokenizerFast` (the tokenizer class used by
this Qwen3 model family). The pinned `qwen3_thinking` template literal was
read from the Task83 V2 source snapshot; its SHA256 was
`8b28229302df432981c661d4bd1651256ad76fe3f678c495de354684d75319ed`.

For the synthetic assistant → observation → assistant messages:

- candidate template mirror equaled `apply_chat_template(..., tokenize=False)`;
- direct template token IDs equaled encoding of the rendered template;
- 23 offsets were returned, with zero zero-length offsets and zero unmapped or
  ambiguous tokens;
- the independent mapper found 6 action-region tokens;
- the template assistant mask selected 6 tokens, all within independent action
  regions (0 outside).

This is a **synthetic mapping pass only**. It does not test a real task prompt,
environment-produced observations, multi-turn sampled response IDs, generation
prompt boundaries, truncation, or equality between sampler IDs and a real
training batch. The actual rollout identity part of G1 remains UNKNOWN.

Tokenizer file hashes observed on the server:

| File | SHA256 |
|---|---|
| `tokenizer.json` | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` |
| `tokenizer_config.json` | `d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101` |
| `config.json` | `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30` |
| Task83 V2 `generators/utils.py` | `5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3` |

## Source and configuration identity

Task83 V2's sealed bundle points to the source root
`task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train` and records
`skyrl_commit=fc591709e31e215c0147db748cb03208bb1c9e8b`. Its run-time source
attestations report actual/expected `workers/worker.py` SHA256
`98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4`; the
selected PPO utility SHA256 is
`81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df`. The
Task84 reference manifest matches 13 of its 14 listed file entries against
that server source snapshot; the duplicate path
`workers/fsdp_worker.py` is absent there (the nested `workers/fsdp/fsdp_worker.py`
is present). The actually attested worker/PPO import files match. This
path-set discrepancy must be reconciled when sealing the composed Task85
source, rather than silently treated as byte-identical.

Task84-R2a GitHub commit `0fc6acaa…` contains the accepted diagnostic
candidate, but the inspected Task83 runtime source tree is the pre-instrumented
Task83 V2 snapshot and does not contain the R2a helper. There is no evidence in
the inspected source/import attestations that the R2a candidate is installed
or import-attested in a runtime. A future Task85 bundle must bind the Task83
base, its task-specific overlays, runtime image/environment, and R2a candidate
files as one exact composed source inventory.

Task83's resolved config hash is a useful frozen reference, not a Task85
authorization. Its reviewed key settings were: Qwen3-8B merged-SFT
initialization; seed 17; H8; 4 tasks × 4 rollouts/update; 5 outer updates in
Task83; max 4096 new tokens/turn and 36,608 prompt tokens; temperature 0.7,
top-p 0.95; vLLM TP=4, policy SP=2; policy LR `1e-6`; KL coefficient
`0.001`; token-mean reduction; gradient checkpointing; microbatch 1. The
candidate Task85 diagnostic budget differs only in work volume: B0=16 fresh
rollouts, exactly one update on B0, then B1=16 fresh rollouts and stop. Exact
B0/B1 task IDs and their manifests have **not** been frozen here.

As a timing comparator only, the Task83 V2 record reports 5 updates, 80
rollouts, 490 generation requests, and 52:09 wall time. Task85 is 32 bounded
rollouts plus one update; this older full-run duration is not a reliable
Task85 runtime prediction.

## Resource assessment

The server snapshot had eight visible 4090 devices and no reported CUDA
compute-app process. There was one long-lived account-owned Python process
without an NVIDIA compute-app entry; its purpose was not investigated. Docker
or container ownership was not inspected, and no exclusive-use reservation was
verified. Recheck and owner confirmation are required immediately before any
future authorization.

The 929,280,647,168 bytes free is below a 1,000,000,000,000-byte floor by
70,719,352,832 bytes, if that historical floor is adopted for Task85. No
Task85-specific disk threshold or worst-case diagnostic-log byte estimate was
present in the reviewed handoff, so the storage gate cannot be marked PASS.
No cleanup was attempted. Task83's five-update final export was recorded as
32,778,912,366 bytes; it is a historical comparator, not a measured Task85
peak. GPU peak and host-RAM peak for Task85 remain UNKNOWN. The helper's
bounded generation allowance is at most 1,048,576 new tokens across 32
trajectories, but that does not by itself bound all JSON log, temporary, or
export bytes.

## Closeout

No Task85 execution directory, run root, claim, authorization, or model
activity was created. Model calls, generation/rollouts, optimizer updates,
critic calls, teacher forwards, endpoint evaluations: **all zero**. The next
review decision is whether to resolve the source/runtime assembly, freeze the
two 4-task batch manifests, and set a numeric storage budget before any
separate GPU authorization is considered.
