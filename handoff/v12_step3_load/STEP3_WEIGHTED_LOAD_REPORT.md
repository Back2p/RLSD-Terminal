# Step3 HF weighted loadability — CPU closeout

**Result:** `HF_WEIGHTED_LOAD_PASS / CPU_SINGLE_TOKEN_FORWARD_PASS / DEV40_NOT_AUTHORIZED`

## What was run

One CPU-only `AutoModelForCausalLM.from_pretrained` load and one-token forward on the authorized server `lh4090-node031`. No GPU model load, vLLM, Ray, generation, verifier, training, or DEV40 evaluation was run. No training/evaluation Claim was created; the v12 run and export Claim remain untouched.

- Model: `/mnt/data/ywj/task117_v12_step3_export_20261025/export/global_step_3`
- Exported policy weight SHA256: `2f4e6e4bbbbf713623b2d684808e106db6e459401a782c15d8eca0b4950c88a8`
- Export manifest SHA256: `dbae89a29bd27e4ae97bd2e676be1889abe5a0982e7e761baffeb7a6ace7758e`; 9/9 metadata-file hashes and the full weight SHA matched immediately before loading.
- Runtime: `/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python`; Torch `2.7.0+cu128`, Transformers `4.53.0`, Tokenizers `0.21.2`, Safetensors `0.5.3`, Accelerate `1.8.1`.
- Load options: `use_safetensors=True`, `local_files_only=True`, `trust_remote_code=False`, explicit FP32, `low_cpu_mem_usage=True`, `output_loading_info=True`.
- CPU-only boundary: `CUDA_VISIBLE_DEVICES=`; CUDA availability and initialization were false before and after.

## Load and forward result

- 399/399 state-dict tensors; 8,190,735,360 parameter elements, all FP32 on CPU.
- Missing, unexpected, mismatched keys, and loader errors: **0**.
- All 8,190,735,360 parameter elements passed finite-value checking.
- Tokenizer produced valid token ID `14990`; a single-token forward returned finite logits of shape `[1, 1, 151936]` on CPU.
- Peak process RSS: 32,961,240 KiB. The source config declares BF16, but this authorized check explicitly loaded the exported FP32 weights as FP32.
- Receipts: [load JSON](LOAD_RESULT.json), [full stdout/stderr](weighted_load_and_forward.log), exit code `0`. Server-side copies remain under `/mnt/data/ywj/task117_v12_step3_load_20261025/`.

## Scientific boundary

The artifact is loadable and executable, but this says nothing about Terminal-task performance. `INIT_IDENTITY_UNPROVEN` remains in force relative to the historical 28/40 SFT result; even a higher DEV40 score cannot be called a causal Hindsight+RLSD gain from this starting point. The model-load check used FP32 CPU weights; the planned vLLM BF16/TP=4 path remains unverified until a separately authorized evaluation.
