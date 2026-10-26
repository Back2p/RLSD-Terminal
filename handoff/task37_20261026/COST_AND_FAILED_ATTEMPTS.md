# Cost and attempts

- Task37 training runs: 0; evaluation runs: 0; Claims created/consumed: 0.
- GPU model loads, rollouts, Verifier calls, optimizer updates: 0.
- Read-only preclaim work: metadata/resource inspection and exact source-tree hash checks (16/16 passed); task/source bytes were consumed only by hash routines and not inspected as content; tests/solutions were not executed.
- SIF checks: all 16 frozen paths failed to resolve in the manifest path and the bounded candidate directories checked. A wider exact-basename search over `/mnt/data/ywj` entered D state; no completion output was captured. SIGTERM initially did not clear the Codex-started search; SIGKILL was then sent only to that exact process, and a subsequent PID check confirmed it exited. No other process/container was stopped.
- Training/evaluation were withheld in compliance with Issue #37's precondition that all primary16 SIF/source/verifier assets be established before training.
