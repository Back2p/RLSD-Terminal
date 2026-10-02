# R3 Attempt03 Pre-Model Interpreter-Path Recovery

**Purpose:** continue the same still-unclaimed attempt03 training run after a transport-only pre-model failure. No scientific result or model attempt has occurred.

## Incident and evidence boundary

The first distributed dispatch used the venv's `torchrun` console script. Its shebang launched rank workers as `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python3`, while the frozen training runtime contract requires the exact executable `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`. Each worker failed in `runtime_identity()` before distributed process-group initialization, `RUN_STARTED`, model `from_pretrained`, or any model forward. The immutable log SHA256 is `f2b12841d0d3b60951f4682521856c340febcfee908b21024b828790f7878ca0`.

Read-only post-failure checks confirmed:

- no attempt03 training root or `RUN_STARTED.json`;
- no attempt03 model-load attestation;
- no trainer/evaluator/torch-distributed run process remained;
- all eight GPUs were at 0 MiB used; no optimizer update, generation, critic, teacher, or endpoint call;
- disk remained above the 1.1 TB guard.

The launcher failure and all Protocol183/184 preflight evidence remain preserved. Protocol183/184 is not reused to conceal this failure. This narrow addendum records a separate requalification decision because the single scientific run root remains unclaimed and no weights were loaded.

## Sole operational correction

Replace only the transport entrypoint:

```text
old: /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/torchrun ...
new: /mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -m torch.distributed.run ...
```

The new command is:

```text
/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python -m torch.distributed.run \
  --standalone --nnodes=1 --nproc_per_node=4 --max_restarts=0 \
  <attempt03 executor> train-run
```

This should cause torch.distributed.run to re-exec workers using the parent interpreter's exact `sys.executable`. No trainer, executor, model, data, tokenizer, objective, optimizer, LR, seed, batch, epoch/update budget, allocator, attention backend, endpoint, or output-root bytes change. Do not set `CUDA_VISIBLE_DEVICES`; the frozen trainer checks the 8-GPU host and creates four local ranks as before.

## Model-free qualification before the one scientific dispatch

1. Preserve and hash-check the failed dispatcher log, attempt01/02 markers, initial attempt03 preflight artifacts, and recheck1 binding/audit. Keep both attempt03 output roots absent.
2. Run `r3_distributed_python_identity_probe.py` with the same `/venv/bin/python -m torch.distributed.run` transport, 4 local processes, no model import, no CUDA tensor, no process group, and no model/runtime call. Require all four workers to report exact `sys.executable=/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`, Python 3.12.14, world size 4, and zero model/training counters.
3. Recheck frozen executor/trainer/data/model/endpoint hashes, preserved failure evidence, all-GPU/process state, and the current disk projection. Require free minus the 50 GB reservation to remain above 1.1 TB. No cleanup.
4. Run exactly one corrected attempt03 dispatch using the command above. The existing attempt03 root must be claimed once. Require rank-specific FA2 model-load attestations before the first forward. If a `RUN_STARTED` marker or any model weight load/forward occurs and the run fails, stop permanently under this recovery; no resume, retry, attempt04, or alternate backend.

All Protocol183 invariants remain in force: exact Qwen3-8B source, 19 frozen examples/48,087 action-label presentations, seed17, 3 epochs, global batch4, 15 updates, LR `1e-6`, FP32 parameters/moments, BF16 FSDP compute/reduce, FULL_SHARD/CPU offload, gradient checkpointing, no packing/truncation, final-only U15 export, and the paired frozen 40-key endpoint only after U15 validates. The only attention backend is `flash_attention_2`; the only change in this addendum is how the 4-process launcher obtains the already-pinned Python executable.

## Scope stop

This authorization is not for another general recovery cycle. It permits only the model-free interpreter probe and the one corrected dispatch described above. The run remains single-seed, N20, in-pool preliminary evidence. No held-out/generalization/significance/capability claim is licensed.
