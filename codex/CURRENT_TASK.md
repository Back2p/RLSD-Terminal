# CURRENT TASK — Formal v2.3 r2 Fully-Offline Runtime Repair

> Supervisor protocol:
> `docs/103_FORMAL_V23_R2_OFFLINE_RUNTIME_REPAIR.md`
>
> Protocol commit:
> `caa048acef9735508f34c99a1f14fdf8a722b98e`
>
> Accepted r1 anomaly result:
> `e834838`

## Accepted diagnosis

`R1_RUNTIME_NONDETERMINISTIC_REPAIR_REQUIRED`

The r1 apt/curl/uv repair was useful, but diagnostics still showed verifier-time
dynamic managed-Python acquisition:

`Downloading cpython-3.12.14-linux-x86_64-gnu (download) (32.6MiB)`

Therefore r1 did not fully remove external dependency transport.

## Execute

Read and execute exactly:

`docs/103_FORMAL_V23_R2_OFFLINE_RUNTIME_REPAIR.md`

Required sequence:

1. build a fresh r2 dependency bundle without mutating r1;
2. freeze a local CPython 3.12.14 managed-Python tree;
3. freeze the pytest/uv offline cache seed;
4. set qualification to offline/no-Python-download mode;
5. give every qualification attempt a fresh private writable uv cache derived
   from the same immutable seed;
6. freeze r2 runtime/relay manifest hashes;
7. pass the 18-attempt model-free r2 determinism gate;
8. if the gate passes, replay all 86 historical candidates under r2;
9. accept continuation only if:
   - 83 are qualified,
   - exactly indices 191/206/217 remain the same stable task-specific failures,
   - no other blocker/failure appears;
10. only then continue deterministic Phase A from ordered_index 219;
11. complete/freeze 16 blind primary + 8 blind alternate + 96 training-screen
    candidates under r2.

## Critical invariants

- zero verifier-time `Downloading` events;
- zero public-network dependency fetches during qualification;
- `UV_OFFLINE=1`;
- `UV_PYTHON_DOWNLOADS=never`;
- frozen managed Python;
- no shared writable uv cache across attempts;
- task-declared timeout only;
- model/Qwen counters remain zero.

## Still forbidden

- H8/H16;
- Qwen/model inference;
- difficulty screening;
- blind-task model calls;
- GRPO/Hindsight/Hierarchical training;
- optimizer updates;
- critic/teacher;
- formal evaluation;
- task/verifier/reference semantic modification;
- timeout inflation;
- deletion/cleanup;
- killing unrelated processes;
- system/global package mutation.

## Deliverables

Create/commit/push everything required by protocol 103.

Then STOP.

Even if Phase A completes under r2, do NOT start H8/H16 until Supervisor review.
