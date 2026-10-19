# Task98 Runtime Integration Gate

**Decision: `NO_GO` before any Task98 training claim.**

Snapshot: 2026-10-19 23:35 CST (`lh4090-node031`). Task97's frozen data and M0 remain intact. No Task98 model load, training forward, generation, optimizer update, SFT merge, or evaluation was performed. No Task98 training/evaluation claim or `runs/` directory exists. The new server path contains only `runtime/cpu_gate/{source,tests}`.

## Gate results

| Gate | Result | Evidence |
|---|---|---|
| Frozen expanded dataset identity | PASS | Dataset SHA256 `12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6`; manifest SHA256 `f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8`. Pinned-host validation: 265 unique Action examples, 48 rollout IDs, 10 TRAIN tasks, 26,654 Action tokens, zero truncation, no held-out task overlap. |
| M0 identity | PASS | Task86's actual `validate_base_tree()` recomputed 14/14 file hashes, 16,397,432,912 bytes, tree SHA256 `54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db`; receipt SHA256 `14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402`. M0 config SHA256 remains `f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30`. |
| Pinned runtime and Task86 Transformers overlay | PASS for identity only | Python 3.12.14; torch 2.7.0+cu128; Transformers 4.53.0; PEFT 0.15.2; Accelerate 1.8.1; datasets 3.6.0; Ray 2.44.0; vLLM 0.9.2. Actual import selected `/mnt/data/ywj/task86_sft_grpo_20261018/runtime/recovery03/python_overlay/transformers/trainer.py`, SHA256 `5439ffe070b77685d77dc236356d0e8631c4ae0de4f0250f61ae5ef259aa1e88`; overlay inventory `6baace54ec6cae370cd0074079a774edb9e11d3ed7ca864ad1891be2bb05d912`. This verifies the pinned Task86 environment, not an independently materialized Task98 runtime overlay. |
| SFT 265-row final-batch policy | PARTIAL | The new Task98 batch helper uses Accelerate's actual `BatchSamplerShard` API. It pads 265 to 272 with seven unique zero-weight sentinels cloned from a finite Action-bearing row; all 265 positive rows occur exactly once, each of eight ranks receives 34 rows, and every global step has at least one active example. The actual frozen Task86 `action_only_loss()` returned finite loss with a zero-weight row. Four CPU tests passed. However, the Task86 production Trainer entrypoint does **not** import this helper; production Task98 `Trainer.get_train_dataloader()` integration is not yet assembled or verified. |
| Ray child GPU visibility | PASS for visibility smoke only | Real Ray child reserved 8 GPUs and reported `torch.cuda.device_count()==8`; its CUDA UUID set matched all eight host UUIDs (Ray order differed). No model was loaded, no tensor/weights were allocated, and after `ray.shutdown()` all eight GPUs returned to 0 MiB with no compute PID. This is not a model/runtime training test. |
| Disk/RAM snapshot | PASS as a snapshot; Task98 evaluator gate BLOCKED | `/mnt/data/ywj` free: `747,531,984,896` bytes; host MemAvailable: `526,549,954,560` bytes. All 8 GPUs were 0 MiB; GPU 7 briefly reported 2% utilization without a compute PID. No Task98/Task97/torchrun process was listed. There is no Task98 evaluation adapter or persisted adapter-path preflight JSON, so the required current-free-bytes check against the evaluator core's 68,719,476,736-byte guard has not been exercised through the actual Task98 path. A prior Task96 snapshot is not substituted. |

## Exact integration blockers

1. `task86_train_sft_recovery03.py` is not reusable as-is: it hard-binds Task86's dataset and manifest, `EXPECTED_EXAMPLES=135`, a one-row zero-weight pad, 17 updates, Task86 config/authorization/claim/output paths and Recovery-03 receipts. The new `task98_sft_batch.py` is currently a separately tested helper, not an integrated Task98 SFT production entrypoint. The 34-update expectation is derived and CPU-sharded, not yet proven through a Task98 Trainer execution path.
2. `task86_grpo_preflight.py` hard-binds model root `/mnt/data/ywj/task86_sft_grpo_20261018/models/m2_terminal_sft_recovery03`, M2 tree SHA `2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6`, config SHA `434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4`, Task86 SFT/merge receipts and Task86 schedule. It does not accept a future Task98 M2′ merge receipt as the GRPO initialization identity. The Task98 M0→SFT→M2′→GRPO continuity gate is therefore not closed.
3. The GRPO runner's authorization/dispatch flow expects its own plan-bound model-call authorization and claim, while Task98 requires one atomic training claim to cover the SFT→merge→GRPO chain. No Task98 orchestrator currently proves that boundary or fail-closed transitions. Reusing both Task86 runners unchanged would create a mismatched claim/identity chain.
4. No Task98 evaluation adapter or persisted current-resource preflight exists. Therefore the evaluation guard, export reservation, exact DEV40 binding and evaluator command have not been validated through the actual Task98 execution path.

These are integration gaps, not evidence against the expanded-SFT hypothesis. Completing them safely requires a Task98-specific production orchestrator and tests, not merely changing a data path or overriding Task86 constants. The existing Runners and Task86/97 artifacts were not modified.

## Runtime source identities inspected

| Existing source | SHA256 | Binding relevant to NO_GO |
|---|---|---|
| Task86 SFT Recovery03 runner | `79abc7aac96c6b5b8786b2c36753abe729c8d5878c4132c1b00c4b09d37cd307` | Old 135-row dataset, 17 updates, Recovery03 auth/claim and output roots |
| Task86 GRPO runner | `2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd` | Imports Task86 preflight and uses its plan/authorization/dispatch contract |
| Task86 GRPO preflight | `e0ab293f262f7ce13c27b0db725196808c827f48286fe866cfe5e33bca0fd51c` | Old M2, Task86 schedule, SFT/merge provenance and runtime roots |
| Task86 M2 merge utility | `90127a14733fae81f3b72c8b5d9490395073f4273a409b0adee773ed15f12962` | Old Task86 adapter/receipt/config/output/merge-claim bindings |

## CPU artifacts and tests

The isolated helper/test additions are published beside this report:

- `handoff/task98/runtime/task98_sft_batch.py` — SHA256 `777fa6ae8573f58c0a537e854195156401b16956955c2adeac3d88eed844c3ad`
- `handoff/task98/tests/test_task98_sft_batch.py` — SHA256 `875c7e5bb667a3b2f9c3355ebc495547849a0362f2f4e0424be54b4626b47aec`
- Pinned-host result: `Ran 4 tests ... OK`, with CUDA uninitialized in the CPU suite.

The tests cover frozen data hashes/coverage, seven unique zero-weight padding rows, exact eight-rank Accelerate sharding and 34 batches per rank, and finiteness of the real frozen Task86 action-only loss helper on active plus zero-weight rows. They do not establish that a Task98 training run or GRPO update works.

## Budget and disposition

The current disk/RAM snapshot is adequate for planning, and historical timing suggests the SFT/GRPO/DEV stages could fit the remaining window if the complete runtime were already qualified. It is not a substitute for that qualification. As of this checkpoint the new Task98 production entrypoints, M2′-bound GRPO preflight, atomic training claim orchestration, and actual evaluation adapter are absent; hence an end-to-end ETA cannot be responsibly certified by the 02:30 claim cutoff.

**Final gate status: `NO_GO` before claim.** Preserve Task97 data, Task86 sources and all prior experiments. No claim was consumed; no model, SFT, GRPO, optimizer, generation or DEV evaluation ran. The next safe step is a separately reviewed Task98 runtime patch that integrates these four gaps and replays the production entrypoints model-free; do not infer that the data or scientific hypothesis failed.
