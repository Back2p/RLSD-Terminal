# Protocol 167 — TASK04 LR-LOW Model-Free Resource-Gate Recovery

## Status and authority

Protocol 167 is limited to engineering repair and model-free gates. The
authoritative starting point is GitHub `main` at
`c0cca5726f62b5c74e18272d2cb64b1b95d919cb`.

The single Protocol 166 V3 launcher invocation is consumed and permanently
closed. It stopped before model behavior because the launcher passed three
arguments to the frozen two-argument LR-LOW wrapper
`projected_free_bytes(free_disk_bytes, completed)`. Preserve V2/V3 records,
raw artifacts, authorization bytes, and the failed V3 invocation unchanged.
Do not resume V2, reuse V3, retry the old launcher, or overwrite/clean any
prior evidence.

Protocol 167 authorizes only: narrow source repair, regression tests, a
scientific-config-equivalent bundle reseal, Gates A/B/C/D, evidence commit,
and GitHub reverse verification. After all four gates pass and the evidence
is reverse-verified, stop and report. **This protocol does not authorize,
create, install, or consume V4 authorization bytes and does not authorize a
training/evaluation invocation.**

## 1. Frozen projection contract

Do not change `task04_lr_low_optimizer_contract.projected_free_bytes` or the
frozen base contract. The LOW wrapper remains exactly two positional
parameters:

```python
projected_free_bytes(free_disk_bytes, completed)
```

Keep `MILESTONE_STEPS=(10,)` and `FUTURE_ARM_PAIRS=1`. All LR-LOW recovery
resource paths call the LOW wrapper as `projected_free_bytes(free, ())`.
Gate C, Gate D, and any future LOW launcher must use the same shared
preflight helper and the same function; do not split wrapper and base-contract
calling conventions between paths.

Executable regression must establish all of the following:

1. `inspect.signature(...)` has exactly the two positional parameters
   `free_disk_bytes` and `completed`.
2. The two-argument call runs successfully.
3. Its value equals the base contract's three-argument result with
   `FUTURE_ARM_PAIRS`.
4. A representative complete projection/reservation/guard check is executed,
   including the exact-at-guard pass and one-byte-below-guard rejection.
5. The recovery launcher delegates to the shared helper and contains no
   three-argument call to the LOW wrapper.

The regression must execute the arithmetic; source-text/grep assertions may
be supplementary only. Do not change the disk estimate, 1.1 TB guard, future
pair reservation, or scientific configuration to make the check pass.

## 2. Shared launcher-equivalent preflight

The stdlib-only shared helper is the one implementation for live Gate C,
launcher-equivalent Gate D, and a future separately authorized launcher.
It performs, before any training setup:

- exact host check for `lh4090-node031`;
- Git/bundle inventory and auth-independent frozen input/hash/config binding
  verification (including the exact model-loader-file identity);
- resolved LOW config validation against the frozen base config;
- recovery output-collision checks without creating a run root;
- TASK03/TASK04 trainer process scan;
- 8× RTX 4090 idle and NVIDIA compute-process checks;
- current `/mnt/data` free-space calculation, two-argument LOW projection,
  reservation equivalence, and the 1.1 TB guard;
- immutable V2 raw-artifact, V2 authorization-evidence, V3 authorization,
  and V3 hard-stop hash checks;
- zero-import check for `torch`, `ray`, and `vllm`.

The helper writes only an exclusive model-free status attestation using
`fsync` on the file and parent directory. It must not make the training run
root, write `RUN_STARTED`, import/instantiate Qwen, import torch/Ray/vLLM,
perform generation, optimizer/critic/teacher work, or evaluate. Gate D must
also verify that no V4 auth file exists before or after it calls the helper.
The Gate D script does not read, write, install, or consume a model-call
authorization.

The future launcher source may validate a separately approved V4 payload,
but it must delegate all shared pre-model/resource checks to this exact
helper. A future V4 payload is outside Protocol 167 and requires separate
Supervisor authorization.

## 3. Protocol 167 gates

### Gate A — source and executable regression

- Verify current main and exact source hashes.
- Run the complete pinned-Python TASK04 model-free suite, including new
  executable resource-gate tests.
- Confirm the LOW wrapper signature is two positional args,
  `MILESTONE_STEPS=(10,)`, `FUTURE_ARM_PAIRS=1`, and the frozen trainer's
  exact-two import replacement remains unchanged.
- Confirm the regression actually calls the wrapper and performs the full
  projection plus guard decision.

PASS label: `TASK04_RECOVERY167_MODEL_FREE_SOURCE_AND_REGRESSION_PASS`.

### Gate B — config and execution bundle

- Build the unique Protocol 167 resolved config and diff from the frozen
  LR-LOW base config. The only allowed JSON-pointer differences are the same
  seven operational output path/run-label fields used in Protocol 166.
- Verify every scientific field is unchanged: Qwen3-8B, LR `5e-7`, seed 17,
  frozen N20 data/schedule/seeds, H8, four rollouts per prompt, ten updates,
  160 rollouts, optimizer/loss/sampling/runtime, final-only U10, and resume
  disabled.
- Reseal the execution inventory against the exact Protocol 167 source
  commit and transfer/copy only the committed bytes.

PASS label: `TASK04_RECOVERY167_CONFIG_AND_BUNDLE_SEAL_PASS`.

### Gate C — fresh live host audit

Run the committed Gate C verifier on `lh4090-node031`, delegating to the
shared helper. It must establish fresh 8×4090 idle, no TASK03/TASK04 trainer,
all recovery output roots absent, unchanged V2/V3 evidence hashes, current
disk projection at or above 1.1 TB, and zero model/runtime activity. No
cleanup is allowed.

PASS label: `TASK04_RECOVERY167_GATE_C_LIVE_HOST_AUDIT_PASS`.

### Gate D — exact launcher-equivalent preflight

On the real GPU host, invoke the same shared helper that the future launcher
will call, with the same committed inventory/config/paths. This execution
must exercise the formerly failing two-argument projection and complete
guard decision. Write a new exclusive Gate D attestation; do not create a
run root or `RUN_STARTED`.

The record includes the helper and launcher SHA256, inventory/source hashes,
free/reservation/projected/guard bytes, `FUTURE_ARM_PAIRS=1`, GPU/process
state, absent output roots, V2/V3 evidence hashes, and all counters at zero.
Immediately after Gate D, confirm:

```text
model calls = generation = optimizer updates = critic = teacher = evaluation = 0
RUN_STARTED absent; recovery run root absent; V4 authorization absent
```

PASS label: `TASK04_RECOVERY167_LAUNCHER_EQUIVALENT_MODEL_FREE_PREFLIGHT_PASS`.

## 4. Explicit prohibitions

No V4 authorization creation/installation, no fresh LR-LOW run, no V2
resume, no V3 reuse/retry, no LR-HIGH, no extra LR/seed, no cleanup, no
blind/Terminal-Bench, and no other training/evaluation. If any gate fails,
preserve the evidence and report the exact blocker; do not broaden scope.
