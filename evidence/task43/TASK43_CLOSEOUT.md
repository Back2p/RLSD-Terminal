# Task43 closeout — GRPO harness and bounded diagnostic

Status: `DIAGNOSTIC_ONLY_NO_TRAIN`

Authoritative source base: GitHub `main` at `c4071aa808081a857a6b645006bb60e68add0d0e`

Taskbook SHA256: `b26defe9c3cd5ab3337108a97203c427bda35069cd5bb53ec7b65e9e5748872b`

T0: `2026-10-09T14:53:29Z`; inherited hard deadline: `2026-10-10T03:29:20Z`.

## Outcome

Task43 repaired and qualified the bounded diagnostic harness, then completed its one authorized 16-row GRPO actor/KL diagnostic. It did **not** qualify or start formal GRPO training. This is an engineering/gradient diagnostic, not a capability result and not evidence that GRPO improved.

## Gates and execution

- Gate A: pinned-server model-free suite **23/23 passed**. CUDA remained uninitialized; `ray.init`, CUDA device-property queries, tensor allocations, generation, formal optimizer updates, critic, teacher, and evaluation counts were all zero.
- Gate B: the first no-model smoke's immediate teardown check raced with seven Task43-owned Ray workers. They exited naturally; no signals were sent. The bounded natural-exit wait was added and regression-tested. The second smoke passed the real Task36 role mapping on all eight RTX 4090 UUIDs and stopped at the vLLM `load_model` barrier before weight-load dispatch. No model weights were loaded and no generation or training occurred.
- Gate C: the fresh preflight bound the frozen input (`fde193e8…59115`), config (`4d4e2abf…b7e3a`), script, helper, argv, environment, disk, and GPU snapshot. The single `DIAGNOSTIC_CLAIM.json` was then consumed. The diagnostic completed with return code 0 in `599.637 s`; it was not retried or resumed.

## Diagnostic result

Frozen setup: Qwen3-8B; world size 4; DP=2; SP=2; accumulation=8; 8 rows per DP shard; 16 fixed rows. The diagnostic covered only the earliest frozen mixed-reward Task36 global-step-1 batch.

| Measure | Result |
|---|---:|
| Actor gradient norm | 19.8082072438 |
| β-KL gradient norm | 0.0189775436 |
| Actor/β-KL dot product | -0.0021906412 |
| Actor/β-KL cosine | -0.0058275509 |
| Combined gradient norm | 19.8081057494 |
| Opposing projection fraction | 0.00000558317 |
| Frozen KL-suppression gate | **false** |
| Diagnostic-only actor update | 1 (throwaway; no weights/checkpoint serialized or reused) |

The diagnostic also reported raw pre-clip norm `10.21650123596`, post-clip norm `1.000485105996`, max norm `1.0`, and parameter-delta L2 `0.080559507824`. The difference between the decomposed actor norm (`19.8082`) and raw pre-clip norm (`10.2165`) remains unexplained; therefore the end-to-end gradient/clipping contract remains **UNKNOWN**, not certified by finiteness.

Counters must distinguish diagnostic work from training:

- Model initializations: 2; policy logical forward rows: 32; reference logical forward rows: 16.
- Generation requests: 0; formal training optimizer updates: 0; diagnostic-only actor optimizer updates: 1.
- Critic calls: 0; teacher forwards: 0; evaluation/endpoint trajectories: 0.
- No diagnostic weights were serialized. The throwaway update is ineligible as a training initialization.

## Unresolved contracts and decision

1. **Policy/input identity:** prior Task41 evidence indicates a sampled-prompt/trainer-prompt mismatch, but original vLLM token IDs needed to prove exact token-level identity were not persisted. This diagnostic does not close the missing-token or candidate-fix contract.
2. **Gradient/clipping:** the `19.8082` versus `10.2165` norm discrepancy is still unexplained, so the contract is **UNKNOWN**.
3. **Policy-to-vLLM synchronization/fixed-token scoring:** this diagnostic did not exercise a real vLLM weight-sync and fixed-token scoring round trip; contract is **UNKNOWN**.
4. No single production defect plus complete passing contracts was established. The predefined KL-suppression condition was false, so this evidence does not support a KL=0 training change.

Formal training is therefore not authorized by Task43's own gates, independently of storage. No `TRAIN_CLAIM`, training root, or endpoint root exists for Task43.

## Storage gate

Fresh host snapshot at `2026-10-09T16:01:56Z`: `/mnt/data` free `1,110,787,747,840` bytes; required guard `1,000,000,000,000` bytes; margin `110,787,747,840` bytes.

The existing same-config Task36 U10 footprint was measured read-only:

- checkpoint directory: `98,291,747,954` bytes;
- export directory: `32,778,916,462` bytes;
- compatibility copy: `32,778,912,362` bytes.

Checkpoint plus export alone is `131,070,664,416` bytes, exceeding the available margin by `20,282,916,576` bytes. Including the compatibility copy gives `163,849,576,778` bytes, exceeding the margin by `53,061,828,938` bytes, before temporary copies, logs, or endpoint output. This is a same-config historical footprint comparison, not a claim that future output sizes are perfectly deterministic. The storage gate fails without cleanup or guard relaxation.

Final remote check: no Task43 runner/Ray process; `TRAIN_CLAIM.json`, `train/`, and `endpoint/` absent. All GPU memory was 0 MiB; one device showed 2% utilization in the snapshot. Shared Docker containers remained untouched. No process was killed or altered.

## Evidence hashes

| Artifact | SHA256 |
|---|---|
| Frozen 16-row input | `fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115` |
| Frozen config | `4d4e2abffc76f124450dbd742ee2df584d9a4699c7db056d2f17c7062edb7e3a` |
| Diagnostic script | `208637e3fa23bce201ba09316fbff855e57279185693342af8ce383adce37bfe` |
| Shared preflight helper | `4cac96dd185337bb0aa6d5de2b2d8ca97b34d8c069c16a6c9c072ab996bf569e` |
| Stage C CPU gate (23/23) | `4116465edb546b21f538985d9ae2f269a1efdc32cabdebcb840c04a53af60927` |
| Stage B smoke 002 | `c11456a0c563165d16cdfcfc96264282a23d8da7a3ff85e865b4ebf86f0d7846` |
| READY_TO_RUN | `67a8e1149095e918e05016f88a60595e885593d42054bafdc4d6a82dfa198aeb` |
| Preclaim attestation | `f55c3d174b12d1b095dd21cdc05759efe58d2883f72f2f9661e9a9a89da974e8` |
| Diagnostic claim | `0a4d601242240c0ed3bca21e9c40aaf5402c1217e8f3ec1e97d7ead9d20f85b0` |
| Gradient diagnostic | `2a42c139f8a6da83a7d8ef17791eac1ffaed7aebcaedf14aef69b54af1429f87` |
| Diagnostic COMPLETE | `c165fa598f60b43eda5925c51e9f348bdd2652d09144955b002799de69a19e4b` |
| Worker log | `eefc45b8ff3a0d883f2c9d836cb43a0654ae2c91c749404c38e390ca737b5eea` |

Remote and local SHA256 values matched for every copied JSON/log artifact. Detailed evidence and diagnostic source are retained alongside this closeout under `evidence/task43/`.

## Final disposition

Close Task43 as **diagnostic delivered; formal training blocked**. Preserve the consumed diagnostic claim and all prior Task40–42 evidence. Do not resume, retry, reuse the diagnostic update, change KL/LR, or infer an endpoint score. Any future training requires a new task authorization after the input/gradient/sync contracts and full storage peak are independently closed.
