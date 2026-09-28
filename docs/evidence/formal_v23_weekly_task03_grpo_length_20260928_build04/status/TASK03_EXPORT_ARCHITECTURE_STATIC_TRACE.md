# TASK03 exported architecture: read-only source trace

Date: 2026-09-29. This is a CPU/source-only follow-up to
`TASK03_EVAL_UPDATE_5_RUNTIME_LOADABILITY_HARD_STOP`. It makes no runtime,
configuration, model, or protocol change and authorizes no additional model
call.

## Evidence chain

1. The frozen/effective SkyRL source
   `runtime/skyrl_effective/fsdp_strategy.py` has SHA256
   `339cd12de3a8ff09df7f7dc189a2f891d3126eec86af1c95aa21288a06e8c568`,
   matching the pre-model `SHA256SUMS` entry. In `save_hf_model`, it unwraps
   the model, calls `model_to_save.save_pretrained(...)`, then calls
   `model_to_save.config.save_pretrained(output_dir)`; it does not restore
   `config.architectures` to the pristine base-model class name.
2. The pinned server Transformers implementation
   `/mnt/data/ywj/rlsd_terminal_runtime08/venv/lib/python3.12/site-packages/transformers/modeling_utils.py`
   has SHA256
   `43927b6ac17f8ef4d916a15f4eefe1e0347a8f5fb6add52d64749152ca8a6090`.
   Its `PreTrainedModel.save_pretrained` implementation at lines 3671–3672
   sets `model_to_save.config.architectures = [model_to_save.__class__.__name__]`.
3. The exact update-5 exported config has SHA256
   `a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8` and
   declares `architectures=["FSDPQwen3ForCausalLM"]`. The failure log shows
   pinned vLLM rejecting that architecture before generation because it is
   neither a registered Transformers class nor present in `auto_map`.

## Conclusion and boundary

The serialization path explains how the FSDP model object's class name can
become the exported Transformers architecture metadata. This localizes the
failure to export metadata compatibility, rather than showing a reward or
optimizer failure. It does **not** prove the checkpoint weights are otherwise
loadable or that merely changing the string is sufficient; weight-key/shape
compatibility and a model-free loader-resolution check remain unverified.

The next safe engineering step, if separately authorized on GitHub `main`, is
a model-free compatibility diagnosis on a separate non-canonical copy. Any
change to export/config/runtime and any new model/evaluation call remain
prohibited by the current hard-stop status until that authorization exists.

The read-only host recheck found no TASK03 process. The unrelated legacy
`aw_tb_20260901` launcher remained present and was left untouched; all eight
GPUs reported 0 MiB allocated, and `/mnt/data` had 1,642,552,393,728 bytes
free.
