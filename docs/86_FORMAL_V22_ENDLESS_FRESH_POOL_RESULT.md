# Formal v2.2 Endless Fresh Pool Materialization Result

Date: 2026-09-20  
Audit scope: 10 fresh public Endless tasks; model-free runtime qualification only

## Decision

Status: `PARTIAL_READINESS_CONTINUE_ENDLESS`

The public Endless snapshot can be materialized and exercised in the shared
user-space Apptainer runtime. The final, uniform qualification run produced
9/10 `RUNTIME_QUALIFIED` tasks. One task is excluded as a confirmed
task-specific verifier/reference contract failure. This is not a model or
training result, and it is not evidence that the source is ready for formal
screening at scale without a supervisor decision on the dependency relay and
the failed task.

Recommendation: continue the Endless line, preserve the 9 qualified task
identities as runtime evidence, exclude `task_000000_0363c096` from any future
training pool unless its upstream contract is separately corrected, and do not
start Qwen difficulty screening yet.

## Frozen source and selection

- Upstream repository: `https://github.com/kanishkg/endless-terminals`
- Upstream commit: `99f4c74b75faacf21e53d3dc01df170902e924cb`
- Dataset: `obiwan96/endless-terminals`
- Dataset revision: `26ecf78458e7f756e4d06780d5fbf3dd78e91815`
- Inventory observed at this revision: 2,492 task IDs
- Fresh materialized sample: 10 task IDs
- Selection: fixed deterministic sample after repository-side historical and
  DEV exclusions; no target-model reward screening and no blind evaluation
  selection
- Relayed clean archive: 520,772 bytes,
  `a4413255045369d199f3a447fe9d979cffe5e57ff9ca128b8b1cd812dbf6015f`
- Clean source files: 110 (11 per task)

The complete small manifest, task IDs, SIF hashes, counters, and server paths
are in [the machine-readable evidence manifest](evidence/formal_v22/endless_fresh_pool_materialization_manifest.json).

## Materialization and runtime contract

All 10 `container.def` files built successfully into project-owned SIFs with
Apptainer 1.5.3 using root-mapped user-space mode. The shared Ubuntu base SIF
was reused byte-for-byte:

- Base SIF: 30,027,776 bytes
- Base SIF SHA256: `05ee501ee7f4e17e3d9403ceb0a5ee48a571fc65a70030317f2d49d828d427b1`
- Fresh SIF total: 640,548,864 bytes

The final qualification runner explicitly sets `umask 022`; it no longer
depends on the interactive server shell, whose default was `0002`.

The official `tests/test.sh` and task verifier files remain unchanged. The
server-side dependency strategy is a project-owned relay mounted only inside
the task instance:

- `uv`, `uvx-real`, and the `uvx --with pip` wrapper are under the project tree;
- the exact frozen `https://astral.sh/uv/0.9.5/install.sh` call is handled by a
  project-owned allowlisted `curl` relay;
- the relay is selected by an explicit per-instance `PATH`;
- the official apt commands use the project-owned apt archive/cache paths;
- no sudo, global configuration, or other-user process/file was touched.

The in-instance PATH probe confirmed that `/root/.local/bin/curl`,
`env`, and `uvx` are selected. Thus the original server-side
`astral.sh/uv` timeout is isolated as dependency transport and is not
misclassified as an Endless task failure.

## Qualification gates

| Gate | Result |
|---|---:|
| Task metadata and source files | 10/10 |
| Container/SIF build | 10/10 |
| Initial-state checks | 10/10 |
| Student verifier isolation | 10/10 |
| Pristine verifier runnable with reward 0 | 10/10 |
| Persistent episode state | 10/10 |
| Official reference solution returns successfully | 10/10 |
| Final verifier reward 1 | 9/10 |
| Reset isolation | 10/10 |
| Post-verify student step blocked | 10/10 |
| Teardown / no owned Apptainer instance left | 10/10 |

The final evidence file is server-side at:

`/mnt/data/ywj/rlsd_reproduction_20260907/formal_v22_endless_fresh_canary/evidence/formal_v22_endless_10task_runtime_final.json`

Its SHA256 is
`d5a2a576d5c674cf80cd277f1a1f15084ef1a85aee83d503d76d5764e5f998c4`.

All counters remain zero:

```yaml
model_calls: 0
target_model_reward_rollouts: 0
optimizer_updates: 0
critic_calls: 0
teacher_forwards: 0
formal_evaluation_trajectories: 0
```

## Failed task diagnosis

`task_000000_0363c096` is not an infrastructure failure:

1. SIF build, initialization, isolation, pristine verifier, reference
   solution, reset, and teardown all passed.
2. The reference solution uses base-environment `pip list` and writes 11
   package lines.
3. The frozen final verifier runs `sys.executable -m pip list` inside the
   `uvx --python 3.12 --with pytest==8.4.1` environment and observes 6
   package lines.
4. The verifier is runnable but returns reward 0 because the expected package
   inventory is not the same Python environment used by the reference
   solution.

This is classified as `TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE`. The task,
reference solution, and verifier were not patched during this audit. A final
same-task recheck under the final relay and `umask 022` reproduced the same
result: return code 0, runnable verifier, reward 0.

## Engineering corrections recorded

- The first build attempt made from the wrong working directory was rerun from
  the task directory and succeeded; it is recorded as an execution mistake,
  not a task failure.
- The staging helper now represents one source file mapping to two destinations
  without a duplicate dictionary key: the official `tests/test_final_state.py`
  path is preserved and the historical root-level compatibility copy is also
  produced on future staging.
- The TermiGen adapter now supports project-owned instance binds and explicit
  per-instance environment variables, starts the instance with root-mapped
  fakeroot, and avoids re-entering fakeroot on `instance exec`.
- The qualification runner now enforces and records `umask 022`.
- Local `py_compile` and `git diff --check` passed. Local pytest was not
  available, and the server project virtualenv also lacked pytest; the
  official verifier test suites did run inside the task SIFs where required.

## Scientific boundary and next decision

This audit establishes a reproducible model-free environment path for 9 of 10
fresh tasks, not a training pool. It does not justify Qwen reward screening,
Hindsight/Hierarchical training, teacher forwards, optimizer steps, or formal
evaluation. The next approved step should first decide whether to:

1. accept the project-owned dependency relay as the frozen Endless runtime
   strategy and expand the fresh pool with new structurally qualified tasks;
2. permanently exclude the failed task and continue with the 9-task evidence;
3. separately repair and re-review the upstream task contract, without silently
   changing it for this audit.

No second task pool was generated, no model screening was started, and no
formal training decision is made by this report.
