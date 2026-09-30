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

## 5. Execution record — 2026-09-30

Source repair commit `bb29236cc9695741e519c9dc2ec8234f16226608` was pushed to
`main` and reverse-fetched; all 12 changed source blobs matched. Bundle
inventory commit `a15b7e12e9994630456422394c30740f3818abce` was also fetched
back. Its inventory SHA256 is
`009fa1cfd4343ebc78c2aa90af80a286860dfd9aa9ed782172ed5bcd49950f63` and it
binds 65 files to source commit `bb29236cc9695741e519c9dc2ec8234f16226608`.
The server-side copy matched all 65 SHA256 values.

Gate A passed on the pinned server Python 3.12.14: **41/41 tests passed**,
including the executable two-argument projection, base-contract equivalence,
full projection/guard boundary, and one-byte-below-guard rejection. Its
attestation SHA256 is
`26ac01c87ed1fe126f97077d36ee12a7bd2f1aa5045bde7afc295b4c3a0626b4`.

Gate B passed. The only config differences are the seven allowlisted
operational path/run-label pointers. Scientific fields remain unchanged:
Qwen3-8B, LR `5e-7`, seed 17, frozen N20 task/data/schedule, H8, four
rollouts per prompt, 10 updates / 160 canonical training trajectories,
optimizer/sampling, final-only U10, and resume disabled. The resolved config
SHA256 is `a374bd9dc5aaddd5a25a99bb6eb3bfa7dc63b9718af46112834aa6f43196cebc`.
The separate schedule/budget cross-check attests 10 updates, 40 task
presentations, 16 trajectories/update, 160 trajectories total, and 1,280
unique request seeds. Gate B attestation SHA256:
`3a2917edd4a650b4f97bf0bbea4a46d6afd07502518588d53807c8d1cbc0a3ef`;
budget cross-check SHA256:
`60f6ff57c2b4c2b1900ba79926799d2f9ddcb82e2dfd99397ee2563af50a1d8e`.

Gate C and Gate D both passed on `lh4090-node031` through the same helper.
The exact shared preflight helper SHA256 is
`e83f2d14c8ad50243876e45aca4e45fe2ce4c45fbc521d4754c33c39f5be8264`; the
Protocol 167 launcher SHA256 is
`87b2928a7083407934d2f6b8e099f144739ab4aa7d8e96004b4113cfa93a2a43`.
Gate D genuinely invoked `project_resource_guard()` and the two-argument
LOW wrapper, and confirmed equivalence with the frozen base contract:

- Gate C snapshot: free `1,544,189,861,888` bytes; reservation
  `409,625,000,000`; projected free `1,134,564,861,888`; guard
  `1,100,000,000,000` bytes.
- Gate D snapshot: free `1,544,189,845,504` bytes; reservation
  `409,625,000,000`; projected free `1,134,564,845,504`; guard
  `1,100,000,000,000` bytes.
- Both snapshots: 8/8 RTX 4090 at 0 MiB, empty compute/process scans, all
  nine relevant output paths absent, no model/runtime imports, no run root,
  and no `RUN_STARTED`.

Immutable earlier evidence matched throughout Gate C/D:

- V2 authorization evidence SHA256:
  `eaefaee7cbc3394ba402be33e5c1407656ce1000208e8b39c2ada1418a715994`;
  V2 hard-stop record SHA256:
  `48c336e280edef68a110ec41a315c4d51eaecde0aede3e2930db3c8f75948590`;
  all nine V2 raw artifacts matched their frozen sizes/hashes.
- V3 authorization SHA256, both committed evidence and server runtime copy:
  `eb16eb2f0fce0e6a4af9d064b0998b7348d89dd82b7b2ff089b5423f7ad64096`;
  V3 hard-stop record SHA256:
  `ecf39f12dd59a5c1445f806eab3c626d8634f64a604599dd8122925666d4d97b`.

At Gates A/B/C/D: model calls=0, generation=0, generation requests=0,
optimizer updates=0, critic=0, teacher=0, evaluation=0. No V4 authorization
was created, installed, read, or consumed. No training/evaluation was
started; no cleanup occurred. Final Gate C/D attestations are committed in
the Protocol 167 evidence seal and reverse-verified from GitHub `main`.

Final read-only server recheck before evidence sealing again matched all five
attestation SHA256 values byte-for-byte. `/mnt/data` had `1,544,189,825,024`
free bytes; subtracting the unchanged `409,625,000,000`-byte reservation gives
`1,134,564,825,024` projected free bytes, `34,564,825,024` above the
`1,100,000,000,000`-byte guard. All eight RTX 4090s reported 0 MiB; one showed
1% instantaneous utilization, and `nvidia-smi` listed no compute processes.
The read-only process listing also found an unrelated detached legacy
AgentWorld/TerminalBench starter (`aw_tb_20260901`, PID 1297595, elapsed
29 days); it was not stopped or modified and is not a TASK03/TASK04 process.
The Protocol167 recovery run root and V4 authorization remained absent.
The A-D evidence/status seal commit
`66e465d621702bce6616631b94738a9b7b3cda23` was pushed to `main`, fetched
back, and verified: all seven changed files have identical local and GitHub
content SHA256 values. No V4 authorization was created and no model work was
started; stop after recording the final status update and reverse-verifying
that closeout commit.
