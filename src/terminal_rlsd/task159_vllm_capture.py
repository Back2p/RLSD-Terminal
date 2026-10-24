"""Task159-P2 VLLM response-token preservation for the one-update smoke.

The pinned SkyRL inference API normally returns decoded text only.  Task159-P2
needs the actual sampled token IDs so the Actor and no-grad Teacher can be
proven to score the same response, rather than a retokenized reconstruction.
This module installs a run-local subclass and a one-engine client adapter; it
does not edit the pinned SkyRL checkout or initialize Ray/VLLM/model weights.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from importlib.metadata import PackageNotFoundError, version
import hashlib
import json
import math
from typing import Any


VLLM_TEXT_TOKEN_BINDING_SCHEMA = "task162_vllm_completion_text_token_pair_v1"
VLLM_COMPLETION_PAIR_SOURCE = "same_vllm_completion_output_object"


def _strict_ids(value: Any, label: str) -> list[int]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    elif hasattr(value, "tolist"):
        value = value.tolist()
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{label} must be a token ID sequence")
    if len(value) == 1 and isinstance(value[0], (list, tuple)):
        value = value[0]
    if any(isinstance(item, (list, tuple)) for item in value):
        raise ValueError(f"{label} must contain one flat token ID sequence")
    if any(isinstance(item, bool) or not isinstance(item, int) for item in value):
        raise TypeError(f"{label} must contain integer IDs without coercion")
    return list(value)


def _token_ids_sha256(token_ids: Sequence[int]) -> str:
    canonical = json.dumps(_strict_ids(token_ids, "token_ids"), separators=(",", ":")).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("sampling parameters cannot contain non-finite numbers")
        return value
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError("sampling parameter mapping keys must be strings")
        return {key: _json_value(value[key]) for key in sorted(value)}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "model_dump"):
        return _json_value(value.model_dump(mode="json"))
    if hasattr(value, "to_dict"):
        return _json_value(value.to_dict())
    raise TypeError(f"unsupported sampling parameter value: {type(value).__name__}")


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(_json_value(value), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _vllm_version() -> str:
    try:
        return version("vllm")
    except PackageNotFoundError as exc:
        raise RuntimeError("Task162 requires an installed, identity-reportable vLLM distribution") from exc


def _prompt_rows(value: Any) -> list[list[int]]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().tolist()
    elif hasattr(value, "tolist"):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError("Task162 requires exact prompt_token_ids for every vLLM request")
    if isinstance(value[0], int) and not isinstance(value[0], bool):
        return [_strict_ids(value, "request_prompt_token_ids")]
    return [_strict_ids(row, "request_prompt_token_ids") for row in value]


def _sampling_rows(value: Any, count: int) -> list[Any]:
    if isinstance(value, Mapping) or hasattr(value, "model_dump") or hasattr(value, "to_dict"):
        return [value] * count
    if isinstance(value, (list, tuple)) and len(value) == count:
        return list(value)
    raise ValueError("Task162 requires one explicit sampling-parameter record per prompt")


def bind_captured_output_to_request(
    output: Mapping[str, Any],
    *,
    request_prompt_token_ids: Any,
    request_sampling_params: Any,
) -> dict[str, Any]:
    """Seal the exact text/IDs pair returned in one vLLM CompletionOutput.

    vLLM may apply its configured detokenization and stop handling to
    ``CompletionOutput.text``.  Task162 therefore binds that parser input to
    ``CompletionOutput.token_ids`` by their shared output object and request,
    rather than requiring a second tokenizer implementation to reproduce the
    text byte-for-byte.  The original IDs remain the only Student/Teacher
    targets; this contract never retokenizes parser text.
    """
    validate_captured_output(output)
    responses = output["responses"]
    token_ids = output["response_token_ids"]
    prompts = _prompt_rows(request_prompt_token_ids)
    params = _sampling_rows(request_sampling_params, len(responses))
    if len(prompts) != len(responses):
        raise ValueError("Task162 prompt count differs from captured completion count")
    bindings: list[dict[str, Any]] = []
    for index, (text, ids, prompt, sampling) in enumerate(zip(responses, token_ids, prompts, params)):
        source_class = output.get("completion_sources", [None] * len(responses))[index]
        if (
            not isinstance(source_class, str)
            or not source_class.startswith("vllm.")
            or not source_class.endswith("CompletionOutput")
        ):
            raise ValueError("Task162 completion is not bound to a recognized vLLM CompletionOutput")
        finish_reason = output.get("completion_finish_reasons", [None] * len(responses))[index]
        stop_reason = output.get("completion_stop_reasons", [None] * len(responses))[index]
        if not isinstance(finish_reason, str) or not finish_reason:
            raise ValueError("Task162 vLLM completion has no final finish_reason")
        if stop_reason is not None and (
            isinstance(stop_reason, bool) or not isinstance(stop_reason, (int, str))
        ):
            raise TypeError("Task162 vLLM stop_reason must be None, an integer token ID, or a string")
        completion_index = output.get("completion_indices", [index] * len(responses))[index]
        if type(completion_index) is not int or completion_index != 0:
            raise ValueError("Task162 expects the sole completion at index zero for each request")
        binding = {
            "schema": VLLM_TEXT_TOKEN_BINDING_SCHEMA,
            "source": VLLM_COMPLETION_PAIR_SOURCE,
            "completion_class": source_class,
            "completion_index": completion_index,
            "vllm_version": output.get("vllm_versions", [None] * len(responses))[index],
            "request_prompt_token_ids_sha256": _token_ids_sha256(prompt),
            "sampling_params_sha256": _canonical_sha256(sampling),
            "completion_text_sha256": _text_sha256(text),
            "sampled_action_token_ids_sha256": _token_ids_sha256(ids),
            "finish_reason": finish_reason,
            "stop_reason": stop_reason,
        }
        if (
            not isinstance(binding["vllm_version"], str)
            or not binding["vllm_version"]
            or binding["vllm_version"] == "SYNTHETIC_FIXTURE_ONLY"
        ):
            raise ValueError("Task162 vLLM version is missing from the captured completion")
        binding["binding_sha256"] = _canonical_sha256(binding)
        bindings.append(binding)
    sealed = dict(output)
    sealed["completion_text_bindings"] = bindings
    validate_captured_output(sealed, require_text_bindings=True)
    return sealed


def validate_vllm_completion_binding(
    output: Mapping[str, Any],
    *,
    response_index: int,
    generated_action: str,
    sampled_action_token_ids: Sequence[int],
    request_prompt_token_ids: Sequence[int],
    request_sampling_params: Any,
) -> dict[str, Any]:
    """Revalidate the captured vLLM pair before any environment side effect."""
    validate_captured_output(output, require_text_bindings=True)
    if type(response_index) is not int or not 0 <= response_index < len(output["responses"]):
        raise IndexError("Task162 response_index is outside the captured output")
    if output["responses"][response_index] != generated_action:
        raise ValueError("parser input is not the exact text returned by the captured vLLM completion")
    if output["response_token_ids"][response_index] != _strict_ids(
        sampled_action_token_ids, "sampled_action_token_ids"
    ):
        raise ValueError("Student target IDs are not the exact captured vLLM completion IDs")
    expected_prompt = _token_ids_sha256(request_prompt_token_ids)
    expected_sampling = _canonical_sha256(request_sampling_params)
    binding = output["completion_text_bindings"][response_index]
    if binding.get("finish_reason") != output.get("completion_finish_reasons", [None])[response_index]:
        raise ValueError("captured completion finish_reason changed after binding")
    if binding.get("stop_reason") != output.get("completion_stop_reasons", [None])[response_index]:
        raise ValueError("captured completion stop_reason changed after binding")
    if binding["request_prompt_token_ids_sha256"] != expected_prompt:
        raise ValueError("captured completion is bound to a different sampling prompt")
    if binding["sampling_params_sha256"] != expected_sampling:
        raise ValueError("captured completion is bound to different sampling parameters")
    if binding["completion_text_sha256"] != _text_sha256(generated_action):
        raise ValueError("captured parser text hash does not match generated_action")
    if binding["sampled_action_token_ids_sha256"] != _token_ids_sha256(sampled_action_token_ids):
        raise ValueError("captured completion token hash does not match the Student target IDs")
    return dict(binding)


def _postprocess_outputs_with_token_ids(self, outputs):
    responses = []
    stop_reasons = []
    response_token_ids = []
    finish_reasons = []
    stop_reason_values = []
    completion_indices = []
    completion_sources = []
    vllm_versions = []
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
        # Keep the legacy field for the Task159-P2 consumer, but expose the
        # actual finish/stop metadata separately for the versioned Task162
        # text-to-token binding.
        stop_reasons.append(completion.finish_reason)
        response_token_ids.append(normalized)
        finish_reasons.append(completion.finish_reason)
        stop_reason_values.append(getattr(completion, "stop_reason", None))
        completion_index = getattr(completion, "index", 0)
        if type(completion_index) is not int:
            raise TypeError("VLLM completion index must be an integer")
        completion_indices.append(completion_index)
        source_class = f"{type(completion).__module__}.{type(completion).__qualname__}"
        completion_sources.append(source_class)
        vllm_versions.append(
            _vllm_version() if source_class.startswith("vllm.") else "SYNTHETIC_FIXTURE_ONLY"
        )
    return {
        "responses": responses,
        "stop_reasons": stop_reasons,
        "response_token_ids": response_token_ids,
        "completion_finish_reasons": finish_reasons,
        "completion_stop_reasons": stop_reason_values,
        "completion_indices": completion_indices,
        "completion_sources": completion_sources,
        "vllm_versions": vllm_versions,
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
    if prompt_token_ids is not None:
        output = bind_captured_output_to_request(
            output,
            request_prompt_token_ids=prompt_token_ids,
            request_sampling_params=input_batch.get("sampling_params"),
        )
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


def validate_captured_output(
    output: Mapping[str, Any], *, require_text_bindings: bool = False
) -> dict[str, Any]:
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
    for field in ("completion_finish_reasons", "completion_stop_reasons", "completion_indices", "completion_sources", "vllm_versions"):
        values = output.get(field)
        if values is not None and (not isinstance(values, list) or len(values) != len(responses)):
            raise ValueError(f"captured VLLM {field} must align with response rows")
    bindings = output.get("completion_text_bindings")
    if require_text_bindings and (not isinstance(bindings, list) or len(bindings) != len(responses)):
        raise ValueError("Task162 requires one sealed text/token binding per completion")
    if bindings is not None:
        if not isinstance(bindings, list) or len(bindings) != len(responses):
            raise ValueError("captured VLLM text/token bindings must align with response rows")
        for index, binding in enumerate(bindings):
            if not isinstance(binding, Mapping) or binding.get("schema") != VLLM_TEXT_TOKEN_BINDING_SCHEMA:
                raise ValueError("captured VLLM text/token binding schema is unknown")
            stored_hash = binding.get("binding_sha256")
            unhashed = {key: value for key, value in binding.items() if key != "binding_sha256"}
            if not isinstance(stored_hash, str) or stored_hash != _canonical_sha256(unhashed):
                raise ValueError("captured VLLM text/token binding hash mismatch")
            if binding.get("source") != VLLM_COMPLETION_PAIR_SOURCE:
                raise ValueError("captured VLLM text/token binding source is unknown")
            completion_class = binding.get("completion_class")
            if (
                not isinstance(completion_class, str)
                or not completion_class.startswith("vllm.")
                or not completion_class.endswith("CompletionOutput")
            ):
                raise ValueError("captured VLLM binding does not identify a CompletionOutput source")
            version_value = binding.get("vllm_version")
            if not isinstance(version_value, str) or not version_value or version_value == "SYNTHETIC_FIXTURE_ONLY":
                raise ValueError("captured VLLM binding has no production distribution version")
            if type(binding.get("completion_index")) is not int or binding["completion_index"] != 0:
                raise ValueError("captured VLLM binding must identify the sole completion at index zero")
            if not isinstance(binding.get("finish_reason"), str) or not binding["finish_reason"]:
                raise ValueError("captured VLLM binding is missing finish_reason")
            stop_reason = binding.get("stop_reason")
            if stop_reason is not None and (
                isinstance(stop_reason, bool) or not isinstance(stop_reason, (int, str))
            ):
                raise TypeError("captured VLLM binding stop_reason has an unsupported type")
            if binding.get("completion_text_sha256") != _text_sha256(responses[index]):
                raise ValueError("captured VLLM text/token binding does not match its parser text")
            if binding.get("sampled_action_token_ids_sha256") != _token_ids_sha256(token_ids[index]):
                raise ValueError("captured VLLM text/token binding does not match its original token IDs")
            for field, array_field in (
                ("finish_reason", "completion_finish_reasons"),
                ("stop_reason", "completion_stop_reasons"),
                ("completion_index", "completion_indices"),
                ("completion_class", "completion_sources"),
                ("vllm_version", "vllm_versions"),
            ):
                values = output.get(array_field)
                if not isinstance(values, list) or binding.get(field) != values[index]:
                    raise ValueError(f"captured VLLM binding differs from its {array_field} field")
    return {"status": "RAW_VLLM_TOKEN_OUTPUT_CONTRACT_PASS", "response_count": len(responses)}


__all__ = [
    "_postprocess_outputs_with_token_ids",
    "_single_engine_generate_with_raw_tokens",
    "bind_captured_output_to_request",
    "install_task159_vllm_token_capture",
    "validate_vllm_completion_binding",
    "validate_captured_output",
]
