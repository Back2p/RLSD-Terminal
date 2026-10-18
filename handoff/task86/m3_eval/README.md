# Task86 M3 one-shot evaluation adapter

This is an isolated M3-only adapter. It reuses the exact pinned Task86 M0/M2 harness, the frozen 40-slot manifest, and the pinned N20 `run_base` evaluator. It does not edit the frozen manifest, M0/M2 runner, training outputs, or model files.

The first model-free M3 preflight (v1) is retained under its original status root. It passed, but a later pre-claim launcher invocation exposed an adapter-only module-attribute error before writing a claim, launch resource receipt, run root, or `RUN_STARTED`. The corrected adapter binds its fresh preflight and sole candidate run to separate `task86_m3_eval_v2` status/run roots; v1 evidence is not reused or overwritten.

## Scope and boundaries

- One M3 condition only: 40 trajectories, at most 320 generation requests, H8.
- Frozen Task86 task/seed/slot order and evaluator decoding/environment limits are unchanged.
- Evaluation performs zero optimizer updates, critic calls, teacher forwards, or blind/Terminal-Bench runs.
- `--mode preflight` performs only file/config/tokenizer/manifest/resource checks. It does not load model weights into a model, initialize CUDA, generate, or create the claim/run root.
- `--mode launch` rechecks the gates, writes one exclusive fsync'd claim, then enters the pinned evaluator once. Any post-claim failure is final; no retry/resume.

## M3 export compatibility

The GRPO export's config says `architectures=["FSDPQwen3ForCausalLM"]`, while its `model_type` is `qwen3`; M2's config uses `Qwen3ForCausalLM`. vLLM 0.9.2 resolves the raw wrapper label to its generic Transformers fallback. The adapter applies only the in-memory vLLM config override `{"architectures":["Qwen3ForCausalLM"]}` so M3 uses the same native Qwen3 vLLM architecture as M0/M2. It does not rewrite `config.json` or weights. The M3 preflight records this override and verifies all 399 tensor names/shapes match M2, all tokenizer/template assets and all ten heldout prompt token IDs are identical, and the remaining config differences are limited to FSDP/export metadata (`architectures`, `torch_dtype`, `use_cache`, and `pad_token_id`).

The frozen evaluator explicitly requests `dtype="bfloat16"`. The CPU preflight also compares M2 and M3 after that exact BF16 cast; this establishes that the final M3 policy is not identical to M2 at the evaluator's weight dtype. No model forward is used for that comparison.

## Run

Use the frozen Task86 Python 3.12.14 virtual environment and pass only one mode:

```sh
python task86_m3_eval.py --mode preflight
python task86_m3_eval.py --mode launch
```

`launch` is authorized only after the preflight evidence is reviewed and only when the exact M3 status/claim/run paths remain absent and the fresh GPU/RAM/disk gate passes.
