# Task98-PROD test results

## Attempt-03 preclaim environment guard (local candidate)

The attempt-02 failure was reproduced from its immutable failure receipt:
GRPO preflight rejected an empty `CUDA_VISIBLE_DEVICES` after the full-chain
claim had already been consumed. The candidate adds an early production
preclaim guard that requires the exact frozen ordered eight-GPU UUID list,
records it in the report, and rejects a missing, empty, partial, duplicate,
or reordered list before claim-budget checks or path setup.

Local Python model-free suite: 31 tests run, 30 passed and one expected skip
because this Mac lacks `torch`/`accelerate`; the skipped test is the pinned
server's real AcceleratedOptimizer wrapper regression. `py_compile` and
`git diff --check` passed. These local checks do not qualify the pinned server
runtime. The full pinned CPU suites and a new genuine live preclaim are still
required before any attempt-03 authorization or claim.

Attempt-02 evidence is sealed: SFT 34/34 updates and M2-prime merge completed;
GRPO preflight failed before a GRPO stage claim, generation, GRPO optimizer
update, or evaluation claim/trajectory. See
`evidence/TASK98_PROD_ATTEMPT02_GRPO_ENVIRONMENT_FAILURE_RCA.md`.

## Latest update: attempt-01 SFT startup failure and hook repair

Attempt-01 consumed its one-shot training claim and is sealed; see
`evidence/TASK98_PROD_ATTEMPT01_SFT_HOOK_FAILURE_RCA.md`. The failure occurred
before the first SFT training batch because Accelerate 1.8.1's
`AcceleratedOptimizer` wrapper does not own PyTorch's optimizer post-step-hook
registry. The Task98 audit callback now attaches to the underlying PyTorch
optimizer and records wrapper/target type identities; no scientific field or
optimizer behavior was changed.

Local macOS Python 3.14.6 rerun: `py_compile` and `git diff --check` PASS;
Task98-PROD suite ran 28 tests with 27 PASS and one expected skip because
torch/accelerate are not installed locally. The new regression is specifically
required to execute under the pinned server Python 3.12.14 and real CPU
`AcceleratedOptimizer` wrapper before any replacement authorization. A separate
pinned-runtime reproduction confirmed the root cause and that registering on
the underlying optimizer produces exactly one hook callback and the expected
toy-parameter change with CUDA uninitialized. No replacement model/training
activity has started.

## Local model-free verification

Environment: macOS local Python 3.14.6. This is not the pinned
`lh4090-node031` Python 3.12.14 runtime.

| Check | Result |
|---|---:|
| `python3 -m py_compile handoff/task98prod/runtime/*.py handoff/task98prod/tests/*.py` | PASS |
| `python3 -m unittest discover -s handoff/task98prod/tests -v` | 26/26 PASS |
| `git diff --check` | PASS |
| Model loads / forwards / generation / optimizer / merge / endpoint | 0 |

The new focused regression exercises the actual GRPO-stage authorization
validator. It accepts the exact SFT-config binding and rejects a missing or
altered `sft_config_sha256`. Other tests cover frozen schedule row grouping,
generation-counter reconciliation, preclaim freshness, stage paths, Ray
probe environment restoration, evaluator resource-harness binding, and
attempt-root isolation. The latest regression injects a dynamically named
Task98 `PreflightError` in probe-only mode and verifies the Ray task returns
plain diagnostic data instead of raising a non-importable exception.

After the first pinned-server preclaim exposed the missing SFT-config
environment binding, two further local regressions were added. The Task98-PROD
suite passed 20/20 locally, including temporary binding/restoration and
conflicting-environment rejection. A second pinned-server preclaim then
reached evaluator identity validation and exposed an incorrect row-set
assumption: the frozen Task86 helper returns the exact TRAIN10+DEV10 task
dictionary while the DEV40 manifest contains only four slots for each DEV
task. A focused split validator and two regressions were added. Commit
`ae5cdb4230e500c3c41c244492ca531e5207cdc2` passed pinned Python 3.12.14
regressions (Task98-PROD 22/22, Task98R integration 31/31, Task98R
runner/control 6/6, Task98 batch 4/4; 63/63 total), and all 22 package SHA256
entries matched. Commit `11bf6a225b713ea2bd277d701c71ae91f6f34ebd` corrected
the N20 core path owner; its pinned suites passed 65/65 with all package
hashes matched. The next true preclaim exposed the adjacent ownership error:
`EXPECTED_EVAL_HARNESS_SHA256` belongs to the Task98 reference adapter, not
the Task86 harness. The current narrow fix reads that verified digest from
the adapter and adds a regression where the harness has no self-hash
attribute. Local Task98-PROD tests pass 24/24. This candidate still needs an
immutable server deployment, pinned regression suites, and another genuine
preclaim. Commit `e8b2381ed9b45dcade84d0b774b32fbde885dbd6` passed all pinned
server suites (Task98-PROD 24/24, Task98R integration 31/31, Task98R
runner/control 6/6, Task98 batch 4/4; 65/65 total), all 22 package hashes,
and left its source checkout clean. Its genuine preclaim advanced to the
production Ray-init wrapper, which rejected the CPU probe plan before calling
the original `ray.init()` because the sealed environment omitted `PATH`,
`HOME`, `TMPDIR`, `TEMP`, and `TMP`. The current narrow fix uses the frozen
stable-host-PATH policy and private, short-lived HOME/scratch roots; a focused
test exercises the production probe builder and the full local Task98-PROD
suite passed 25/25. Commit `928064090e2e79be79a118f6f40faf9987a9c4db` passed
the pinned server suites: Task98-PROD 25/25, Task98R integration 31/31,
Task98R runner/control 6/6, and Task98 batch 4/4 (66/66 total), with all 22
package hashes matching. The first Task98 batch invocation lacked its
`handoff/task98/runtime` import root and failed before test execution; the
corrected invocation passed 4/4. The subsequent genuine preclaim reached a
real CPU-only Ray child but returned `RaySystemError` while unpickling a child
exception from dynamically loaded module
`task98_raychild_probe_preflight`; the original child exception is unknown.
That invocation also had two mistyped parent `PYTHONPATH` roots and is not
qualified. Post-run inspection confirmed no claim, run root, or surviving
Task98/Ray process and no model activity. The current uncommitted diagnostic
follow-up catches child probe exceptions and returns primitive error details;
its local Task98-PROD suite passes 26/26. It still needs a new immutable
deployment, pinned regressions, and a fresh preclaim with the exact frozen
eight-root `PYTHONPATH`. No claim, model load, generation, optimizer, merge,
or endpoint exists.

## Still required on the server

- Pinned Python 3.12.14, frozen dependency fingerprint and import paths.
- All existing Task98/Task98R CPU regressions with the server-only frozen
  artifacts mounted.
- Deploy the current follow-up as a new immutable source, re-run all
  pinned-server CPU regressions, then a
  successful real production `preclaim` including frozen source/data/M0/SIF/DEV
  checks, live GPU/RAM/disk checks, actual local CPU Ray child, and zero activity.
- The post-M2-prime actual worker/template and full GRPO launcher-equivalent
  model-free gate.
- Genuine SFT, merge, GRPO and DEV40 behavior; none is proven by this local
  test suite.
