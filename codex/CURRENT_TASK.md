# CURRENT TASK — Continue Frozen Formal v2.3 H8 Screening

## Status

Source-resolution repair has passed and screening has resumed.

Verified evidence commit:

`7d26704a113c307c21ca3993b224b56aa25c44be`

Current scientific counters after the first successful rank35/slot1 call:

- canonical_valid_outcomes = 273 / 768
- target_model_call_attempts = 274
- infrastructure_failed_attempts = 1
- infrastructure_retries = 1
- optimizer_updates = 0
- critic_calls = 0
- teacher_forwards = 0
- formal_evaluation_trajectories = 0

Next canonical key:

- screen_rank = 35
- rollout_slot = 2

## Continue

Continue the already-frozen initial 96-task H8 diversity-aware screening under:

- Protocol 114
- Protocol 116 stdio lifecycle repair
- Protocol 117 frozen source-resolution repair

Preserve exactly:

- Qwen3-8B identity
- H8
- generation budget 4096
- frozen task order
- frozen seeds
- frozen family labels
- frozen difficulty bands
- current runtime08 + vLLM 0.9.2 execution environment
- existing 273 canonical outcomes

Skip every already-completed canonical key.

Do not rerun or modify prior outcomes.

## Counter discipline

Continue tracking separately:

- canonical_valid_outcomes
- target_model_call_attempts
- infrastructure_failed_attempts
- infrastructure_retries

Pre-model startup/preflight failures do not increment target-model call
attempts.

## Stop / escalation conditions

Stop and report if:

- a new infrastructure failure occurs that requires retry-policy review;
- source/hash integrity fails;
- storage falls below 1.1 TB before another batch;
- any blind identity is encountered;
- any scientific setting differs from the frozen protocol.

## Still forbidden

- formal training / optimizer updates
- DEV 1-update training benchmark
- blind model calls
- formal evaluation
- Terminal-Bench
- H16 screening
- task/seed replacement
- reward-based resampling
- family-label changes from outcomes
- fourway deletion
- AgentWorld changes

Complete the initial 96-task H8 screen, produce the Protocol-114 screening
deliverables, and STOP.

Do not begin DEV benchmarking or formal training automatically.
