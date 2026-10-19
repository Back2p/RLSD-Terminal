# Task98-R target-filesystem and GRPO-receipt remediation

Date: 2026-10-20 (Asia/Shanghai)

## Scope and safety

This remediation addresses only two review findings: disk space must be measured on the exact future DEV40 output filesystem, and `EVAL_READY` must consume a validated GRPO completion receipt and model-bound evaluation plan.

No production model/checkpoint was loaded. `CUDA_VISIBLE_DEVICES=""` was set. No GPU use, model generation, production optimizer update, merge, training, evaluation, claim, or Task98 run root was created. Tests did exercise the existing small synthetic CPU model/Trainer fixtures for their previous component checks; those are not production training evidence.

## Runtime and copied-source identity

Tests ran on `lh4090-node031` with the pinned runtime:

- Python 3.12.14
- PyTorch 2.7.0+cu128
- Transformers 4.53.0
- Candidate was staged under `/tmp/task98r-review-fs-grpo-20261020`, separate from Task98 run assets.

Immediately before execution, the staged source hashes matched the local candidate:

| File | SHA256 |
|---|---|
| `runtime/task98_eval_adapter.py` | `254fb97c1d4781c24bd799da10d488e1017a19d83d7d7f20b7e83aff3752e8c8` |
| `runtime/task98_orchestrator.py` | `182086657a207d20fc8144898b5ea807ce13e2fb6f2f17f4cbe04d6c6e9706cf` |
| `runtime/task98_provenance.py` | `34f6618fc0224e112761b68261b580f54cae2ff3d5042a2b2a5ca173ebcf8e46` |
| `tests/test_task98r_production_integration.py` | `2203435036e942248a59354829cb8fbefd7da3f371e6109e118b60efaf143dfb` |

The frozen dataset and manifest were also rechecked against their expected hashes: `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6` and `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`.

## Test results

| Suite | Result | Duration |
|---|---:|---:|
| Task98-R production integration | 23/23 PASS | 17.170 s (final rerun) |
| Original Task98 batch regression | 4/4 PASS | 1.765 s (final rerun) |
| Total | **27/27 PASS** | **18.935 s (final rerun)** |

The first isolated invocation of the original four-test suite stopped during import because that legacy test expects the Task98 runtime on `PYTHONPATH`; zero tests ran in that invocation. It was rerun with the explicit runtime paths and passed 4/4. No production/model code was invoked by the failed collection attempt.

## New negative coverage

- The persisted preflight binds a canonical future output root, nearest existing parent, filesystem device ID (`st_dev`), and filesystem ID (`statvfs.f_fsid` when exposed by the platform). The target is re-probed at plan creation and `EVAL_READY`.
- A target filesystem below the frozen budget is rejected even when a different directory is simulated as having ample space. Supplying an alternate `filesystem_path` is no longer an accepted API input.
- A different output root, changed device identity, stale/tampered preflight, or mismatched preflight digest is rejected.
- `EVAL_READY` without a previous GRPO receipt is rejected. Wrong status/update count, a changed predecessor receipt digest, a mismatched model identity, a changed plan digest, or a plan marked for dispatch is rejected.
- The GRPO predecessor is checked for exactly five applied updates and 80 fresh rollouts; its M2′ initializer tree and GRPO final model tree/config are verified from files without loading weights.

## Evidence boundary

These are CPU component-contract tests, not proof of a production evaluation runner, real model loadability, or model capability. The preflight/plan/receipt SHA256 links are integrity and consistency evidence, not signatures; they do not protect against an actor authorized to rewrite all local records. The production SFT→merge→GRPO→DEV40 runner remains absent, and training/evaluation remain `NO_GO / NOT AUTHORIZED`.
