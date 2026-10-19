# Task98-PROD attempt-02 GRPO environment failure RCA

## Disposition

`attempt-02` is terminally sealed as an engineering execution failure. Its
full-chain claim was consumed, so it must not be resumed, retried, or used as
the source model for another attempt. Attempt-03 is the last permitted
independent full-chain attempt under Issue #17. This incident is not evidence
for or against the scientific value of expanded SFT or GRPO.

## Verified attempt-02 evidence

| Evidence | Status / identity |
|---|---|
| Source commit | `af2640b29f70dbedf6306cba2f033fa09eac161b` |
| Full-chain claim SHA256 | `05c0e1db840d7d2252ecd19d38ba8e1c91d74e5764ce2d0cf4cbe703a502ba5c` |
| Failure receipt SHA256 | `149ef4237fcc6e5a04ee21a9de417c01acdfec2cd17b96e4cf542662b2540859` |
| SFT receipt SHA256 | `828c41665dec13d31b8c558715dccf67d9f844d6c8af1097414afcab2108ed77` |
| SFT result | `TASK98_SFT_COMPLETE`, 34 optimizer updates |
| M2-prime merge receipt SHA256 | `940ee58de2cf2943d07f4969b74805ef2c1e2f9e06965e3811fbd027d1eb504f` |
| M2-prime provenance receipt SHA256 | `70b99835ca112c5e3bd600bc6c25aa8546fb945470fa1c71fa0fc4b8d9f011b4` |
| M2-prime model tree SHA256 | `1b805ed5df0df8faa4ef0412b8bcfe395bc53b0f738f7cc05985037e9d0ea0d1` |
| Failed stage | `GRPO_PREFLIGHT` |
| Exact failure | `RunnerError: empty CUDA_VISIBLE_DEVICES would hide all GPUs in a production worker` |
| GRPO-stage claim | Absent |
| GRPO rollouts / generation | 0 / 0 |
| GRPO optimizer updates | 0 |
| Evaluation claim / trajectories | Absent / 0 |

The current live read-only inspection confirmed the claim, SFT receipt, merge
receipt, and failure-receipt hashes above. The expected GRPO-stage and
evaluation claim paths do not exist. The attempt root contains the started
and completed SFT/merge stage receipts followed by the GRPO-preflight/failure
receipts; no final GRPO model or evaluation output is present.

## Root cause

The controller's process environment is captured by the GRPO bundle builder
after the SFT stage. SFT's launcher explicitly sets the frozen eight GPU UUIDs
in the environment of its `torchrun` child, but that child-only environment
does not modify the controller's environment. Attempt-02's controller carried
`CUDA_VISIBLE_DEVICES=""` (the CPU-only masking value). The GRPO host snapshot
correctly rejected that empty value, but only after the one-shot full-chain
claim had already been consumed and SFT plus merge had completed.

This is a preclaim environment-binding coverage gap: the early production
preclaim checked host GPU idleness/UUID inventory but did not check that the
controller environment later captured by the GRPO production path was valid.
The error is not a GRPO mathematical/configuration failure, model failure, or
GPU capacity problem.

## Minimal correction and regression scope

The attempt-03 candidate makes the production preclaim validate the
controller's `CUDA_VISIBLE_DEVICES` before claim-budget checks or path setup.
It requires exactly the frozen eight ordered UUIDs used by the SFT child,
records the binding in the preclaim report, and therefore makes the
execute-time repeated preclaim enforce the same environment identity. The
production command must launch the controller with that explicit UUID list.

CPU regressions verify: empty/missing/partial/duplicate/reordered lists fail;
the exact frozen ordered list passes; and an empty value fails at the start of
the actual `preclaim()` call before claim-budget checks, attempt-root setup, or
any filesystem side effect. These are model-free contract tests, not evidence
of a real training run.

## Execution boundary

At the live inspection on `lh4090-node031`, all eight frozen GPUs reported
0 MiB, no Task98/torchrun trainer remained, `/mnt/data/ywj` had
730,340,392,960 available bytes, and available RAM was approximately
526,425,690,112 bytes. These values are a timestamped snapshot only. No
attempt-03 root or claim has been created. Any attempt-03 launch still requires
the fresh immutable source deployment, complete pinned-runtime tests, a new
live preclaim, new authorization bytes reverse-verified from GitHub, and a
fresh resource gate. A failure after the attempt-03 claim is terminal; there
is no attempt-04.
