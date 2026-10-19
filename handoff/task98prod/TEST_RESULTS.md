# Task98-PROD test results

## Local model-free verification

Environment: macOS local Python 3.14.6. This is not the pinned
`lh4090-node031` Python 3.12.14 runtime.

| Check | Result |
|---|---:|
| `python3 -m py_compile handoff/task98prod/runtime/*.py handoff/task98prod/tests/*.py` | PASS |
| `python3 -m unittest discover -s handoff/task98prod/tests -v` | 18/18 PASS |
| `git diff --check` | PASS |
| Model loads / forwards / generation / optimizer / merge / endpoint | 0 |

The new focused regression exercises the actual GRPO-stage authorization
validator. It accepts the exact SFT-config binding and rejects a missing or
altered `sft_config_sha256`. Other tests cover frozen schedule row grouping,
generation-counter reconciliation, preclaim freshness, stage paths, Ray
probe environment restoration, evaluator resource-harness binding, and
attempt-root isolation.

After the first pinned-server preclaim exposed the missing SFT-config
environment binding, two further local regressions were added. The Task98-PROD
suite passed 20/20 locally, including temporary binding/restoration and
conflicting-environment rejection. A second pinned-server preclaim then
reached evaluator identity validation and exposed an incorrect row-set
assumption: the frozen Task86 helper returns the exact TRAIN10+DEV10 task
dictionary while the DEV40 manifest contains only four slots for each DEV
task. A focused split validator and two regressions were added. The current
candidate passes 22/22 locally; this latest source delta has not yet been
deployed or tested on the pinned server.

## Still required on the server

- Pinned Python 3.12.14, frozen dependency fingerprint and import paths.
- All existing Task98/Task98R CPU regressions with the server-only frozen
  artifacts mounted.
- Re-run all pinned-server CPU regressions for the follow-up source, then a
  successful real production `preclaim` including frozen source/data/M0/SIF/DEV
  checks, live GPU/RAM/disk checks, actual local CPU Ray child, and zero activity.
- The post-M2-prime actual worker/template and full GRPO launcher-equivalent
  model-free gate.
- Genuine SFT, merge, GRPO and DEV40 behavior; none is proven by this local
  test suite.
