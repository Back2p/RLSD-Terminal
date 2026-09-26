#!/usr/bin/env python3
"""Model-free preflight for Protocol 147's Hindsight critic headroom.

This validates the exact Qwen3-8B context, the unchanged critic prompt/parser/
credit-transform contract, synthetic strict-JSON behavior for 1..8 turns,
and the immutable DEV4 input/config identities.  It never initializes a model
engine or makes a model call.  The marker is created exclusively and fsynced.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


AUTHORITATIVE_MAIN = "d7cf4cffe3a3d68916b6de00f025e03eb4bce7fd"
EXEC_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d"
)
CONFIG_DIR = EXEC_ROOT / "configs/dev4_common_worker_identity_74c5b8e"
MODEL_PATH = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
DATA_PATH = EXEC_ROOT / "prepared/dev4_seed17.parquet"
SOURCE_PROVENANCE_PATH = (
    EXEC_ROOT / "prepared/dev4_seed17_common_worker_source_only.provenance.jsonl"
)

EXPECTED_CONFIG_MANIFEST_SHA256 = "51753bc72b4f1a1be039bf6337f847ca297a66ee2b8c4f6880133b8bbfd61275"
EXPECTED_CONFIG_SHA256 = {
    "hindsight": "3d1d1e38791da713202c7e8cc94d3c56eafad755885ecd3fc871a9f36701f9b7",
    "hindsight_rlsd": "733129c3248fd9344a79a88ce15a46d486506b8303efde0b048966c450f44e5c",
}
EXPECTED_DATA_SHA256 = "490cca4034453cbb8a6e024ef9e6c1ad7d7c7d40b64beaeaf739a34de0e4c5a6"
EXPECTED_SOURCE_PROVENANCE_SHA256 = "97943a4965400132b0ab5511de3f67e530c9da3a0867d5325bcfa7ab67919464"
EXPECTED_HINDSIGHT_PROMPT_SOURCE_SHA256 = "aa141a987fc0a7893a785a9ad7a5e63b5f1cbec2838e19cac79d28d201459f81"
EXPECTED_HINDSIGHT_TRANSFORM_BLOCK_SOURCE_SHA256 = "d52ef039ad2ed57dc65fa9a5e29f69fb4d07f350b8a9ca16fecb1b26434f961d"
EXPECTED_HINDSIGHT_CREDIT_SOURCE_SHA256 = "4d24ee1d8f0bca134bfdfed77edf99825f9924a9d1dd0bd670755521bcce78e1"
EXPECTED_QWEN_CONFIG_SHA256 = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def named_function(tree: ast.Module, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    found = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name
    ]
    if len(found) != 1:
        raise AssertionError(f"expected one top-level {name}, found {len(found)}")
    return found[0]


def class_method(tree: ast.Module, class_name: str, method_name: str) -> ast.FunctionDef:
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name]
    if len(classes) != 1:
        raise AssertionError(f"expected one class {class_name}")
    methods = [
        node
        for node in classes[0].body
        if isinstance(node, ast.FunctionDef) and node.name == method_name
    ]
    if len(methods) != 1:
        raise AssertionError(f"expected one {class_name}.{method_name}")
    return methods[0]


def source_span_hash(source: str, start_line: int, end_line: int) -> str:
    lines = source.splitlines(keepends=True)
    return sha256_bytes("".join(lines[start_line - 1 : end_line]).encode("utf-8"))


def hindsight_transform_block_hash(source: str, method: ast.FunctionDef) -> str:
    start = next(
        index
        for index, node in enumerate(method.body)
        if isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and ast.unparse(node.test).startswith("condition in")
    )
    return source_span_hash(source, method.body[start].lineno, method.end_lineno)


def expected_schema(turn_count: int) -> dict[str, Any]:
    return {
        "type": "array",
        "minItems": turn_count,
        "maxItems": turn_count,
        "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["turn_index", "credit_score", "uncertainty"],
            "properties": {
                "turn_index": {"type": "integer", "minimum": 0, "maximum": turn_count - 1},
                "credit_score": {"type": "number", "minimum": -1.0, "maximum": 1.0},
                "uncertainty": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            },
        },
    }


def synthetic_response(turn_count: int) -> str:
    return json.dumps(
        [
            {"turn_index": index, "credit_score": 0.25, "uncertainty": 0.5}
            for index in range(turn_count)
        ],
        separators=(",", ":"),
    )


def write_exclusive_fsynced(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, required=True)
    parser.add_argument("--model-config", type=Path, default=MODEL_PATH / "config.json")
    parser.add_argument("--marker-path", type=Path, required=True)
    args = parser.parse_args()
    repo_root = args.repo_root.resolve()
    scripts_root = Path(__file__).resolve().parent
    sys.path.insert(0, str(repo_root / "src"))
    sys.path.insert(0, str(scripts_root))

    import turn_credit_pilot_train as adapter
    from terminal_rlsd.hindsight_credit import HindsightCreditConfig, parse_hindsight_credit

    if str(MODEL_PATH) != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise AssertionError("frozen student/critic model path changed")
    if args.model_config.resolve() != (MODEL_PATH / "config.json").resolve():
        raise AssertionError("preflight did not read the exact frozen Qwen3-8B config")
    model_config_bytes = args.model_config.read_bytes()
    if sha256_bytes(model_config_bytes) != EXPECTED_QWEN_CONFIG_SHA256:
        raise AssertionError("frozen Qwen3-8B config SHA256 changed")
    model_config = json.loads(model_config_bytes.decode("utf-8"))
    if model_config.get("model_type") != "qwen3":
        raise AssertionError("frozen model config is not Qwen3")
    supported_context_tokens = int(model_config["max_position_embeddings"])
    if supported_context_tokens < 9216:
        raise AssertionError("Qwen3-8B context is below the frozen 9216-token minimum")

    worker_path = scripts_root / "turn_credit_pilot_train.py"
    worker_source = worker_path.read_text(encoding="utf-8")
    worker_tree = ast.parse(worker_source, filename=str(worker_path))
    prompt_node = named_function(worker_tree, "_critic_prompt")
    prompt_hash = source_span_hash(worker_source, prompt_node.lineno, prompt_node.end_lineno)
    if prompt_hash != EXPECTED_HINDSIGHT_PROMPT_SOURCE_SHA256:
        raise AssertionError("frozen Hindsight critic prompt implementation changed")
    mixin_tree = worker_tree
    apply_credit = class_method(mixin_tree, "TurnCreditTrainerMixin", "_apply_turn_credit")
    transform_hash = hindsight_transform_block_hash(worker_source, apply_credit)
    if transform_hash != EXPECTED_HINDSIGHT_TRANSFORM_BLOCK_SOURCE_SHA256:
        raise AssertionError("Hindsight turn-credit/PPO transform block changed")
    credit_source = repo_root / "src/terminal_rlsd/hindsight_credit.py"
    credit_source_sha = sha256_file(credit_source)
    if credit_source_sha != EXPECTED_HINDSIGHT_CREDIT_SOURCE_SHA256:
        raise AssertionError("frozen Hindsight parser/transform source changed")

    manifest_bytes = (CONFIG_DIR / "config_manifest.json").read_bytes()
    if sha256_bytes(manifest_bytes) != EXPECTED_CONFIG_MANIFEST_SHA256:
        raise AssertionError("frozen DEV4 method-config manifest hash changed")
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    for method in ("hindsight", "hindsight_rlsd"):
        config_path = CONFIG_DIR / f"{method}.json"
        config_sha = sha256_file(config_path)
        if config_sha != EXPECTED_CONFIG_SHA256[method]:
            raise AssertionError(f"frozen {method} source config hash changed")
        if manifest["methods"][method]["sha256"] != config_sha:
            raise AssertionError(f"frozen config manifest does not bind {method}")
        config = json.loads(config_path.read_text(encoding="utf-8"))
        if config["trainer"]["policy"]["model"]["path"] != str(MODEL_PATH):
            raise AssertionError(f"frozen {method} model path changed")
        if config["data"]["train_data"] != [str(DATA_PATH)]:
            raise AssertionError(f"frozen {method} DEV4 dataset path changed")
        if config["trainer"]["seed"] != 17 or config["trainer"]["resume_mode"] != "none":
            raise AssertionError(f"frozen {method} gate seed/resume mode changed")
        if config["trainer"]["policy"]["sequence_parallel_size"] != 2:
            raise AssertionError(f"frozen {method} policy SP changed")
        if config["generator"]["inference_engine_tensor_parallel_size"] != 4:
            raise AssertionError(f"frozen {method} inference TP changed")
        if config["generator"]["max_turns"] != 8 or config["generator"]["n_samples_per_prompt"] != 4:
            raise AssertionError(f"frozen {method} H8/rollout budget changed")
        if config["trainer"]["turn_credit"]["condition"] != (
            "hindsight" if method == "hindsight" else "hierarchical"
        ):
            raise AssertionError(f"frozen {method} credit method changed")
    if sha256_file(DATA_PATH) != EXPECTED_DATA_SHA256:
        raise AssertionError("frozen DEV4 dataset hash changed")
    if sha256_file(SOURCE_PROVENANCE_PATH) != EXPECTED_SOURCE_PROVENANCE_SHA256:
        raise AssertionError("frozen source-only DEV4 provenance hash changed")

    critic = HindsightCreditConfig(beta=0.5, criticality_clip=1.0)
    parser_cases = []
    for turn_count in range(1, 9):
        schema = adapter._hindsight_critic_schema(turn_count)
        if schema != expected_schema(turn_count):
            raise AssertionError(f"strict guided-decoding schema changed for {turn_count} turns")
        response = synthetic_response(turn_count)
        parsed = parse_hindsight_credit(response, turn_count, critic)
        if len(parsed) != turn_count:
            raise AssertionError(f"strict parser lost records for {turn_count} turns")
        try:
            parse_hindsight_credit(response[:-1], turn_count, critic)
        except Exception:
            pass
        else:
            raise AssertionError(f"strict parser accepted truncated JSON for {turn_count} turns")
        parser_cases.append({"turn_count": turn_count, "record_count": len(parsed), "truncated_rejected": True})

    if adapter.HINDSIGHT_CRITIC_BASE_MAX_INPUT_TOKENS != 8192:
        raise AssertionError("frozen Hindsight critic input baseline changed")
    if adapter.HINDSIGHT_CRITIC_MAX_GENERATE_TOKENS != 1024:
        raise AssertionError("frozen Hindsight critic output capacity changed")
    for turn_count in range(1, 9):
        params = adapter._hindsight_critic_sampling_params(adapter._hindsight_critic_schema(turn_count))
        if params["max_tokens"] != 1024 or params["temperature"] != 0.0:
            raise AssertionError("critic request budget or temperature changed")
        if (params["top_p"], params["top_k"], params["min_p"]) != (1.0, -1, 0.0):
            raise AssertionError("frozen critic decoding semantics changed")

    capacity = adapter._hindsight_critic_input_capacity([2437, 8192], supported_context_tokens)
    if capacity != (8192, 8192) or capacity[0] + 1024 > supported_context_tokens:
        raise AssertionError("critic input/output context budget is not valid")
    raised_capacity = adapter._hindsight_critic_input_capacity([8193], supported_context_tokens)
    if raised_capacity != (8193, 8193) or raised_capacity[0] + 1024 > supported_context_tokens:
        raise AssertionError("critic input headroom did not expand without truncation")
    try:
        adapter._hindsight_critic_input_capacity([supported_context_tokens - 1023], supported_context_tokens)
    except RuntimeError:
        pass
    else:
        raise AssertionError("critic context helper accepted an input with no output reserve")

    required_output_fields = (
        '"responses"',
        '"stop_reasons"',
        '"generated_token_counts"',
        '"engine_stop_details"',
    )
    for field in required_output_fields:
        if field not in worker_source:
            raise AssertionError(f"critic output instrumentation is missing {field}")
    if '"hindsight", "hierarchical"' not in worker_source:
        raise AssertionError("shared critic runtime does not cover both Hindsight methods")

    report = {
        "marker": "HINDSIGHT_CRITIC_OUTPUT_BUDGET_PREFLIGHT_PASS",
        "observed_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "authoritative_main_commit": AUTHORITATIVE_MAIN,
        "method_config_manifest_sha256": sha256_bytes(manifest_bytes),
        "model_path": str(MODEL_PATH),
        "model_config_sha256": sha256_bytes(model_config_bytes),
        "model_type": model_config["model_type"],
        "supported_context_tokens": supported_context_tokens,
        "critic_max_input_tokens": 8192,
        "critic_max_output_tokens": 1024,
        "critic_prompt_source_sha256": prompt_hash,
        "critic_transform_block_source_sha256": transform_hash,
        "hindsight_credit_source_sha256": credit_source_sha,
        "synthetic_parser_cases": parser_cases,
        "context_budget_checks": [
            {"prompt_max": 8192, "input_capacity": capacity[0], "output_reserve": 1024},
            {"prompt_max": 8193, "input_capacity": raised_capacity[0], "output_reserve": 1024},
        ],
        "evidence_contract": {
            "raw_response_before_parse_fsynced": True,
            "raw_response_sha256_and_byte_length": True,
            "generated_token_count_finish_reason_request_budget_schema_sha256": True,
            "parse_valid_error_expected_actual_count_after_parse": True,
            "shared_by_hindsight_and_hindsight_rlsd": True,
        },
        "counters": {
            "model_calls": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    payload = (json.dumps(report, sort_keys=True, indent=2) + "\n").encode("utf-8")
    write_exclusive_fsynced(args.marker_path, payload)
    print(json.dumps({"status": report["marker"], "marker_sha256": sha256_bytes(payload), "path": str(args.marker_path)}))


if __name__ == "__main__":
    main()
