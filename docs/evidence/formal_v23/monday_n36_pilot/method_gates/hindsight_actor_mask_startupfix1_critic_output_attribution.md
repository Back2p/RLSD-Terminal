# Read-only attribution: HINDSIGHT critic JSON fallbacks

Date: 2026-09-27  
Protocol: `docs/146_HINDSIGHT_CRITIC_VALIDITY_AND_BUDGET_RECOVERY.md`  
Authoritative `main` before this report: `2494689e4fe096bec5f9e051de6dc875d8ce9ac5`

## Decision

Attempt `hindsight_actor_mask_startupfix1_dev4_20260926` remains `HINDSIGHT_METHOD_GATE_NOT_CERTIFIED`. The observed pattern makes the 128-token output cap a strong hypothesis, but the persisted evidence does **not** confirm output truncation: the raw critic responses, generated-token counts, finish reasons, and per-request `max_tokens` were not durably recorded. Classification for the 15 invalid responses is therefore `UNKNOWN_FROM_PERSISTED_EVIDENCE`.

No critic-budget change, model-free budget preflight, or fresh retry was started. The existing conditional retry is not triggered until truncation/insufficient serialization capacity is supported under the protocol.

## Evidence and integrity

The server-side attempt result identifies 16 completed fresh rollouts, 16 critic calls in five batches, 1 valid critic trajectory, 15 JSON-parse fallbacks, one optimizer update, zero teacher forwards, and no CUDA OOM.

Recomputed SHA256 values on the server match the already committed attempt result:

- Training log: `01fc0466d192918713d9d662f8308b5589d3d2b00bc272e65085b84af7595954`
- Accounting ledger: `45b2eb5e6df605c6774cc917d39c27e9b73de8f687b951258c4e0de21c590e4e`
- Provenance ledger: `f17f33a37cae156d703fcbcc5016850c1dbc76eed5ca6209ad3cfaaddbbd24a5`
- Frozen attempt config: `f4fa9fa76e06abcd8cbeec053b59dfd5dd6f308f185ec2014748990ace1ea00d`
- Worker source used by the attempt: `4abaae2631e0fc29256330fdb776c8662f740e454f8b9fd3491353e01b24b855`

## Read-only findings

The persisted provenance contains 16 trajectory records. Turn-count distribution was: 3 turns: 1; 5 turns: 1; 6 turns: 3; 7 turns: 1; 8 turns: 10. The sole valid response was the 3-turn trajectory. All 15 invalid responses were in 5–8-turn trajectories:

| Turn count | Responses | Invalid/fallback | Effective request cap from the executed code |
|---:|---:|---:|---:|
| 3 | 1 | 0 | 96 |
| 5 | 1 | 1 | 128 |
| 6 | 3 | 3 | 128 |
| 7 | 1 | 1 | 128 |
| 8 | 10 | 10 | 128 |

The executed worker code sets `critic_cfg.generator.sampling_params.max_generate_length = 128` and requests `max_tokens = max(32, min(128, turn_count * 32))`. The persisted parse exceptions comprise 6 “Unterminated string” and 9 “Expecting ',' delimiter” errors; the reported parser character offsets range from 300 to 337. These offsets are parse locations, not generated-token counts or proof of where generation stopped.

The run's durable provenance records `critic_valid`, `critic_fallback_reason`, `critic_scores`, batch ID, and call counts, but not `critic_raw`, generated-token count, finish reason, or request budget. The worker source briefly assigns the raw string to `row["critic_raw"]`; its provenance serializer omits that field. The accounting ledger stores batch/request events and counts, not response text or finish metadata. The inspected Ray session logs also did not provide those missing per-response fields.

## Interpretation and next gate

The concentration of all failures at the 128-token cap, together with the JSON-decode errors, is consistent with a serialization-budget problem. It is not enough to distinguish truncation from malformed guided-decoding output, because the persisted raw strings and stop metadata are absent. Do not call this a confirmed truncation diagnosis and do not infer a critic-quality or method-effectiveness result.

The next permitted step is to recover the original per-response evidence from an existing durable source, if one exists. If it does not, this attempt cannot be retrospectively classified as truncated. Under the current conditional authorization, do not change the critic budget or spend another model attempt without an evidence-backed trigger / explicit protocol resolution. HINDSIGHT_RLSD and seed17 training remain blocked by the uncertified HINDSIGHT gate.
