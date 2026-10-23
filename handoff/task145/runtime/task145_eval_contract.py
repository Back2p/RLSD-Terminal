"""Versioned future-production contract for the frozen Task122 96-key plan.

This is a builder/validator contract only.  It does not launch an evaluator,
load a model, invoke a Verifier, or claim that a production GPU runner exists.
The key normalizer is imported from the accepted Task121 implementation.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any


SCHEMA = "TASK145_EVAL_RUN_V1"
EXPECTED_MANIFEST_SHA256 = "8f383867b3ed9d9e567ab74eda3b7ca36dcd17c59f3cec73dcfbef919e5770a4"
EXPECTED_PROTOCOL_SHA256 = "08e835dd042c1f168fe57d1432aaae622d757cfc1358a2525cc51460d0245596"
EXPECTED_TASK121_SOURCE_SHA256 = "ec38631e94be593b6249ae1ff756e3aeec91beb769dfe337e89ef6f0922e4d2c"
EXPECTED_TASK122_HELPER_SHA256 = "2f8d9d485003ac2f21e105434d5e9113f4b5e1bb7baf90abf60657dfaa04b7c9"
EXPECTED_TASKS = 24
EXPECTED_SLOTS_PER_TASK = 4
EXPECTED_KEYS_PER_MODEL = 96
EXPECTED_CONDITIONS = ("M0", "M3", "M2_POSTHOC_CANDIDATE")

STATUSES = {
    "TASK_SUCCESS",
    "TASK_FAILURE",
    "PARSER_FAILURE",
    "RUNTIME_FAILURE",
    "TIMEOUT",
    "INVALID_ENVIRONMENT",
    "NOT_RUN",
}
STAGES = {
    "PREFLIGHT",
    "MODEL_LOAD",
    "GENERATION",
    "PARSER",
    "ENVIRONMENT",
    "VERIFIER",
    "NOT_STARTED",
}
STATUS_STAGES = {
    "TASK_SUCCESS": {"VERIFIER"},
    "TASK_FAILURE": {"VERIFIER"},
    "PARSER_FAILURE": {"PARSER"},
    "RUNTIME_FAILURE": {"MODEL_LOAD", "GENERATION", "ENVIRONMENT", "VERIFIER"},
    "TIMEOUT": {"MODEL_LOAD", "GENERATION", "ENVIRONMENT", "VERIFIER"},
    "INVALID_ENVIRONMENT": {"PREFLIGHT", "ENVIRONMENT"},
    "NOT_RUN": {"NOT_STARTED"},
}
TERMINAL_STATUSES = {"TASK_SUCCESS", "TASK_FAILURE"}
PAIRWISE_NAMES = (
    ("M0", "M3"),
    ("M0", "M2_POSTHOC_CANDIDATE"),
    ("M3", "M2_POSTHOC_CANDIDATE"),
)


class Task145ContractError(ValueError):
    """Raised when the frozen identity or an evaluation run violates contract."""


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_sha256(value: Any) -> str:
    raw = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return sha256_bytes(raw)


def _load_task121_normalizer(repo_root: Path):
    source = repo_root / "handoff/task121/runtime/task121_posthoc_validator.py"
    if not source.is_file() or sha256_file(source) != EXPECTED_TASK121_SOURCE_SHA256:
        raise Task145ContractError("Task121 normalizer source identity mismatch")
    spec = importlib.util.spec_from_file_location("task145_pinned_task121", source)
    if spec is None or spec.loader is None:
        raise Task145ContractError("cannot import the pinned Task121 normalizer")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.normalize_key, module.Task121ValidationError


_REPO_ROOT = Path(__file__).resolve().parents[3]
_task121_normalize_key, _Task121ValidationError = _load_task121_normalizer(_REPO_ROOT)


def normalize_key(key: Any) -> tuple[str, int, int]:
    """Expose Task121's exact semantics through this versioned contract error."""
    try:
        return _task121_normalize_key(key)
    except _Task121ValidationError as exc:
        raise Task145ContractError("key violates Task121 strict normalization") from exc


def _read_json(path: Path, expected_sha256: str, label: str) -> dict[str, Any]:
    if not path.is_file() or path.is_symlink():
        raise Task145ContractError(f"{label} is absent or not a regular file")
    raw = path.read_bytes()
    if sha256_bytes(raw) != expected_sha256:
        raise Task145ContractError(f"{label} SHA256 mismatch")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task145ContractError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise Task145ContractError(f"{label} root must be an object")
    return value


def _task122_builder_source_check(repo_root: Path) -> Path:
    path = repo_root / "handoff/task122/runtime/task122_eval_key_contract.py"
    if not path.is_file() or sha256_file(path) != EXPECTED_TASK122_HELPER_SHA256:
        raise Task145ContractError("Task122 key-contract helper source identity mismatch")
    return path


def _validate_model_conditions(manifest: Mapping[str, Any]) -> list[dict[str, str]]:
    raw_conditions = manifest.get("model_conditions")
    if not isinstance(raw_conditions, list):
        raise Task145ContractError("manifest model_conditions must be a list")
    if tuple(item.get("name") for item in raw_conditions if isinstance(item, dict)) != EXPECTED_CONDITIONS:
        raise Task145ContractError("model condition identity/order mismatch")

    identities: list[dict[str, str]] = []
    for row in raw_conditions:
        if not isinstance(row, dict) or row.get("model_load_authorized") is not False:
            raise Task145ContractError("model-load authorization must remain false")
        name = row.get("name")
        model_sha = row.get("model_tree_sha256")
        role = row.get("role")
        if not isinstance(model_sha, str) or len(model_sha) != 64 or any(c not in "0123456789abcdef" for c in model_sha):
            raise Task145ContractError(f"invalid frozen model tree identity for {name}")
        if not isinstance(role, str) or not role:
            raise Task145ContractError(f"missing frozen role for {name}")
        identities.append({"name": name, "role": role, "model_tree_sha256": model_sha})

    expected_role_markers = {
        "M0": "Task83 merged-SFT initialization",
        "M3": "Task86 M2→GRPO",
        "M2_POSTHOC_CANDIDATE": "Task115 expanded-SFT post-hoc CPU-merged candidate",
    }
    for row in identities:
        if expected_role_markers[row["name"]] not in row["role"]:
            raise Task145ContractError(f"frozen model role changed for {row['name']}")
    posthoc = raw_conditions[2]
    if posthoc.get("posthoc_lineage_status") != (
        "Task115 FAILED / ONE_SHOT_CONSUMED; Task116 ARTIFACT_CANDIDATE_VERIFIED; "
        "Task117 POSTHOC_CPU_MERGE_COMPLETE"
    ):
        raise Task145ContractError("post-hoc candidate lineage boundary mismatch")
    if "not raw" not in identities[0]["role"].lower() and "not original" not in identities[0]["role"].lower():
        # Keep the historically important M0 distinction explicit in this contract.
        identities[0]["lineage_boundary"] = "Task83 merged-SFT initialization; not raw Qwen3-8B"
    else:
        identities[0]["lineage_boundary"] = "Task83 merged-SFT initialization; not raw Qwen3-8B"
    identities[1]["lineage_boundary"] = "Task86 SFT+GRPO; source evidence PARTIAL"
    identities[2]["lineage_boundary"] = "Task115 failed run; Task116 post-hoc candidate accepted; Task117 CPU merge"
    return identities


def _validate_generation_parameters(manifest: Mapping[str, Any]) -> dict[str, Any]:
    binding = manifest.get("runtime_protocol_binding")
    params = binding.get("generation_parameters") if isinstance(binding, dict) else None
    expected = {
        "horizon_turns": 8,
        "tensor_parallel_size": 4,
        "dtype": "bfloat16",
        "temperature": 0,
        "top_k": -1,
        "top_p": 1,
        "min_p": 0,
        "stop_strings": ["</command>", "</action>"],
        "include_stop_str_in_output": True,
        "max_generate_tokens_per_turn": 4096,
        "max_input_tokens": 36608,
        "max_environment_output_chars": 20000,
        "max_num_batched_tokens": 4096,
        "max_num_seqs": 4,
        "gpu_memory_utilization": 0.4,
        "trust_remote_code": False,
    }
    if params != expected:
        raise Task145ContractError("generation parameter identity differs from frozen Task122 manifest")
    return dict(params)


def load_frozen_contract(
    manifest_path: Path | None = None, protocol_path: Path | None = None
) -> dict[str, Any]:
    """Load and validate Task122's frozen manifest, protocol, key grid and identities."""
    root = _REPO_ROOT
    manifest_path = manifest_path or root / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json"
    protocol_path = protocol_path or root / "handoff/task122/TASK122_EVAL_PROTOCOL.md"
    manifest = _read_json(manifest_path, EXPECTED_MANIFEST_SHA256, "Task122 manifest")
    protocol_raw = protocol_path.read_bytes() if protocol_path.is_file() and not protocol_path.is_symlink() else b""
    if sha256_bytes(protocol_raw) != EXPECTED_PROTOCOL_SHA256:
        raise Task145ContractError("Task122 protocol SHA256 mismatch")
    helper_path = _task122_builder_source_check(root)

    if manifest.get("schema") != "TASK122_FROZEN_EVAL_MANIFEST_V1":
        raise Task145ContractError("Task122 manifest schema mismatch")
    selection = manifest.get("selection")
    plan = manifest.get("planned_evaluation")
    candidates = manifest.get("candidates")
    if not isinstance(selection, dict) or selection.get("reward_independent") is not True or selection.get("model_results_consulted") is not False:
        raise Task145ContractError("frozen reward-independent selection contract mismatch")
    if not isinstance(plan, dict) or not isinstance(candidates, list):
        raise Task145ContractError("manifest plan/candidates missing")
    if manifest.get("status") != "INDEPENDENT_POOL_NOT_READY":
        raise Task145ContractError("Task122 readiness status changed; version the contract")
    if plan.get("execution_authorized") is not False or plan.get("claim_created") is not False:
        raise Task145ContractError("Task122 must remain non-launchable")
    if len(candidates) != EXPECTED_TASKS:
        raise Task145ContractError("frozen candidate count mismatch")
    task_ids = []
    for row in candidates:
        if not isinstance(row, dict):
            raise Task145ContractError("candidate row must be an object")
        task_id = row.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise Task145ContractError("candidate task_id is invalid")
        task_ids.append(task_id)
    if len(set(task_ids)) != EXPECTED_TASKS:
        raise Task145ContractError("frozen candidate task IDs are not unique")

    slot_order = plan.get("slot_order")
    if not isinstance(slot_order, list) or len(slot_order) != EXPECTED_SLOTS_PER_TASK:
        raise Task145ContractError("frozen slot order must contain four pairs")
    pairs: list[tuple[int, int]] = []
    for pair in slot_order:
        if not isinstance(pair, list) or len(pair) != 2 or type(pair[0]) is not int or type(pair[1]) is not int:
            raise Task145ContractError("frozen seed/slot pair has invalid shape or type")
        pairs.append((pair[0], pair[1]))
    if len(set(pairs)) != EXPECTED_SLOTS_PER_TASK:
        raise Task145ContractError("frozen seed/slot pairs are not unique")

    expected_keys = [(task, seed, slot) for task in task_ids for seed, slot in pairs]
    manifest_keys_raw = plan.get("ordered_slot_keys")
    if not isinstance(manifest_keys_raw, list):
        raise Task145ContractError("manifest ordered_slot_keys missing")
    try:
        manifest_keys = [normalize_key(key) for key in manifest_keys_raw]
    except Task145ContractError as exc:
        raise Task145ContractError("manifest key violates Task121 strict normalization") from exc
    if len(expected_keys) != EXPECTED_KEYS_PER_MODEL or manifest_keys != expected_keys:
        raise Task145ContractError("manifest 96-key order differs from frozen reward-independent grid")
    if len(set(manifest_keys)) != EXPECTED_KEYS_PER_MODEL:
        raise Task145ContractError("manifest 96-key grid contains duplicates")
    if plan.get("slots_per_task") != EXPECTED_SLOTS_PER_TASK or plan.get("slots_per_model") != EXPECTED_KEYS_PER_MODEL:
        raise Task145ContractError("manifest slot-count fields mismatch")
    if plan.get("model_conditions_total") != len(EXPECTED_CONDITIONS) or plan.get("planned_total_slots") != EXPECTED_KEYS_PER_MODEL * len(EXPECTED_CONDITIONS):
        raise Task145ContractError("manifest total slot count mismatch")
    request_budget = {
        "max_generation_requests_per_slot": plan.get("max_generation_requests_per_slot"),
        "planned_upper_bound_requests_per_model": plan.get("planned_upper_bound_requests_per_model"),
        "planned_upper_bound_requests_all_models": plan.get("planned_upper_bound_requests_all_models"),
    }
    if request_budget != {
        "max_generation_requests_per_slot": 8,
        "planned_upper_bound_requests_per_model": 768,
        "planned_upper_bound_requests_all_models": 2304,
    }:
        raise Task145ContractError("frozen generation request budget mismatch")

    model_identities = _validate_model_conditions(manifest)
    generation_parameters = _validate_generation_parameters(manifest)
    return {
        "schema": "TASK145_FROZEN_INPUT_CONTRACT_V1",
        "runtime_contract_sha256": sha256_file(Path(__file__).resolve()),
        "manifest_sha256": EXPECTED_MANIFEST_SHA256,
        "protocol_sha256": EXPECTED_PROTOCOL_SHA256,
        "task121_normalizer_sha256": EXPECTED_TASK121_SOURCE_SHA256,
        "task122_key_helper_sha256": sha256_file(helper_path),
        "key_order_sha256": canonical_sha256([list(key) for key in manifest_keys]),
        "task_ids": task_ids,
        "slot_order": [list(pair) for pair in pairs],
        "ordered_keys": manifest_keys,
        "model_conditions": model_identities,
        "generation_parameters": generation_parameters,
        "request_budget": request_budget,
        "execution_authorized": False,
        "claim_created": False,
    }


def _assert_frozen_contract(contract: Mapping[str, Any]) -> None:
    """Do not let callers substitute an ad-hoc key list or model identity."""
    try:
        current = load_frozen_contract()
    except Task145ContractError:
        raise
    if dict(contract) != current:
        raise Task145ContractError("supplied contract differs from the locally frozen Task122 contract")


def _validate_outcome_fields(stage: Any, status: Any, reward: Any) -> None:
    if not isinstance(status, str) or status not in STATUSES:
        raise Task145ContractError(f"illegal outcome status: {status!r}")
    if not isinstance(stage, str) or stage not in STAGES:
        raise Task145ContractError(f"illegal evaluation stage: {stage!r}")
    if stage not in STATUS_STAGES[status]:
        raise Task145ContractError(f"stage {stage!r} is invalid for status {status!r}")
    if status == "TASK_SUCCESS":
        if type(reward) is not int or reward != 1:
            raise Task145ContractError("TASK_SUCCESS requires exact integer reward 1")
    elif status == "TASK_FAILURE":
        if type(reward) is not int or reward != 0:
            raise Task145ContractError("TASK_FAILURE requires exact integer reward 0")
    elif reward is not None:
        raise Task145ContractError(f"{status} must not be converted into a reward")


def _ordered_records(
    contract: Mapping[str, Any], records_by_condition: Mapping[str, Sequence[Mapping[str, Any]]], evidence_class: str
) -> list[dict[str, Any]]:
    if set(records_by_condition) != set(EXPECTED_CONDITIONS):
        raise Task145ContractError("builder requires exactly the three frozen model conditions")
    output: list[dict[str, Any]] = []
    model_by_name = {row["name"]: row for row in contract["model_conditions"]}
    expected_keys = contract["ordered_keys"]
    for condition in EXPECTED_CONDITIONS:
        raw_rows = records_by_condition[condition]
        if not isinstance(raw_rows, Sequence) or isinstance(raw_rows, (str, bytes)):
            raise Task145ContractError(f"records for {condition} must be an ordered sequence")
        observed_keys: list[tuple[str, int, int]] = []
        for row in raw_rows:
            if not isinstance(row, Mapping) or set(row) != {"key", "stage", "status", "reward"}:
                raise Task145ContractError("outcome input must contain exactly key/stage/status/reward")
            try:
                observed_keys.append(normalize_key(row["key"]))
            except Task145ContractError as exc:
                raise Task145ContractError("outcome key violates Task121 strict normalization") from exc
            _validate_outcome_fields(row["stage"], row["status"], row["reward"])
        if observed_keys != expected_keys:
            raise Task145ContractError(f"{condition} key sequence is missing, duplicated, reordered, or foreign")
        if len(set(observed_keys)) != EXPECTED_KEYS_PER_MODEL:
            raise Task145ContractError(f"{condition} key sequence contains duplicates")
        model_identity = model_by_name[condition]
        for key, row in zip(expected_keys, raw_rows, strict=True):
            output.append({
                "condition": condition,
                "model_tree_sha256": model_identity["model_tree_sha256"],
                "task_id": key[0],
                "seed": key[1],
                "slot": key[2],
                "stage": row["stage"],
                "status": row["status"],
                "reward": row["reward"],
                "evidence_class": evidence_class,
            })
    return output


def build_eval_run(
    contract: Mapping[str, Any],
    records_by_condition: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    run_id: str,
    evidence_class: str,
) -> dict[str, Any]:
    """Build a sealed 3×96 record envelope; does not launch or persist evaluation."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise Task145ContractError("run_id must be a non-empty string")
    _assert_frozen_contract(contract)
    if evidence_class != "SYNTHETIC":
        raise Task145ContractError("Task145 accepts synthetic records only; observed provenance is not authenticated")
    records = _ordered_records(contract, records_by_condition, evidence_class)
    payload: dict[str, Any] = {
        "schema": SCHEMA,
        "run_id": run_id,
        "evidence_class": evidence_class,
        "runtime_contract_sha256": contract["runtime_contract_sha256"],
        "manifest_sha256": contract["manifest_sha256"],
        "protocol_sha256": contract["protocol_sha256"],
        "task121_normalizer_sha256": contract["task121_normalizer_sha256"],
        "task122_key_helper_sha256": contract["task122_key_helper_sha256"],
        "key_order_sha256": contract["key_order_sha256"],
        "task_ids": list(contract["task_ids"]),
        "slot_order": list(contract["slot_order"]),
        "model_conditions": list(contract["model_conditions"]),
        "generation_parameters": dict(contract["generation_parameters"]),
        "request_budget": dict(contract["request_budget"]),
        "records": records,
    }
    payload["content_sha256"] = canonical_sha256(payload)
    return payload


def _metric_for_condition(
    condition: str, records: Sequence[Mapping[str, Any]], task_ids: Sequence[str]
) -> dict[str, Any]:
    rows = [row for row in records if row["condition"] == condition]
    statuses = Counter(row["status"] for row in rows)
    scored = [row for row in rows if row["status"] in TERMINAL_STATUSES]
    successes = sum(row["reward"] == 1 for row in scored)
    by_task: dict[str, list[int]] = defaultdict(list)
    for row in scored:
        by_task[row["task_id"]].append(row["reward"])
    complete_task_ids = [task for task in task_ids if len(by_task[task]) == EXPECTED_SLOTS_PER_TASK]
    if len(complete_task_ids) == len(task_ids):
        task_macro: float | None = sum(
            sum(by_task[task]) / EXPECTED_SLOTS_PER_TASK for task in task_ids
        ) / len(task_ids)
        task_macro_status = "COMPLETE_24_TASKS_X_4_SLOTS"
    else:
        task_macro = None
        task_macro_status = "NOT_COMPUTED_INCOMPLETE_SCORED_COVERAGE"
    return {
        "condition": condition,
        "planned_slots": EXPECTED_KEYS_PER_MODEL,
        "recorded_slots": len(rows),
        "scored_slots": len(scored),
        "successes": successes,
        "non_scored_status_counts": {status: statuses.get(status, 0) for status in sorted(STATUSES - TERMINAL_STATUSES)},
        "observed_slot_success_rate": successes / len(scored) if scored else None,
        "task_macro_success_rate": task_macro,
        "task_macro_status": task_macro_status,
        "complete_scientific_condition": len(rows) == EXPECTED_KEYS_PER_MODEL and len(scored) == EXPECTED_KEYS_PER_MODEL,
        "per_task": [
            {
                "task_id": task,
                "scored_slots": len(by_task[task]),
                "successes": sum(by_task[task]),
                "success_rate": (
                    sum(by_task[task]) / EXPECTED_SLOTS_PER_TASK
                    if len(by_task[task]) == EXPECTED_SLOTS_PER_TASK else None
                ),
            }
            for task in task_ids
        ],
    }


def _paired_summary(
    left: str, right: str, records: Sequence[Mapping[str, Any]], ordered_keys: Sequence[tuple[str, int, int]], task_ids: Sequence[str]
) -> dict[str, Any]:
    lookup = {
        (row["condition"], (row["task_id"], row["seed"], row["slot"])): row
        for row in records
    }
    cells = {"both_success": 0, "left_only_success": 0, "right_only_success": 0, "both_failure": 0}
    excluded = Counter()
    task_cells: dict[str, dict[str, int]] = {
        task: {name: 0 for name in cells} for task in task_ids
    }
    task_n: Counter[str] = Counter()
    for key in ordered_keys:
        a = lookup[(left, key)]
        b = lookup[(right, key)]
        if a["status"] not in TERMINAL_STATUSES or b["status"] not in TERMINAL_STATUSES:
            excluded[f"{a['status']}|{b['status']}"] += 1
            continue
        if a["reward"] == 1 and b["reward"] == 1:
            cell = "both_success"
        elif a["reward"] == 1 and b["reward"] == 0:
            cell = "left_only_success"
        elif a["reward"] == 0 and b["reward"] == 1:
            cell = "right_only_success"
        else:
            cell = "both_failure"
        cells[cell] += 1
        task_cells[key[0]][cell] += 1
        task_n[key[0]] += 1
    all_task_pairs_complete = all(task_n[task] == EXPECTED_SLOTS_PER_TASK for task in task_ids)
    task_macro_difference = None
    if all_task_pairs_complete:
        task_macro_difference = sum(
            (task_cells[task]["left_only_success"] - task_cells[task]["right_only_success"])
            / EXPECTED_SLOTS_PER_TASK
            for task in task_ids
        ) / len(task_ids)
    return {
        "left_condition": left,
        "right_condition": right,
        "comparable_pairs": sum(cells.values()),
        "excluded_non_scored_pairs": sum(excluded.values()),
        "excluded_status_pairs": dict(sorted(excluded.items())),
        "four_cell_counts": cells,
        "task_macro_success_difference_left_minus_right": task_macro_difference,
        "task_macro_status": "COMPLETE_24_TASKS_X_4_PAIRED_SLOTS" if all_task_pairs_complete else "NOT_COMPUTED_INCOMPLETE_PAIRED_COVERAGE",
    }


def validate_eval_run(payload: Mapping[str, Any], contract: Mapping[str, Any]) -> dict[str, Any]:
    """Validate builder output and summarize only explicitly scored outcomes."""
    if not isinstance(payload, Mapping):
        raise Task145ContractError("run payload must be an object")
    required = {
        "schema", "run_id", "evidence_class", "runtime_contract_sha256", "manifest_sha256", "protocol_sha256",
        "task121_normalizer_sha256", "task122_key_helper_sha256", "key_order_sha256",
        "task_ids", "slot_order", "model_conditions", "generation_parameters", "records", "content_sha256",
        "request_budget",
    }
    if set(payload) != required:
        raise Task145ContractError("run payload fields differ from TASK145_EVAL_RUN_V1 schema")
    content = dict(payload)
    supplied_digest = content.pop("content_sha256")
    if supplied_digest != canonical_sha256(content):
        raise Task145ContractError("run content SHA256 mismatch")
    _assert_frozen_contract(contract)
    if payload.get("evidence_class") != "SYNTHETIC":
        raise Task145ContractError("observed provenance requires an authenticated receipt pipeline")
    bound_fields = {
        "schema": SCHEMA,
        "runtime_contract_sha256": contract["runtime_contract_sha256"],
        "manifest_sha256": contract["manifest_sha256"],
        "protocol_sha256": contract["protocol_sha256"],
        "task121_normalizer_sha256": contract["task121_normalizer_sha256"],
        "task122_key_helper_sha256": contract["task122_key_helper_sha256"],
        "key_order_sha256": contract["key_order_sha256"],
        "task_ids": contract["task_ids"],
        "slot_order": contract["slot_order"],
        "model_conditions": contract["model_conditions"],
        "generation_parameters": contract["generation_parameters"],
        "request_budget": contract["request_budget"],
    }
    for field, expected in bound_fields.items():
        if payload.get(field) != expected:
            raise Task145ContractError(f"run identity mismatch for {field}")
    evidence_class = payload.get("evidence_class")
    if evidence_class != "SYNTHETIC":
        raise Task145ContractError("Task145 validator accepts synthetic records only")
    if not isinstance(payload.get("run_id"), str) or not payload["run_id"].strip():
        raise Task145ContractError("run_id must be non-empty")
    records = payload.get("records")
    if not isinstance(records, list) or len(records) != EXPECTED_KEYS_PER_MODEL * len(EXPECTED_CONDITIONS):
        raise Task145ContractError("run must contain exactly 288 condition/key records")

    expected_sequence = [
        (condition, key) for condition in EXPECTED_CONDITIONS for key in contract["ordered_keys"]
    ]
    observed_sequence: list[tuple[str, tuple[str, int, int]]] = []
    model_sha_by_name = {row["name"]: row["model_tree_sha256"] for row in contract["model_conditions"]}
    for row in records:
        expected_row_keys = {
            "condition", "model_tree_sha256", "task_id", "seed", "slot", "stage", "status", "reward", "evidence_class"
        }
        if not isinstance(row, dict) or set(row) != expected_row_keys:
            raise Task145ContractError("outcome record has missing or unexpected fields")
        condition = row["condition"]
        if condition not in EXPECTED_CONDITIONS:
            raise Task145ContractError("unknown model condition")
        if row["model_tree_sha256"] != model_sha_by_name[condition]:
            raise Task145ContractError("model tree identity mismatch")
        if row["evidence_class"] != evidence_class:
            raise Task145ContractError("record evidence_class differs from run envelope")
        try:
            key = normalize_key((row["task_id"], row["seed"], row["slot"]))
        except Task145ContractError as exc:
            raise Task145ContractError("record key violates Task121 strict normalization") from exc
        _validate_outcome_fields(row["stage"], row["status"], row["reward"])
        observed_sequence.append((condition, key))
    if observed_sequence != expected_sequence:
        raise Task145ContractError("condition/key sequence contains missing, duplicate, reordered, or foreign keys")
    if len(set(observed_sequence)) != len(expected_sequence):
        raise Task145ContractError("condition/key sequence contains duplicates")

    task_ids = contract["task_ids"]
    metrics = {
        condition: _metric_for_condition(condition, records, task_ids)
        for condition in EXPECTED_CONDITIONS
    }
    pairwise = [
        _paired_summary(left, right, records, contract["ordered_keys"], task_ids)
        for left, right in PAIRWISE_NAMES
    ]
    fully_complete = all(item["complete_scientific_condition"] for item in metrics.values())
    return {
        "schema": "TASK145_VALIDATION_RESULT_V1",
        "run_id": payload["run_id"],
        "evidence_class": evidence_class,
        "scientific_evidence_status": (
            "SYNTHETIC_PIPELINE_TEST_ONLY" if evidence_class == "SYNTHETIC"
            else "OBSERVED_DATA_NOT_AUTHORIZATION_OR_EVALUATION_COMPLETION"
        ),
        "expected_keys_per_condition": EXPECTED_KEYS_PER_MODEL,
        "recorded_records": len(records),
        "all_manifest_keys_present_once_per_condition": True,
        "fully_scored_complete_run": fully_complete,
        "metrics_by_condition": metrics,
        "paired_comparisons": pairwise,
        "claim_created": False,
        "model_loaded": False,
    }
