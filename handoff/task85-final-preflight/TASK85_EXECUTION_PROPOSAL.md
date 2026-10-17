# Task85 bounded execution proposal — not authorized

This file is a review proposal only. It is not a protocol authorization, run
claim, launcher config, or permission to consume model calls.

## Fixed diagnostic boundary

Use the Task83 V2 Qwen3-8B merged-SFT initialization, seed 17, frozen H8
environment and task set, existing GRPO settings, optimizer, sampling
parameters, TP4/SP2 and source/runtime after the import-path issue is resolved.
No hyperparameter tuning or capability endpoint is included.

1. **B0:** 16 fresh rollouts = 4 frozen tasks × 4 slots, manifest order.
2. **G1/G2:** persist aligned evidence and require identity/action-region/mask
   checks plus finite, length-aligned old/current/reference log-probabilities
   for actor-loss tokens before optimizer entry. Any failure stops before U1.
3. **U1:** exactly one attempted and successfully applied optimizer update on
   B0; collect pre/post distributed parameter summaries and the existing
   synchronization evidence without requiring every FSDP shard to move.
4. **Sync:** record payload ACK and manager version separately. Do not call
   them resident-weight proof. Do not add an unapproved forward. If no
   resident-weight evidence is available, mark that claim PARTIAL/UNKNOWN.
5. **B1:** 16 fresh rollouts over the same four frozen tasks, unique UIDs and
   fresh environment sessions. B1 is not scored, does not compute training
   log-probabilities, and cannot trigger a second update.
6. **Stop:** total exactly 32 rollouts, one update, zero endpoint evaluations,
   zero critic calls, zero teacher forwards. Persist closeout and stop.

## Failure rule

Any source/config/manifest identity mismatch, G1/G2 failure, unexpected model
call/forward/optimizer count, optimizer not applied exactly once, non-finite
parameter/probability evidence, B1 UID reuse or wrong policy version, failed
sync evidence, insufficient memory/disk, or uncertain GPU ownership must
persist available failure evidence and stop. No retry, resume, relaunch, task
substitution, or second claim is allowed under this proposal.

## Preconditions before a separate authorization request

- The Task83 nested-vs-flat FSDP module mismatch is resolved in the
  independent review composition and passes source/CPU import checks. A future
  executable bundle must be sealed from this exact composition and re-hash its
  complete runtime closure; the review tree itself is not a launch bundle.
- Build a separate exact Task85 runtime bundle/config and prove that no
  scientific setting differs from the frozen Task83 reference except the
  declared 4-task/one-update diagnostic work boundary.
- Obtain a fresh resource snapshot, meet the disk/RAM lines, and produce
  evidence of exclusive ownership of all required GPU UUIDs.
- Obtain a distinct explicit authorization. This bundle does not grant it.

If those preconditions pass, the only status change this report supports is
“ready to request a separate authorization”; it does not itself authorize or
launch Task85.
