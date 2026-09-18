# Formal v2.1 DEV Qwen/SkyRL Integration Gate

Status: `DEV_INTEGRATION_GATE_PASS`

This is a DEV-only engineering gate. It used only the permanently excluded
TermiGen task `R_package_dependency_missing_medium`; no Formal-v2.1
confirmatory identity was materialized, screened, trained, or evaluated.

## Frozen inputs

- Qwen3-8B: `/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B`
- TermiGen source commit: `03bddac74ada2fa344df0e93b4a3ace2034294d1`
- pinned SkyRL: `fc591709e31e215c0147db748cb03208bb1c9e8b`
- pinned RLSD: `aca313b978de4fb3a509ddf1831bf61fe597a2eb`
- SIF SHA256: `3ada442106af3eeffd0003b0544a81214d0c852a6b8722a54f748e4bc9df0bfa`
- integration seed: `20260918`
- student config: max input 2048, max turns 4, max generation 256, 4 samples,
  temperature 0.7, top-p 0.95, vLLM TP4, eager, memory utilization 0.40.

## Gates passed

- Scripted verifier isolation passed before Qwen: student `/tests` and reward
  were hidden, persistent state survived turns, post-verifier `step()` was
  rejected, fresh reset removed state, and adapter-owned instances ended at 0.
- Exactly 4 real Qwen/SkyRL student rollouts completed. All had 4 turns,
  1,860 flattened response tokens, 784 action tokens, and 4 owned action
  spans; raw assistant text and postprocessed shell commands were retained
  separately.
- Real `response_ids` and `loss_mask` lengths matched; action spans were
  masked, observation/template gaps were unmasked, and provenance round-trip
  validation passed.
- Student vLLM was torn down before read-only HF teacher/critic scoring.
  Teacher target IDs equaled student response IDs for all 4 trajectories and
  student/teacher action-token log-probabilities were finite.
- The frozen DEV-only guideline was labeled
  `DEV_INTEGRATION_ONLY_NOT_FORMAL_TRAIN_GUIDELINE` and was derived only from
  static task material.
- Hindsight critic strict JSON parsed 4/4 with no fallback.
- Hierarchical transform passed finite-value, detached-teacher,
  action-ownership, observation-zero, target-ID, and zero-preservation checks.
- `optimizer_updates=0`, `backward_count=0`, and policy parameter checksum was
  unchanged before/after.

The four verifier rewards were `[0.0, 0.0, 0.0, 0.0]`, so all episode
advantages were zero. This is an accepted homogeneous-group outcome; the gate
did not rerun to seek mixed rewards. Consequently token/turn variation and
changed-token fraction are correctly recorded as zero for this real group.

## Engineering recovery record

Before the final pass, three pre-evidence engineering attempts stopped without
teacher/critic/training evidence: the first exposed an input-cap lifecycle
handling issue, the second used an over-strict terminal truncation assertion,
and the third used an invalid NumPy conversion for BF16 checksum bytes. The
append-only code fixes were `8e04a2b`, `a2cae26`, and `7fc9b35`; none changed
the frozen model, task, seed, sampling settings, credit formula, or
confirmatory identities.

## Resource and safety result

After completion, all 8 GPUs reported 0 MiB used, adapter-owned Apptainer
instances were 0, and no project integration process remained. No other-user
process was touched. No checkpoint, optimizer state, or evaluation artifact
was created.

## Evidence

- [formal_v21_dev_integration_gate.json](evidence/formal_v21/formal_v21_dev_integration_gate.json)
- [formal_v21_verifier_isolation_gate.json](evidence/formal_v21/formal_v21_verifier_isolation_gate.json)

The JSON evidence contains the resolved-config hash, tokenizer/parser hashes,
guideline hash, response/mask/action/observation hashes, critic-output hashes,
teacher alignment, parameter checksums, and hierarchical diagnostics.

## Not validated by this gate

- Formal-v2.1 non-DEV task materialization;
- 48-candidate structural qualification and reward screening;
- optimizer/training dynamics;
- blind evaluation;
- any scientific effect or claim about Hierarchical versus Hindsight.
