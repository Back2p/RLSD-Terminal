# Task114 — FSDP-v1 patch integration

## Decision

**`PATCH_INTEGRATION_PASS_CPU_ONLY`**. The Task86 Recovery-03 Transformers 4.53.0 FSDP-v1 assignment fix is integrated into an isolated, identity-checked overlay and the SFT-only launch path. CPU tests and the inherited Task98–111 regressions pass. This is not evidence that real Qwen3-8B/FSDP/NCCL training is fixed or has run.

No production claim was created or consumed. No GPU, production model, training, merge, GRPO, or DEV evaluation was started. Task112's consumed claim and original run directory were not modified.

## Frozen provenance and exact patch

- Task114 Git branch: `codex/task114-fsdp-patch-integration-20261021`, created from the authorized base `897f42f36bce26c62f0f44ab194731f7244a1682`.
- The isolated server test worktree was based at `8e37545fe84ec09e331b43011193a610d006914e`, the parent of the authorized base, because that exact Git object was absent in the server checkout. Before tests, all 13 Task98 runtime/config files in that worktree were SHA-256 checked against the sealed `897f...` manifest and matched. The Task114 branch itself is based on `897f...`; this distinction is retained rather than claiming the server worktree had that HEAD.
- Task112 frozen Trainer SHA: `59bfefda3c026dbf3c05ba1ff235ca2b9e044bc6c2c4f0603ac165218fd7812d`.
- Task86 Recovery-03 patch SHA: `8eed6017af279f169270889a13daecb4aac9a10178a16497db0d82e34660d9ee`.
- Patched `transformers/trainer.py` SHA: `5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88`.
- Complete overlay inventory SHA: `6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912`.

The patch changes exactly the previously identified assignment in Transformers 4.53.0's FSDP-v1 branch from assigning `accelerator.prepare(self.model)` back to `self.model` to assigning it to the local `model` variable. The original shared virtual environment was not modified. The overlay copies the installed Transformers package into a run-adjacent isolated directory, checks the original Trainer SHA, applies the one-line patch, preserves `trainer.py.orig`, then checks both the patched Trainer SHA and full package inventory. Existing or mismatched run/overlay paths fail closed.

## Runtime wiring

The new Task114 wrapper prepares and verifies the parent process before delegating unchanged to the Task98 SFT-only launcher. It sets an explicit FSDP-v1 binding and prepends the isolated overlay and Task114 runtime to `PYTHONPATH`. `sitecustomize.py` verifies that binding in each torchrun Python process before application code proceeds; a missing or mismatched overlay exits fail-closed. The existing SFT-only claim schema and `authorized_stages=["SFT"]` semantics remain unchanged; the Task114 runtime identity is nested in the existing runtime binding, not used to reopen Task112's claim.

Before the first SFT model forward, the optional diagnostic callback writes one exclusive per-rank receipt with rank/world size, imported Trainer path/SHA, FSDP plugin/version, model object types and reference-equality checks. A stale/unwrapped model reference is rejected before that forward. The probe does not inspect embedding dimensions or make an assumption about parameter views outside the FSDP-managed region.

## Verification summary

- Task114 CPU integration suite: **10/10 PASS**; includes two actual CPU `torchrun`/Gloo ranks importing the overlay and completing a collective.
- Task86 Recovery-03 Trainer-loop regression: **3/3 PASS**; runs the real Transformers `Trainer._inner_training_loop` with a synthetic model/Accelerator and checks retention of the prepared wrapper plus a stale-reference negative case.
- Existing Task98–111 regression suites: **74/74 PASS** across Task98 (4), Task98-R runner (6), Task98-R production integration (31), Task109 (12), Task110 (17), and Task111 (4).
- All final logs are under `handoff/task114/evidence/`. Initial setup/test attempts are also preserved where they failed before tests or due to missing test-fixture environment variables; final successful reruns are distinctly named. These initial failures were setup issues and were not discarded.
- CPU environment: fixed server Python 3.12.14, PyTorch 2.7.0+cu128, Accelerate 1.8.1, Transformers 4.53.0; `CUDA_VISIBLE_DEVICES=""`.

## Limits and remaining authorization boundary

The test establishes patched import identity, CPU/Gloo child-process import and collective behavior, and the Trainer-loop object assignment under a simulated prepared wrapper. It does **not** execute real FSDP wrapping, NCCL, CUDA, Qwen3-8B forward/backward, LoRA injection under FSDP, an optimizer update, or adapter export. No claim was made that those behaviors are verified. The next real SFT remains a new, separately authorized one-shot run and must repeat live resource/identity gates with this exact committed runtime.

See `TASK114_CPU_TEST_RESULTS.md`, `TASK114_NEXT_SFT_GATE.md`, and `SHA256SUMS.txt` for detailed evidence and identities.
