# Task117 v11 gate-fix GPU training closeout

Status: **TRAINING_FAILED / ONE_SHOT_CONSUMED**  
Execution source: `b3b1c8c5b9afab6204fe7ffa10879eb0cf02bbf5`  
Run ID: `task117-rebuild-c-v11-seed17-five-updates`  
Resolved config SHA256: `a60194e56d3ec85909faadb772d3026c03e712f295b9770dd6b11ca4285dd85f`  
Manifest SHA256: `94d1bf0f1d8c48fc4e173ef6c1d26f71cc5f571559ba213360d590c1bc0a0f8b`

## Outcome

The exact pinned launcher was invoked once after the fresh server preclaim passed and the atomic claim was persisted. The run exited with code `1`. The claim remains consumed; no retry, resume, or second launch was performed.

- Model: reconstructed `/dev/shm/rlsd_task117_rebuild`; vLLM, Policy, Reference, Critic, and Reward initialization completed.
- Terminal rollouts: **16/16**; verifier rewards: **11×1, 5×0** (`avg_raw_reward=0.6875`).
- Critic: **16/16 VALID**, all `stop_reason=stop`, **0 fallbacks**; **103** numeric turn-credit records. Hindsight diagnostics: invalid ratio 0, quality gate PASS, nontrivial turn variation true, 26 turns had nonzero Turn Advantage, and 26.512% of action-token positions had Turn Advantage different from the Episode Advantage. This is a pre-update credit signal, not a model improvement.
- Teacher: the chunked no-grad Teacher call returned before the four rank-local Actor position receipts were written (5, 5, 8, 8 valid turns by rank). Exact real/dummy forward counters were not durably emitted before failure; the physical call count is therefore **NOT_VERIFIED**.
- RLSD: the production turnwise Actor objective was reached for the first Student chunk with matched Teacher/Student targets. Its effective weight metrics were not persisted. The run failed before the chunk backward callback; do not treat this as a successful RLSD update.
- Optimizer: **0/5**; progress remained at the first training batch (0/8 local Actor epoch batches). No backward completed, checkpoint, or HF export was produced. DEV40: **NOT_RUN / NOT_AUTHORIZED**.
- Resources: run-specific processes exited; all eight GPUs reported 0 MiB used at closeout. No run-owned process remained.

## First fatal error

In `scripts/turn_credit_pilot_train.py::_task86_student_chunked_backward`, at the entropy-mask operation (execution checkout line 926):

```
RuntimeError: The size of tensor a (1047) must match the size of tensor b (1447) at non-singleton dimension 1
```

The four rank-local chunk receipts record objective-phase failures: ranks 0–1 had 1047 vs 1447; ranks 2–3 had 1003 vs 1136. The mismatch occurred before `backward_fn(chunk_loss)`; thus no gradient or optimizer step was completed.

A secondary inference-engine teardown `AttributeError: Worker has no _model_update_group` and a Ray actor segmentation fault were recorded during teardown after the rollout stage. The completed rollout, conversion, and verifier evidence remain intact; these are not substituted for the Student chunk failure above.

## Server evidence

Server run root:  
`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/run/gatefix`

Metrics root:  
`/mnt/data/ywj/task117-rebuild-c-v11-seed17-five-updates/run/metrics`

Key evidence (SHA256):

| Artifact | SHA256 |
|---|---|
| `run/gatefix/ONE_SHOT_CLAIM.json` | `817f9129f351cd995c2392985540b903dd27017eb1a2748c685e348eae3b4c73` |
| `run/gatefix/TASK117_V11_GPU_TRAINING.log` | `4001ebc0bb269dbbf36ad870d5cc946c239051ddd0bdaf7f677177734f71cda2` |
| `run/gatefix/TRAINER_EXIT_CODE` | `4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865` |
| `run/metrics/critic_events.jsonl` | `a2d468334948f64190c4202c6612e85db4caf67a5a36dc07f053909352f40e57` |
| `run/metrics/critic_response_diagnostics.jsonl` | `31bef29bd735c214a2e6cef313650c3abc196270fd4eb87402e0dbd5cc392eb9` |
| `run/metrics/turn_credit_diagnostics.jsonl` | `75df01763eb455be04a3f13286150b6354da3c214d8891b981432e0b875f0b46` |
| `run/metrics/provenance.jsonl` | `9bb8749e728e66feff2fe10ef0c34dc264606af10515953bd22bb248dc3002f4` |

Four actor-position receipts and four student-chunk failure receipts are retained at `run/metrics/terminal_rlsd_evidence/{actor_turn_positions,student_chunk_memory}/`. Raw reward files and Terminal journals remain under `run/gatefix/runtime/update_01/`.

This closeout records the failed run only. It does not authorize a new run, a code fix-and-rerun, or DEV40.
