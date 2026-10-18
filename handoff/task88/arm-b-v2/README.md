# Task88 Arm B-v2 Ray Entry-Point Recovery

This is a Task88-only operational revision for the independently authorized
M0 → pure-GRPO Arm B-v2. Arm A remains permanently sealed. No Task83 trainer,
Task86 helper, SkyRL source, model weight, train parquet, or frozen schedule is
modified by this package.

## Why the revision exists

The frozen Task83 trainer defines a nested `main.<locals>.run(cfg)` with
`__module__ == "task83_frozen_n20_grpo_entrypoint"` and
`co_filename == <frozen Task83 trainer path>`. Task88 revision 2 registered
that synthetic module only in the driver process. A Ray child could not import
the name while deserializing the remote callable.

Revision 3 ships a narrow importable shim under that exact module name. The
shim verifies the frozen trainer SHA-256 and compiles its original bytes using
the original source path. The Task86 Ray target matcher therefore retains its
exact name/path/hash contract. The launcher checks shim reachability and hashes
before import, and the planned environment exposes the shim directory to Ray
workers before function deserialization.

The frozen Task86 wrapper imports the hook by module name
`task86_ray_child_template_hook`. The runtime therefore includes the exact
Task88 hook bytes (SHA-256 `bb43668c…7ae6e117`) under that importable filename;
the hook content itself is unchanged.

## CPU Ray gate

`runtime_revision_3/task88_ray_import_gate_v6.py` uses the pinned server Python
and a real local CPU Ray worker. It extracts the actual nested `run(cfg)` AST
from the hash-frozen trainer, preserves its module/name/source filename and
decorator matcher identity, but replaces the function body with a no-model
identity attestation. It installs the actual Task86 remote-task wrapper and
executes that stub in a separate Ray worker. It does not call the trainer's
`main()`, initialize CUDA, import/start vLLM, load weights, generate rollouts,
train, or evaluate. A negative isolated-process test requires the loader to
fail closed when the shim path is absent.

The gate receipt is written to the new versioned Task88 status path. Passing
this CPU gate is necessary but does not itself consume a GPU claim.

## Arm B-v2 boundaries

- M0 source tree: `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`.
- Same frozen B schedule and training parquet; same seed 17, 20 updates, 320
  rollout slots, pure GRPO, no critic/teacher/RLSD.
- Config revision 3 changes only the existing operational pointers to a fresh
  B-v2 run root plus the project/run labels. No scientific setting changes.
- New plan, preflight, authorization and run paths are separate from the
  preserved pre-v2 Arm B artifacts.
- Arm B-v2 remains conditional on the real CPU Ray gate and fresh exact
  source/config/data/model/resource checks. A consumed claim is non-retryable.

No GPU claim, model call, training run, or endpoint evaluation is included in
this source package.

## V6 / V7 CPU gate chronology

The first V6 invocation reached the pinned server interpreter and failed before
Ray worker creation because its long project-local temp root made Ray's Unix
socket path exceed the 107-byte platform limit. The immutable V6 failure receipt
records zero model/GPU activity. Runtime revision 4 preserves all V3 files and
uses a fresh V7 gate receipt plus the short `/tmp/t88b2ray7` Ray temp root; it
does not overwrite or retry the V6 receipt. V7 is still only a CPU
serialization/import gate and must pass before any B-v2 plan or claim.
