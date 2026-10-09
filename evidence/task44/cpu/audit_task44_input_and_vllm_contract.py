#!/usr/bin/env python3
"""Read-only CPU audit of Task36 frozen rows and pinned vLLM score/sync APIs."""

from __future__ import annotations

import ast
import hashlib
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
REF = HERE.parent / "reference"
INPUT_SHA256 = "fde193e8322eae13ac10c6c668a3c4584bee5c297f40fc680a017fe956559115"
EXPECTED = {
    "task36_turn_credit_pilot_train.py": "2831532647632f8acf3a3bb67c01edd8e8f0523abf8612dd92303aed72c2a497",
    "task36_skyrl_worker.py": "d0d3b927c542094156df10dcfa54b07c1c67a06f501b187991d7d03a739fdadc",
    "task36_fsdp_strategy.py": "339cd12de3a8ff09df7f7dc189a2f891d3126eec86af1c95aa21288a06e8c568",
    "task36_fsdp_utils.py": "407d13b497c8efcb257d87489136dba085a9a9fb4585f8e377a452a3b5ede288",
    "task36_skyrl_fsdp_worker.py": "5432601e5664c372659737436597b538ba7811f9aafb287d4c8af90b26d57843",
    "task36_inference_base.py": "eddd0adc6e81569b2c6d054b1aef7950c9a27d9053a99ff8ff062e810bfe4497",
    "task36_skyrl_vllm_engine.py": "e3fb2679e482120c2fad22e277666c59135312b62b89d3c2df83a413cf86b952",
    "vllm_sampling_params.py": "d727e94b24efff566fe94665b8d8a53b015b2fc474cd6a387d67d2eb62513a7c",
    "vllm_gpu_model_runner.py": "7d4fa3a4f96897e2a3a05799946675a57d3b66c046368203d368699b76eecd2d",
    "vllm_logprobs.py": "99a8fafa38bfe178f9a45e617ad4078e59696a84533b9f75f5c77408ff7d9e04",
    "vllm_qwen3.py": "16676ff8ee23bbfc7ff02f95a30272878abe8eabb3f9d4e6d40c562c074609bd",
    "task36_training_batch.py": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "task39_input_freezer.py": "943d66b65a953d0301fa6905de6dee97af764788df6bc9a83735a38c82bfc5c2",
    "vllm_sampler.py": "9f505417bca91bb91a97121cf16f9f5fd1938d241ceecd29dc287959d6c0829a",
    "vllm_processor.py": "05c7f898361280d1386e9cbd7c1e0814d04ace64a79dce3b3a26aa9b4a69b5cb",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()


def hash_ints(values) -> str:
    return sha256_bytes(canonical_json([int(v) for v in values]))


def find_function(tree: ast.AST, name: str) -> ast.FunctionDef:
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"function not found: {name}")


def string_constants(node: ast.AST) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def main() -> None:
    checked = {}
    for name, expected in EXPECTED.items():
        actual = sha256_bytes((REF / name).read_bytes())
        if actual != expected:
            raise AssertionError(f"source hash mismatch {name}: {actual}")
        checked[name] = actual

    raw_input = (REF / "task36_first_mixed_batch.json").read_bytes()
    actual_input_hash = sha256_bytes(raw_input)
    if actual_input_hash != INPUT_SHA256:
        raise AssertionError(f"frozen input hash mismatch: {actual_input_hash}")
    batch = json.loads(raw_input)
    rows = batch["rows"]
    if batch.get("batch_rows") != 16 or len(rows) != 16:
        raise AssertionError("frozen batch is not exactly 16 rows")
    ordinals = [row["ordinal"] for row in rows]
    if ordinals != list(range(16)):
        raise AssertionError("row ordinals are not canonical 0..15 order")

    for row in rows:
        prompt = row["prompt_token_ids"]
        response = row["response_token_ids"]
        sequence = row["sequence_token_ids"]
        mask = row["loss_mask"]
        old_logp = row["old_action_log_probs"]
        for key, values in (("prompt_token_ids", prompt), ("response_token_ids", response),
                            ("sequence_token_ids", sequence), ("loss_mask", mask)):
            if hash_ints(values) != row[f"{key}_sha256"]:
                raise AssertionError(f"row {row['ordinal']} {key} hash mismatch")
        if prompt + response != sequence or len(sequence) != row["sequence_token_count"]:
            raise AssertionError(f"row {row['ordinal']} sequence is not prompt||response")
        if len(mask) != len(response) or len(old_logp) != len(response):
            raise AssertionError(f"row {row['ordinal']} action/mask/old-logp lengths differ")
        if sum(int(x) for x in mask) != row["action_token_count"]:
            raise AssertionError(f"row {row['ordinal']} action count mismatch")
        if not all(int(x) in (0, 1) for x in mask):
            raise AssertionError(f"row {row['ordinal']} loss mask is not binary")
        for index, (mask_value, logp_value) in enumerate(zip(mask, old_logp, strict=True)):
            if int(mask_value) == 1:
                if logp_value is None or not math.isfinite(float(logp_value)):
                    raise AssertionError(f"row {row['ordinal']} active old log-prob {index} is missing/non-finite")
            elif logp_value is not None:
                raise AssertionError(f"row {row['ordinal']} masked old log-prob {index} is not null")

    driver = (REF / "task36_turn_credit_pilot_train.py").read_text()
    driver_tree = ast.parse(driver)
    generation_fn = find_function(driver_tree, "_generate_with_exact_metadata")
    generation_strings = string_constants(generation_fn)
    if not {"responses", "stop_reasons", "generated_token_counts", "engine_stop_details"}.issubset(generation_strings):
        raise AssertionError("Task36 exact metadata contract changed")
    if "sampled_response_token_ids" in generation_strings or "generated_token_ids" in generation_strings:
        sampler_ids_persisted = True
    else:
        sampler_ids_persisted = False

    sampler_tree = ast.parse((REF / "vllm_sampler.py").read_text())
    compute_fn = find_function(sampler_tree, "compute_logprobs")
    compute_source = ast.unparse(compute_fn)
    prompt_runner = (REF / "vllm_gpu_model_runner.py").read_text()
    prompt_fn = ast.unparse(find_function(ast.parse(prompt_runner), "_get_prompt_logprobs_dict"))
    untempered_prompt_scores = (
        "self.model.compute_logits" in prompt_fn
        and "self.sampler.compute_logprobs(logits)" in prompt_fn
        and "temperature" not in prompt_fn
        and "temperature" not in compute_source
    )

    engine_tree = ast.parse((REF / "task36_skyrl_vllm_engine.py").read_text())
    postprocess = ast.unparse(find_function(engine_tree, "_postprocess_outputs"))
    inference_output_schema = ast.parse((REF / "task36_inference_base.py").read_text())
    output_cls = next(n for n in inference_output_schema.body if isinstance(n, ast.ClassDef) and n.name == "InferenceEngineOutput")
    output_keys = sorted(
        node.target.id
        for node in output_cls.body
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
    )
    wrapper_drops_prompt_scores = "prompt_logprobs" not in postprocess and set(output_keys) == {"responses", "stop_reasons"}

    receiver_tree = ast.parse((REF / "task36_skyrl_vllm_engine.py").read_text())
    update_weight = find_function(receiver_tree, "update_weight")
    update_weight_source = ast.unparse(update_weight)
    receiver_no_receipt = (
        "self.model_runner.model.load_weights(weights=[(name, weight)])" in update_weight_source
        and not any(isinstance(node, ast.Return) and node.value is not None for node in ast.walk(update_weight))
        and not ({"sha256", "digest", "version"} & string_constants(update_weight))
    )
    weights_manager = (REF / "weights_manager.py").read_text()
    sync_no_attestation = "broadcast_to_inference_engines" in weights_manager and "sha256" not in weights_manager and "version" not in weights_manager

    if not untempered_prompt_scores:
        raise AssertionError("expected pinned vLLM prompt-logprob path to be temperature-free")
    if not wrapper_drops_prompt_scores:
        raise AssertionError("expected pinned SkyRL output contract to omit prompt_logprobs")
    if not receiver_no_receipt or not sync_no_attestation:
        raise AssertionError("expected pinned sync path to lack receiver digest/version receipt")

    result = {
        "status": "TASK44_A2_BLOCKED_NO_TEMPERATURE_MATCHED_SCORING_OR_SYNC_RECEIPT",
        "frozen_input_sha256": actual_input_hash,
        "rows": 16,
        "row_internal_integrity": "PASS",
        "sequence_contract": "prompt_token_ids || response_token_ids == sequence_token_ids for all rows",
        "mask_old_logp_contract": "lengths and binary mask/action counts consistent for all rows",
        "historical_vllm_sampled_response_token_ids_persisted": sampler_ids_persisted,
        "historical_sample_token_identity": "UNKNOWN; this batch only certifies its stored trainer-side IDs",
        "position_and_attention_tensors_in_frozen_json": False,
        "pinned_vllm_version": "0.9.2",
        "pinned_prompt_logprobs_are_temperature_free": untempered_prompt_scores,
        "training_temperature": batch.get("original_training_profile", {}).get("temperature"),
        "skyrl_inference_output_drops_prompt_logprobs": wrapper_drops_prompt_scores,
        "receiver_actual_weight_digest_version_receipt": False,
        "weight_sync_path": "FSDP full_tensor -> generator dtype -> broadcast/update_named_weight -> vLLM load_weights; no actual receiver digest/version attestation",
        "source_sha256": checked,
        "model_generation_optimizer_critic_teacher_endpoint_counts": 0,
        "cuda_initialized": False,
        "required_next_gate": "Do not create READY or model claim; Task44 A2 not closed.",
    }
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
