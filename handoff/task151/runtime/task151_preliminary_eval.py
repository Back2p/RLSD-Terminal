"""Independent two-task preliminary contract; never aliases Task145/146's 288 grid.

This module only validates a future, separately authorized pilot envelope. It
does not load models, start environments, authenticate a production signer, or
create an evaluation claim.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Mapping, Sequence


SCHEMA = "TASK151_PRELIMINARY_2TASK_PROTOCOL_V1"
RUN_SCHEMA = "TASK151_PRELIMINARY_PILOT_RUN_V1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
EXPECTED_TASK122_MANIFEST_SHA256 = "8f383867b3ed9d9e567ab74eda3b7ca36dcd17c59f3cec73dcfbef919e5770a4"
EXPECTED_TASK122_PROTOCOL_SHA256 = "08e835dd042c1f168fe57d1432aaae622d757cfc1358a2525cc51460d0245596"
EXPECTED_PILOT_PROTOCOL_FILE_SHA256 = "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611"
EXPECTED_PILOT_PROTOCOL_CANONICAL_SHA256 = "fa4f718de3fb894b6dcfd50aeac7adf671c649483350fb6a88a014d8e9222754"
TASK122_SLOT_ORDER = ((311, 0), (311, 1), (313, 0), (313, 1))
MODEL_ORDER = ("M0", "M3", "M2_POSTHOC_CANDIDATE")
NON_SCORED = {
    "PARSER_FAILURE": ({"PARSER"}, None),
    "RUNTIME_FAILURE": ({"MODEL_LOAD", "GENERATION", "ENVIRONMENT", "VERIFIER"}, None),
    "TIMEOUT": ({"MODEL_LOAD", "GENERATION", "ENVIRONMENT", "VERIFIER"}, None),
    "INVALID_ENVIRONMENT": ({"PREFLIGHT", "ENVIRONMENT"}, None),
    "NOT_RUN": ({"NOT_STARTED"}, None),
}


class Task151PilotError(ValueError):
    """Raised when the preliminary protocol or a result envelope is invalid."""


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(canonical_bytes(value))


def _read_json(path: Path) -> tuple[dict[str, Any], bytes]:
    if path.is_symlink() or not path.is_file():
        raise Task151PilotError(f"frozen JSON input missing or symlinked: {path.name}")
    raw = path.read_bytes()
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task151PilotError(f"frozen JSON input malformed: {path.name}") from exc
    if not isinstance(value, dict):
        raise Task151PilotError(f"frozen JSON root must be an object: {path.name}")
    return value, raw


def _expanded_schedule(protocol: Mapping[str, Any]) -> list[dict[str, Any]]:
    selection = protocol.get("selection")
    tasks = selection.get("task_order") if isinstance(selection, Mapping) else None
    slots = protocol.get("slot_order")
    models = protocol.get("model_condition_order")
    if (not isinstance(tasks, list) or not isinstance(slots, list)
            or not isinstance(models, list)):
        raise Task151PilotError("pilot schedule inputs are malformed")
    model_names = [row.get("name") if isinstance(row, Mapping) else None for row in models]
    if tuple(model_names) != MODEL_ORDER:
        raise Task151PilotError("pilot model condition order differs from frozen order")
    pairs: list[tuple[int, int]] = []
    for pair in slots:
        if (not isinstance(pair, list) or len(pair) != 2
                or type(pair[0]) is not int or type(pair[1]) is not int):
            raise Task151PilotError("pilot seed/slot pair has invalid shape or type")
        pairs.append((pair[0], pair[1]))
    if tuple(pairs) != TASK122_SLOT_ORDER:
        raise Task151PilotError("pilot slot order differs from Task122 frozen order")
    schedule: list[dict[str, Any]] = []
    global_slot_ordinal = 0
    for task_id in tasks:
        for seed, slot in pairs:
            offset = global_slot_ordinal % len(MODEL_ORDER)
            rotated = MODEL_ORDER[offset:] + MODEL_ORDER[:offset]
            for condition in rotated:
                schedule.append({
                    "condition": condition,
                    "task_id": task_id,
                    "seed": seed,
                    "slot": slot,
                })
            global_slot_ordinal += 1
    return schedule


def _validate_protocol_document(protocol: Mapping[str, Any]) -> None:
    selection = protocol.get("selection")
    if (protocol.get("schema") != SCHEMA
            or protocol.get("protocol_status") != "FROZEN_FOR_FUTURE_AUTHORIZATION_ONLY"
            or protocol.get("execution_authorized") is not False
            or protocol.get("claim_created") is not False
            or protocol.get("pilot_execution_authorized") is not False
            or protocol.get("model_loading_authorized") is not False
            or protocol.get("gpu_authorized") is not False
            or protocol.get("claim_creation_authorized") is not False):
        raise Task151PilotError("pilot protocol is not frozen/non-launchable or has wrong schema")
    if canonical_sha256(dict(protocol)) != EXPECTED_PILOT_PROTOCOL_CANONICAL_SHA256:
        raise Task151PilotError("pilot protocol content differs from its frozen canonical identity")
    if (not isinstance(selection, Mapping)
            or selection.get("task_order")
            != ["task_000000_77c55706", "task_000000_edfab650"]):
        raise Task151PilotError("pilot task order differs from the frozen two-task subset")
    schedule = _expanded_schedule(protocol)
    if protocol.get("execution_schedule") != schedule or len(schedule) != 24:
        raise Task151PilotError("pilot schedule differs from its frozen deterministic expansion")


def load_frozen_protocol(repo_root: Path) -> tuple[dict[str, Any], str]:
    """Load and cross-check the independent protocol against Task122/140/142."""
    root = Path(repo_root)
    protocol_path = root / "handoff/task151/config/TASK151_PRELIMINARY_2TASK_PROTOCOL_V1.json"
    protocol, protocol_raw = _read_json(protocol_path)
    manifest, manifest_raw = _read_json(root / "handoff/task122/TASK122_FROZEN_EVAL_MANIFEST.json")
    task122_protocol = root / "handoff/task122/TASK122_EVAL_PROTOCOL.md"
    if task122_protocol.is_symlink() or not task122_protocol.is_file():
        raise Task151PilotError("Task122 frozen protocol is absent or symlinked")
    if (sha256_bytes(manifest_raw) != EXPECTED_TASK122_MANIFEST_SHA256
            or sha256_bytes(task122_protocol.read_bytes()) != EXPECTED_TASK122_PROTOCOL_SHA256):
        raise Task151PilotError("Task122 frozen input identity mismatch")
    if sha256_bytes(protocol_raw) != EXPECTED_PILOT_PROTOCOL_FILE_SHA256:
        raise Task151PilotError("preliminary pilot protocol file SHA256 mismatch")
    _validate_protocol_document(protocol)
    binding = protocol.get("task122_binding")
    if (not isinstance(binding, Mapping)
            or binding.get("manifest_sha256") != EXPECTED_TASK122_MANIFEST_SHA256
            or binding.get("protocol_sha256") != EXPECTED_TASK122_PROTOCOL_SHA256
            or binding.get("original_protocol_unchanged") is not True):
        raise Task151PilotError("pilot no longer binds the unchanged Task122 protocol")

    env_results = []
    for index, result_path in ((135, "handoff/task140/TASK140_RESULT.json"),
                               (136, "handoff/task142/TASK142_RESULT.json")):
        result, result_raw = _read_json(root / result_path)
        env_results.append((index, result, sha256_bytes(result_raw)))
    env_rows = protocol.get("environments")
    if not isinstance(env_rows, list) or len(env_rows) != 2:
        raise Task151PilotError("pilot must name exactly two qualified environments")
    candidates = {row.get("ordered_index"): row for row in manifest.get("candidates", [])
                  if isinstance(row, Mapping)}
    for (index, result, result_sha), env in zip(env_results, env_rows, strict=True):
        candidate = candidates.get(index)
        if not isinstance(candidate, Mapping):
            raise Task151PilotError("pilot task is absent from the frozen Task122 candidate set")
        if index == 135:
            task_id = result.get("task")
            result_status = result.get("status")
            source_sha = result.get("identity", {}).get("task_source_tree_sha256")
            image_id = result.get("identity", {}).get("image_id")
            result_summary = result.get("identity", {}).get("runtime_identity_sha256")
            qualification_summary = result.get("server_evidence_sha256", {}).get("final_summary")
            phases = result.get("formal_phases", {})
            qualification_phases_ok = (
                isinstance(phases.get("pristine"), Mapping)
                and phases["pristine"].get("status") == "VALID_NEGATIVE"
                and type(phases["pristine"].get("reward")) is int
                and phases["pristine"].get("reward") == 0
                and isinstance(phases.get("reference"), Mapping)
                and phases["reference"].get("status") == "VALID_POSITIVE"
                and type(phases["reference"].get("reward")) is int
                and phases["reference"].get("reward") == 1
                and phases.get("reference_initial_state_matches_pristine") is True
                and phases.get("reset_01_matches_pristine") is True
                and phases.get("reset_02_matches_pristine") is True
                and result.get("claim", {}).get("status") == "CONSUMED_AND_CLOSED"
            )
            qualification = result_status
        else:
            task = result.get("task", {})
            task_id = task.get("task_id")
            result_status = result.get("status")
            source_sha = task.get("source_tree_sha256")
            image_id = task.get("docker_image_id")
            result_summary = result.get("evidence", {}).get("summary_sha256")
            qualification_summary = result_summary
            phases = result.get("phases", {})
            qualification_phases_ok = (
                phases.get("pristine", {}).get("verifier_status") == "VALID_NEGATIVE"
                and phases.get("pristine", {}).get("reward") == 0
                and phases.get("reference", {}).get("verifier_status") == "VALID_POSITIVE"
                and phases.get("reference", {}).get("reward") == 1
                and phases.get("reference_pre_action_snapshot_matches_pristine") is True
                and phases.get("reset_01_matches_pristine") is True
                and phases.get("reset_02_matches_pristine") is True
                and result.get("execution", {}).get("claim_status") == "CONSUMED_AND_CLOSED"
            )
            qualification = result_status
        if (env.get("ordered_index") != index
                or env.get("task_id") != candidate.get("task_id")
                or env.get("task_id") != task_id
                or env.get("task_source_tree_sha256") != candidate.get("environment_source", {}).get("source_tree_sha256_expected")
                or env.get("task_source_tree_sha256") != source_sha
                or env.get("verifier_sha256") != candidate.get("verifier", {}).get("sha256")
                or env.get("image_id") != image_id
                or env.get("qualification_result_sha256") != result_sha
                or env.get("qualification_status") != qualification
                or not qualification_phases_ok
                or result_status != f"TASK{140 if index == 135 else 142}_PRIMARY_ENV_QUALIFIED"):
            raise Task151PilotError(f"index{index} qualification identity differs from frozen evidence")
        if index == 135 and env.get("runtime_identity_sha256") != result_summary:
            raise Task151PilotError("index135 runtime identity differs from Task140 result")
        if env.get("qualification_summary_sha256") != qualification_summary:
            raise Task151PilotError(f"index{index} summary identity differs from qualification result")

    model_rows = protocol.get("model_condition_order")
    manifest_models = manifest.get("model_conditions")
    if not isinstance(model_rows, list) or not isinstance(manifest_models, list):
        raise Task151PilotError("pilot model identity inventory is malformed")
    if tuple(row.get("name") for row in model_rows) != MODEL_ORDER:
        raise Task151PilotError("pilot model order differs from Task145/Task122")
    for model, frozen in zip(model_rows, manifest_models, strict=True):
        if (model.get("name") != frozen.get("name")
                or model.get("frozen_tree_sha256") != frozen.get("model_tree_sha256")
                or frozen.get("model_load_authorized") is not False):
            raise Task151PilotError("pilot model identity or load-authorization boundary changed")
    frozen_params = manifest.get("runtime_protocol_binding", {}).get("generation_parameters")
    if (protocol.get("generation_parameters") != frozen_params
            or protocol.get("slot_order") != manifest.get("planned_evaluation", {}).get("slot_order")):
        raise Task151PilotError("pilot changed the Task122 frozen slot or generation protocol")
    budget = protocol.get("budget")
    if (not isinstance(budget, Mapping)
            or budget.get("slots_per_task_per_model") != 4
            or budget.get("slots_per_model") != 8
            or budget.get("model_conditions") != 3
            or budget.get("total_model_slots") != 24
            or budget.get("max_generation_requests_per_slot") != 8
            or budget.get("max_generation_requests_total") != 192
            or budget.get("retry_or_resume") is not False):
        raise Task151PilotError("pilot budget or no-retry contract is inconsistent")
    expected_schedule = _expanded_schedule(protocol)
    if protocol.get("execution_schedule") != expected_schedule:
        raise Task151PilotError("pilot execution schedule differs from its frozen deterministic rule")
    if len(expected_schedule) != 24 or len({canonical_sha256(row) for row in expected_schedule}) != 24:
        raise Task151PilotError("pilot schedule is not exactly 24 unique model/task/slot keys")
    return protocol, sha256_bytes(protocol_raw)


def _validate_result_shape(row: Any, evidence_class: str) -> None:
    if not isinstance(row, Mapping):
        raise Task151PilotError("pilot result row must be an object")
    if (not isinstance(evidence_class, str)
            or evidence_class not in {"SYNTHETIC_FIXTURE", "EXPLORATORY_UNAUTHENTICATED", "OBSERVED_AUTHENTICATED"}):
        raise Task151PilotError("unknown pilot evidence class")
    common = {"condition", "task_id", "seed", "slot", "stage", "status", "reward", "evidence_class"}
    class_fields = {
        "SYNTHETIC_FIXTURE": {"fixture_id"},
        "EXPLORATORY_UNAUTHENTICATED": {"evidence_refs"},
        "OBSERVED_AUTHENTICATED": {"evidence_refs", "auth_receipt_refs"},
    }
    expected_fields = common | class_fields.get(evidence_class, set())
    if set(row) != expected_fields or row.get("evidence_class") != evidence_class:
        raise Task151PilotError("pilot result fields/evidence class do not match their schema")
    if (row.get("condition") not in MODEL_ORDER
            or not isinstance(row.get("task_id"), str)
            or type(row.get("seed")) is not int or type(row.get("slot")) is not int):
        raise Task151PilotError("pilot result key has invalid type or value")
    status, stage, reward = row.get("status"), row.get("stage"), row.get("reward")
    if status == "TASK_SUCCESS":
        valid = stage == "VERIFIER" and type(reward) is int and reward == 1
    elif status == "TASK_FAILURE":
        valid = stage == "VERIFIER" and type(reward) is int and reward == 0
    elif isinstance(status, str) and status in NON_SCORED:
        stages, required_reward = NON_SCORED[status]
        valid = stage in stages and reward is required_reward
    else:
        valid = False
    if not valid:
        raise Task151PilotError("pilot stage/status/reward combination is invalid")

    if evidence_class == "SYNTHETIC_FIXTURE":
        if not isinstance(row.get("fixture_id"), str) or not row["fixture_id"].startswith("fixture:"):
            raise Task151PilotError("synthetic result lacks an explicitly fixture-only identity")
    else:
        refs = row.get("evidence_refs")
        if not isinstance(refs, list) or not refs:
            raise Task151PilotError("non-synthetic result lacks evidence artifact references")
        if evidence_class == "EXPLORATORY_UNAUTHENTICATED":
            if any(field in row for field in ("signature", "producer_signature", "key_id", "auth_receipt_refs")):
                raise Task151PilotError("unsigned exploratory evidence cannot claim a signature")
        else:
            auth_refs = row.get("auth_receipt_refs")
            if not isinstance(auth_refs, list) or not auth_refs:
                raise Task151PilotError("authenticated row lacks independent producer receipt references")


def _verify_artifact_refs(root: Path, refs: Any) -> None:
    if not isinstance(refs, list) or not refs:
        raise Task151PilotError("evidence reference list is empty")
    base = Path(root)
    if base.is_symlink() or not base.is_dir():
        raise Task151PilotError("evidence root must be a real directory")
    base_resolved = base.resolve(strict=True)
    seen: set[str] = set()
    for ref in refs:
        if not isinstance(ref, Mapping) or set(ref) != {"path", "sha256"}:
            raise Task151PilotError("evidence reference schema is invalid")
        rel, digest = ref.get("path"), ref.get("sha256")
        if (not isinstance(rel, str) or not rel or "\\" in rel
                or not isinstance(digest, str) or not HEX64.fullmatch(digest)):
            raise Task151PilotError("evidence path or SHA256 is invalid")
        posix = PurePosixPath(rel)
        if posix.is_absolute() or ".." in posix.parts or rel in seen:
            raise Task151PilotError("evidence path is unsafe or duplicated")
        seen.add(rel)
        path = base.joinpath(*posix.parts)
        cursor = path
        while cursor != base:
            if cursor.is_symlink():
                raise Task151PilotError("evidence path contains a symlink")
            cursor = cursor.parent
        try:
            resolved = path.resolve(strict=True)
            resolved.relative_to(base_resolved)
        except (OSError, ValueError) as exc:
            raise Task151PilotError("evidence artifact is absent or escapes its root") from exc
        if not resolved.is_file() or sha256_bytes(resolved.read_bytes()) != digest:
            raise Task151PilotError("evidence artifact bytes do not match their SHA256")


def build_pilot_run(*, protocol: Mapping[str, Any], protocol_sha256: str,
                    records: Sequence[Mapping[str, Any]], evidence_class: str,
                    artifact_root: Path | None = None,
                    authenticated_receipt_verifier: Any | None = None) -> dict[str, Any]:
    if (not isinstance(evidence_class, str)
            or evidence_class not in {"SYNTHETIC_FIXTURE", "EXPLORATORY_UNAUTHENTICATED", "OBSERVED_AUTHENTICATED"}):
        raise Task151PilotError("unknown evidence class")
    _validate_protocol_document(protocol)
    schedule = protocol.get("execution_schedule")
    if not isinstance(schedule, list) or len(schedule) != 24:
        raise Task151PilotError("frozen pilot schedule is malformed")
    if not isinstance(protocol_sha256, str) or not HEX64.fullmatch(protocol_sha256):
        raise Task151PilotError("preliminary protocol SHA256 is invalid")
    if protocol_sha256 != EXPECTED_PILOT_PROTOCOL_FILE_SHA256:
        raise Task151PilotError("preliminary protocol file identity differs from the frozen pilot")
    if len(records) != len(schedule):
        raise Task151PilotError("pilot must explicitly represent every planned key exactly once")
    checked_rows = [dict(row) for row in records]
    for expected, row in zip(schedule, checked_rows, strict=True):
        _validate_result_shape(row, evidence_class)
        key = {field: row.get(field) for field in ("condition", "task_id", "seed", "slot")}
        if key != expected:
            raise Task151PilotError("pilot result order/key differs from the frozen schedule")
        if evidence_class != "SYNTHETIC_FIXTURE":
            if artifact_root is None:
                raise Task151PilotError("non-synthetic pilot requires a controlled evidence root")
            _verify_artifact_refs(artifact_root, row["evidence_refs"])
        if evidence_class == "OBSERVED_AUTHENTICATED":
            verifier = authenticated_receipt_verifier
            if (verifier is None
                    or getattr(verifier, "trust_domain", None) != "PRODUCTION"
                    or not isinstance(getattr(verifier, "registry_sha256", None), str)
                    or not HEX64.fullmatch(verifier.registry_sha256)
                    or not callable(getattr(verifier, "verify_slot", None))
                    or verifier.verify_slot(row) is not True):
                raise Task151PilotError("no independent production receipt verifier accepted this slot")
            _verify_artifact_refs(artifact_root, row["auth_receipt_refs"])
    payload = {
        "schema": RUN_SCHEMA,
        "evidence_class": evidence_class,
        "protocol_sha256": protocol_sha256,
        "records": checked_rows,
        "execution_authorized": False,
        "claim_created": False,
        "model_loaded": False,
        "gpu_used": False,
    }
    run = {**payload, "content_sha256": canonical_sha256(payload)}
    validate_pilot_run(
        protocol=protocol, protocol_sha256=protocol_sha256, run=run,
        artifact_root=artifact_root,
        authenticated_receipt_verifier=authenticated_receipt_verifier,
    )
    return run


def validate_pilot_run(*, protocol: Mapping[str, Any], protocol_sha256: str,
                       run: Mapping[str, Any], artifact_root: Path | None = None,
                       authenticated_receipt_verifier: Any | None = None) -> dict[str, Any]:
    _validate_protocol_document(protocol)
    fields = {"schema", "evidence_class", "protocol_sha256", "records",
              "execution_authorized", "claim_created", "model_loaded", "gpu_used", "content_sha256"}
    if not isinstance(run, Mapping) or set(run) != fields:
        raise Task151PilotError("pilot run envelope fields are invalid")
    if protocol_sha256 != EXPECTED_PILOT_PROTOCOL_FILE_SHA256:
        raise Task151PilotError("pilot run is not bound to the frozen protocol file")
    payload = {key: run[key] for key in fields if key != "content_sha256"}
    if (run.get("schema") != RUN_SCHEMA
            or run.get("protocol_sha256") != protocol_sha256
            or run.get("content_sha256") != canonical_sha256(payload)
            or run.get("execution_authorized") is not False
            or run.get("claim_created") is not False
            or run.get("model_loaded") is not False
            or run.get("gpu_used") is not False):
        raise Task151PilotError("pilot envelope identity, digest, or no-execution boundary is invalid")
    records = run.get("records")
    schedule = protocol.get("execution_schedule")
    if not isinstance(records, list) or not isinstance(schedule, list) or len(records) != len(schedule):
        raise Task151PilotError("pilot closeout is incomplete; missing slots cannot be inferred")
    evidence_class = run.get("evidence_class")
    if (not isinstance(evidence_class, str)
            or evidence_class not in {"SYNTHETIC_FIXTURE", "EXPLORATORY_UNAUTHENTICATED", "OBSERVED_AUTHENTICATED"}):
        raise Task151PilotError("unknown pilot evidence class")
    for expected, row in zip(schedule, records, strict=True):
        _validate_result_shape(row, evidence_class)
        if any(row.get(field) != value for field, value in expected.items()):
            raise Task151PilotError("pilot run key/order differs from the frozen schedule")
        if evidence_class != "SYNTHETIC_FIXTURE":
            if artifact_root is None:
                raise Task151PilotError("pilot evidence root is required")
            _verify_artifact_refs(artifact_root, row["evidence_refs"])
        if evidence_class == "OBSERVED_AUTHENTICATED":
            verifier = authenticated_receipt_verifier
            if (verifier is None
                    or getattr(verifier, "trust_domain", None) != "PRODUCTION"
                    or not isinstance(getattr(verifier, "registry_sha256", None), str)
                    or not HEX64.fullmatch(verifier.registry_sha256)
                    or not callable(getattr(verifier, "verify_slot", None))
                    or verifier.verify_slot(row) is not True):
                raise Task151PilotError("no independent production receipt verifier accepted this slot")
            _verify_artifact_refs(artifact_root, row["auth_receipt_refs"])
    counts = Counter(row["status"] for row in records)
    return {"status": "PILOT_CONTRACT_VALID", "evidence_class": evidence_class,
            "record_count": len(records), "status_counts": dict(sorted(counts.items())),
            "content_sha256": run["content_sha256"],
            "claim_created": False, "model_loaded": False, "gpu_used": False}


def persist_pilot_run(path: Path, run: Mapping[str, Any]) -> str:
    """Create one immutable pilot envelope file; never overwrite an existing run."""
    target = Path(path)
    if target.is_symlink() or target.exists():
        raise Task151PilotError("pilot run output already exists or is symlinked")
    if target.parent.is_symlink() or not target.parent.is_dir():
        raise Task151PilotError("pilot run parent must be an existing real directory")
    raw = canonical_bytes(dict(run)) + b"\n"
    try:
        with target.open("xb") as handle:
            if handle.write(raw) != len(raw):
                raise OSError("short pilot run write")
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise Task151PilotError("pilot run output was created concurrently") from exc
    return sha256_bytes(raw)


def read_pilot_run(path: Path, *, protocol: Mapping[str, Any],
                   protocol_sha256: str, artifact_root: Path | None = None,
                   authenticated_receipt_verifier: Any | None = None) -> tuple[dict[str, Any], str]:
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise Task151PilotError("persisted pilot run is missing or symlinked")
    raw = target.read_bytes()
    try:
        run = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Task151PilotError("persisted pilot run is malformed JSON") from exc
    if not isinstance(run, dict):
        raise Task151PilotError("persisted pilot run root must be an object")
    validate_pilot_run(
        protocol=protocol, protocol_sha256=protocol_sha256, run=run,
        artifact_root=artifact_root,
        authenticated_receipt_verifier=authenticated_receipt_verifier,
    )
    return run, sha256_bytes(raw)


def summarize_pilot(*, protocol: Mapping[str, Any], run: Mapping[str, Any],
                    artifact_root: Path | None = None,
                    authenticated_receipt_verifier: Any | None = None) -> dict[str, Any]:
    """Produce explicitly descriptive counts; never calculate a CI for two tasks."""
    validate_pilot_run(
        protocol=protocol, protocol_sha256=str(run.get("protocol_sha256", "")),
        run=run, artifact_root=artifact_root,
        authenticated_receipt_verifier=authenticated_receipt_verifier,
    )
    records = run.get("records") if isinstance(run, Mapping) else None
    if not isinstance(records, list):
        raise Task151PilotError("pilot records are missing")
    task_ids = protocol["selection"]["task_order"]
    per_model: dict[str, Any] = {}
    for condition in MODEL_ORDER:
        model_rows = [row for row in records if row.get("condition") == condition]
        task_rates: dict[str, float | None] = {}
        for task_id in task_ids:
            rows = [row for row in model_rows if row.get("task_id") == task_id]
            scored = [row["reward"] for row in rows
                      if row.get("status") in {"TASK_SUCCESS", "TASK_FAILURE"}]
            task_rates[task_id] = (sum(scored) / 4 if len(scored) == 4 else None)
        scored_rewards = [row["reward"] for row in model_rows
                          if row.get("status") in {"TASK_SUCCESS", "TASK_FAILURE"}]
        complete_rates = [rate for rate in task_rates.values() if rate is not None]
        per_model[condition] = {
            "task_success_rates": task_rates,
            "complete_task_clusters": len(complete_rates),
            "task_equal_mean_on_complete_tasks": (
                sum(complete_rates) / len(complete_rates) if len(complete_rates) == 2 else None
            ),
            "scored_slots": len(scored_rewards),
            "successes_among_scored_slots": sum(scored_rewards),
            "non_scored_status_counts": dict(sorted(Counter(
                row["status"] for row in model_rows
                if row.get("status") not in {"TASK_SUCCESS", "TASK_FAILURE"}
            ).items())),
        }
    pairwise: list[dict[str, Any]] = []
    for left_index, left in enumerate(MODEL_ORDER):
        for right in MODEL_ORDER[left_index + 1:]:
            right_by_key = {
                (row["task_id"], row["seed"], row["slot"]): row
                for row in records if row["condition"] == right
            }
            cells = Counter()
            excluded = 0
            for row in records:
                if row["condition"] != left:
                    continue
                partner = right_by_key[(row["task_id"], row["seed"], row["slot"])]
                if row["status"] not in {"TASK_SUCCESS", "TASK_FAILURE"} or partner["status"] not in {
                        "TASK_SUCCESS", "TASK_FAILURE"}:
                    excluded += 1
                elif row["reward"] == 1 and partner["reward"] == 1:
                    cells["both_success"] += 1
                elif row["reward"] == 0 and partner["reward"] == 1:
                    cells["right_only_success"] += 1
                elif row["reward"] == 1 and partner["reward"] == 0:
                    cells["left_only_success"] += 1
                else:
                    cells["both_failure"] += 1
            pairwise.append({"left": left, "right": right,
                             "four_cell_counts": {name: cells[name] for name in (
                                 "both_success", "left_only_success", "right_only_success", "both_failure")},
                             "excluded_non_scored_pairs": excluded})
    return {
        "schema": "TASK151_PRELIMINARY_DESCRIPTIVE_SUMMARY_V1",
        "evidence_class": run.get("evidence_class"),
        "task_clusters": 2,
        "inferential_status": "DESCRIPTIVE_ONLY_TWO_TASK_CLUSTERS_NO_CI",
        "per_model": per_model,
        "paired_comparisons": pairwise,
        "claim_created": False,
        "model_loaded": False,
        "gpu_used": False,
    }
