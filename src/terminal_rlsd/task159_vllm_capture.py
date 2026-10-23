"""Task159-P2 VLLM response-token preservation for the one-update smoke.

The pinned SkyRL inference API normally returns decoded text only.  Task159-P2
needs the actual sampled token IDs so the Actor and no-grad Teacher can be
proven to score the same response, rather than a retokenized reconstruction.
This module installs a run-local subclass and a one-engine client adapter; it
does not edit the pinned SkyRL checkout or initialize Ray/VLLM/model weights.
"""

from __future__ import annotations

from typing import Any, Mapping


def _postprocess_outputs_with_token_ids(self, outputs):
    responses = []
    stop_reasons = []
    response_token_ids = []
    for output in outputs:
        if len(output.outputs) != 1:
            raise RuntimeError("Task159-P2 requires exactly one sampled completion per engine prompt")
        completion = output.outputs[0]
        token_ids = getattr(completion, "token_ids", None)
        if token_ids is None:
            raise RuntimeError("pinned VLLM completion omitted original sampled token IDs")
        normalized = []
        for token_id in token_ids:
            if isinstance(token_id, bool) or not isinstance(token_id, int):
                raise TypeError("VLLM sampled token IDs must be integer values")
            normalized.append(token_id)
        if not normalized:
            raise RuntimeError("VLLM returned an empty sampled response")
        if not isinstance(completion.text, str) or not isinstance(completion.finish_reason, str):
            raise TypeError("VLLM response text and finish reason must be strings")
        responses.append(completion.text)
        stop_reasons.append(completion.finish_reason)
        response_token_ids.append(normalized)
    return {
        "responses": responses,
        "stop_reasons": stop_reasons,
        "response_token_ids": response_token_ids,
    }


async def _single_engine_generate_with_raw_tokens(self, input_batch):
    engines = getattr(self, "engines", None)
    if not isinstance(engines, (list, tuple)) or len(engines) != 1:
        raise RuntimeError("Task159-P2 token-preserving client requires exactly one inference engine")
    prompts = input_batch.get("prompts")
    prompt_token_ids = input_batch.get("prompt_token_ids")
    if (prompts is None) == (prompt_token_ids is None):
        raise ValueError("exactly one of prompts or prompt_token_ids must be provided")
    requested = prompts if prompts is not None else prompt_token_ids
    if not isinstance(requested, (list, tuple)) or not requested:
        raise ValueError("Task159-P2 inference request must contain at least one prompt")
    output = await engines[0].generate(input_batch)
    validate_captured_output(output)
    if len(output["responses"]) != len(requested):
        raise ValueError("Task159-P2 captured response count differs from the requested prompt count")
    return output


def install_task159_vllm_token_capture() -> dict[str, Any]:
    """Install the narrow P2 VLLM/client adapter before creating inference actors.

    It is intentionally limited to one inference engine, which is frozen in
    the P2 smoke config.  No model, CUDA context, or Ray cluster is started.
    """
    import ray
    from skyrl_train.inference_engines.vllm import vllm_engine
    from skyrl_train.inference_engines.inference_engine_client import InferenceEngineClient

    already = getattr(InferenceEngineClient, "_task159_p2_token_capture_installed", False)
    if already:
        actor_patched = getattr(vllm_engine, "_task159_p2_token_capture_installed", False)
        return {
            "status": (
                "TASK159_P2_RAW_TOKEN_CAPTURE_INSTALLED"
                if actor_patched
                else "TASK159_P2_RAW_TOKEN_CAPTURE_PARTIAL_INSTALL_REJECTED"
            ),
            "idempotent": bool(actor_patched),
            "client_engine_limit": 1,
            "ray_initialized": bool(ray.is_initialized()),
        }

    async_engine_base = vllm_engine.AsyncVLLMInferenceEngine
    sync_engine_base = vllm_engine.VLLMInferenceEngine
    if getattr(vllm_engine, "_task159_p2_token_capture_installed", False):
        return {
            "status": "TASK159_P2_RAW_TOKEN_CAPTURE_PARTIAL_INSTALL_REJECTED",
            "idempotent": False,
            "client_engine_limit": 1,
        }

    async_capture_cls = type(
        "Task159P2CapturingAsyncVLLMInferenceEngine",
        (async_engine_base,),
        {
            "__module__": vllm_engine.__name__,
            "_postprocess_outputs": _postprocess_outputs_with_token_ids,
        },
    )
    sync_capture_cls = type(
        "Task159P2CapturingVLLMInferenceEngine",
        (sync_engine_base,),
        {
            "__module__": vllm_engine.__name__,
            "_postprocess_outputs": _postprocess_outputs_with_token_ids,
        },
    )
    # Ray cloudpickles these subclasses into the inference actor process.  The
    # base classes and original source files remain unchanged and hash-bound.
    vllm_engine.AsyncVLLMRayActor = ray.remote(async_capture_cls)
    vllm_engine.VLLMRayActor = ray.remote(sync_capture_cls)
    vllm_engine._task159_p2_token_capture_installed = True
    InferenceEngineClient.generate = _single_engine_generate_with_raw_tokens
    InferenceEngineClient._task159_p2_token_capture_installed = True
    return {
        "status": "TASK159_P2_RAW_TOKEN_CAPTURE_INSTALLED",
        "idempotent": False,
        "client_engine_limit": 1,
        "patched_actor_classes": [
            "Task159P2CapturingAsyncVLLMInferenceEngine",
            "Task159P2CapturingVLLMInferenceEngine",
        ],
        "pinned_skyrl_files_modified": False,
        "model_weights_loaded": False,
        "ray_initialized": bool(ray.is_initialized()),
    }


def validate_captured_output(output: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the raw completion contract without coercing the token IDs."""
    if not isinstance(output, Mapping):
        raise TypeError("captured VLLM output must be a mapping")
    responses = output.get("responses")
    reasons = output.get("stop_reasons")
    token_ids = output.get("response_token_ids")
    if not isinstance(responses, list) or not isinstance(reasons, list) or not isinstance(token_ids, list):
        raise TypeError("captured VLLM output must contain list response fields")
    if not (len(responses) == len(reasons) == len(token_ids)):
        raise ValueError("captured VLLM output fields must have equal lengths")
    if any(not isinstance(value, str) for value in responses):
        raise TypeError("captured VLLM response text must be strings")
    if any(not isinstance(value, str) for value in reasons):
        raise TypeError("captured VLLM stop reasons must be strings")
    for row in token_ids:
        if not isinstance(row, list) or not row:
            raise ValueError("captured VLLM token sequence must be a non-empty list")
        if any(isinstance(value, bool) or not isinstance(value, int) for value in row):
            raise TypeError("captured VLLM token IDs must be integers")
    return {"status": "RAW_VLLM_TOKEN_OUTPUT_CONTRACT_PASS", "response_count": len(responses)}


__all__ = [
    "_postprocess_outputs_with_token_ids",
    "_single_engine_generate_with_raw_tokens",
    "install_task159_vllm_token_capture",
    "validate_captured_output",
]
