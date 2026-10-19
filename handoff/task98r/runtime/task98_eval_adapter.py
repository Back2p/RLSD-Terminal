"""Model-free Task98 DEV40 adapter and persisted resource preflight."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import stat
import time
from pathlib import Path
from typing import Any, Mapping

from task98_identity import sha256_file

DEV40_MANIFEST_SHA256 = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
EVALUATOR_CORE_SHA256 = "bc0c990c4da9c7eeb97e2ebcbacba3760f8555180281b4ab3cb47764ad9bb272"
EVALUATOR_ADAPTER_SHA256 = "76931fd558b4a55fd37adaeefa73e56ef7229874011606a12987843c63a2cdf2"
DISK_GUARD_BYTES = 68_719_476_736
CORE_SOURCE_DISK_GUARD_BYTES = 1_100_000_000_000
EVALUATOR_RESERVE_BYTES = 128 * 1024**3
M0_TREE_BYTES = 16_397_432_912
EXPECTED_CHAIN_EXPORT_BYTES = 2 * M0_TREE_BYTES  # retained merged M2' + final GRPO export
PREFLIGHT_MAX_AGE_SECONDS = 1800


def _require_exact_int(value: Any, label: str, *, minimum: int = 0) -> int:
    # bool is an int subclass; accepting it here weakens JSON evidence checks.
    if type(value) is not int or value < minimum:
        raise ValueError(f"Task98 {label} must be an integer >= {minimum}")
    return value


def _require_finite_timestamp(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Task98 {label} must be a finite timestamp")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"Task98 {label} must be a finite timestamp")
    return result


def _read_regular_file(path: Path) -> bytes:
    """Read and hash the same opened regular file; reject symlinks and races."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(Path(path), flags)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("Task98 persisted evaluator preflight must be a regular file")
        chunks = []
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                return b"".join(chunks)
            chunks.append(chunk)
    finally:
        os.close(fd)


def _integer_expression(node: ast.AST) -> int:
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.BinOp):
        left, right = _integer_expression(node.left), _integer_expression(node.right)
        if isinstance(node.op, ast.Add): return left + right
        if isinstance(node.op, ast.Sub): return left - right
        if isinstance(node.op, ast.Mult): return left * right
        if isinstance(node.op, ast.FloorDiv): return left // right
        if isinstance(node.op, ast.Pow): return left ** right
    raise ValueError("disk guard expression is not a safe integer expression")


def extract_core_source_guard(evaluator_core_path: Path) -> int:
    """Read the pinned core's original guard without importing its runtime."""
    tree = ast.parse(Path(evaluator_core_path).read_text(encoding="utf-8"))
    values = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "DISK_GUARD_BYTES"
                for target in node.targets):
            values.append(_integer_expression(node.value))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) \
                and node.target.id == "DISK_GUARD_BYTES" and node.value is not None:
            values.append(_integer_expression(node.value))
    if len(values) != 1 or not isinstance(values[0], int):
        raise ValueError("pinned evaluator must define exactly one literal DISK_GUARD_BYTES")
    if values[0] != CORE_SOURCE_DISK_GUARD_BYTES:
        raise ValueError("pinned evaluator core source guard differs from frozen identity")
    return values[0]


def extract_effective_guard_from_adapter(evaluator_adapter_path: Path) -> int:
    """Verify the exact Task86 adapter overrides the N20 core guard before run_base."""
    tree = ast.parse(Path(evaluator_adapter_path).read_text(encoding="utf-8"))
    guard_values = []
    override_lines = []
    run_lines = []
    expected_core_hashes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "TASK86_EVAL_DISK_GUARD_BYTES":
                    guard_values.append(_integer_expression(node.value))
                if (isinstance(target, ast.Attribute) and target.attr == "DISK_GUARD_BYTES"
                        and isinstance(target.value, ast.Name) and target.value.id == "core"):
                    if not (isinstance(node.value, ast.Name)
                            and node.value.id == "TASK86_EVAL_DISK_GUARD_BYTES"):
                        raise ValueError("Task86 adapter core guard override is not the pinned constant")
                    override_lines.append(node.lineno)
                if isinstance(target, ast.Name) and target.id == "EXPECTED_N20_EVAL_CORE_SHA256":
                    expected_core_hashes.append(ast.literal_eval(node.value))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "core" \
                and node.func.attr == "run_base":
            run_lines.append(node.lineno)
    if guard_values != [DISK_GUARD_BYTES]:
        raise ValueError("Task86 adapter does not define the frozen 64 GiB effective guard")
    if expected_core_hashes != [EVALUATOR_CORE_SHA256]:
        raise ValueError("Task86 adapter is not bound to the pinned evaluator core SHA256")
    if len(override_lines) != 1 or len(run_lines) != 1 or override_lines[0] >= run_lines[0]:
        raise ValueError("Task86 adapter does not set core.DISK_GUARD_BYTES before core.run_base")
    return guard_values[0]


def validate_dev40(manifest_path: Path, evaluator_core_path: Path,
                   evaluator_adapter_path: Path) -> dict[str, Any]:
    manifest_file = Path(manifest_path)
    evaluator_file = Path(evaluator_core_path)
    adapter_file = Path(evaluator_adapter_path)
    manifest_sha = sha256_file(manifest_file)
    evaluator_sha = sha256_file(evaluator_file)
    adapter_sha = sha256_file(adapter_file)
    if manifest_sha != DEV40_MANIFEST_SHA256:
        raise ValueError("Task98 DEV40 manifest hash mismatch")
    if evaluator_sha != EVALUATOR_CORE_SHA256:
        raise ValueError("Task98 frozen evaluator core hash mismatch")
    if adapter_sha != EVALUATOR_ADAPTER_SHA256:
        raise ValueError("Task98 frozen evaluator adapter hash mismatch")
    core_source_guard = extract_core_source_guard(evaluator_file)
    runtime_guard = extract_effective_guard_from_adapter(adapter_file)
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    entries = manifest.get("entries")
    if not isinstance(entries, list) or len(entries) != 40:
        raise ValueError("Task98 DEV manifest must contain exactly 40 frozen slots")
    keys = []
    for entry in entries:
        task = str(entry.get("task_id", ""))
        seed = entry.get("eval_seed", entry.get("seed"))
        slot = entry.get("eval_slot", entry.get("slot"))
        if not task or seed is None or slot is None:
            raise ValueError("Task98 DEV40 row lacks task/seed/slot identity")
        keys.append((task, int(seed), int(slot)))
    if len(set(keys)) != 40:
        raise ValueError("Task98 DEV40 manifest contains duplicate paired slots")
    return {
        "manifest_sha256": manifest_sha,
        "evaluator_core_sha256": evaluator_sha,
        "evaluator_adapter_sha256": adapter_sha,
        "runtime_disk_guard_bytes": runtime_guard,
        "core_source_disk_guard_bytes": core_source_guard,
        "entries": len(entries),
        "unique_slots": len(set(keys)),
        "task_count": len({key[0] for key in keys}),
    }


def current_free_bytes(path: Path) -> int:
    stat = os.statvfs(Path(path))
    return int(stat.f_bavail * stat.f_frsize)


def _evaluation_target_filesystem(evaluation_output_root: Path) -> dict[str, Any]:
    """Resolve the exact future output root and filesystem that will hold it."""
    requested = Path(evaluation_output_root)
    if not requested.is_absolute():
        raise ValueError("Task98 evaluation output root must be absolute")
    canonical = Path(os.path.realpath(os.path.normpath(str(requested))))
    if canonical.exists():
        raise FileExistsError("Task98 evaluation output root already exists")
    anchor = canonical
    while not anchor.exists():
        parent = anchor.parent
        if parent == anchor:
            raise ValueError("Task98 evaluation output root has no existing filesystem ancestor")
        anchor = parent
    if anchor.is_symlink() or not anchor.is_dir():
        raise ValueError("Task98 evaluation output ancestor must be a real directory")
    device = os.stat(anchor, follow_symlinks=False)
    vfs = os.statvfs(anchor)
    fsid = getattr(vfs, "f_fsid", None)
    if fsid is not None:
        fsid = int(fsid)
    return {
        "evaluation_output_root": str(canonical),
        "filesystem_anchor_path": str(anchor.resolve()),
        "target_filesystem_device_id": int(device.st_dev),
        "target_filesystem_id": fsid,
        "free_bytes": current_free_bytes(anchor),
    }


def build_resource_preflight(*, manifest_identity: Mapping[str, Any],
                             evaluation_output_root: Path,
                             expected_export_bytes: int = EXPECTED_CHAIN_EXPORT_BYTES,
                             reserve_bytes: int = EVALUATOR_RESERVE_BYTES,
                             generated_unix: float | None = None) -> dict[str, Any]:
    if manifest_identity.get("manifest_sha256") != DEV40_MANIFEST_SHA256:
        raise ValueError("Task98 disk preflight lacks the frozen DEV40 identity")
    if manifest_identity.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256:
        raise ValueError("Task98 disk preflight lacks the frozen evaluator identity")
    if manifest_identity.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256:
        raise ValueError("Task98 disk preflight lacks the frozen evaluator adapter identity")
    if type(manifest_identity.get("runtime_disk_guard_bytes")) is not int \
            or manifest_identity["runtime_disk_guard_bytes"] != DISK_GUARD_BYTES:
        raise ValueError("Task98 disk preflight lacks the literal runtime evaluator guard")
    if type(manifest_identity.get("core_source_disk_guard_bytes")) is not int \
            or manifest_identity["core_source_disk_guard_bytes"] != CORE_SOURCE_DISK_GUARD_BYTES:
        raise ValueError("Task98 disk preflight lacks the pinned core source guard identity")
    target_fs = _evaluation_target_filesystem(evaluation_output_root)
    free_bytes = _require_exact_int(target_fs["free_bytes"], "available disk bytes")
    if (type(expected_export_bytes) is not int
            or expected_export_bytes != EXPECTED_CHAIN_EXPORT_BYTES):
        raise ValueError("Task98 export budget differs from the frozen two-export estimate")
    if type(reserve_bytes) is not int or reserve_bytes != EVALUATOR_RESERVE_BYTES:
        raise ValueError("Task98 evaluator reserve differs from the frozen 128 GiB budget")
    generated = _require_finite_timestamp(
        time.time() if generated_unix is None else generated_unix,
        "resource preflight generation time",
    )
    for field, expected in (("entries", 40), ("unique_slots", 40), ("task_count", 10)):
        _require_exact_int(manifest_identity.get(field), f"DEV40 {field}", minimum=1)
        if manifest_identity[field] != expected:
            raise ValueError(f"Task98 resource preflight DEV40 {field} differs from frozen identity")
    projected = free_bytes - EXPECTED_CHAIN_EXPORT_BYTES - EVALUATOR_RESERVE_BYTES
    if projected < DISK_GUARD_BYTES:
        raise OSError("Task98 projected free bytes fall below the evaluator's 64 GiB guard")
    return {
        "schema": "task98_eval_resource_preflight_v2",
        "status": "TASK98R_EVAL_RESOURCE_PREFLIGHT_PASS",
        "generated_unix": generated,
        "dev40_manifest_sha256": DEV40_MANIFEST_SHA256,
        "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
        "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        "evaluation_output_root": target_fs["evaluation_output_root"],
        "filesystem_anchor_path": target_fs["filesystem_anchor_path"],
        "target_filesystem_device_id": target_fs["target_filesystem_device_id"],
        "target_filesystem_id": target_fs["target_filesystem_id"],
        "dev40_entries": int(manifest_identity["entries"]),
        "dev40_unique_slots": int(manifest_identity["unique_slots"]),
        "dev40_task_count": int(manifest_identity["task_count"]),
        "free_bytes": free_bytes,
        "expected_export_bytes": EXPECTED_CHAIN_EXPORT_BYTES,
        "reserve_bytes": EVALUATOR_RESERVE_BYTES,
        "projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "core_source_disk_guard_bytes": CORE_SOURCE_DISK_GUARD_BYTES,
        "model_identity": "PENDING_FUTURE_TASK98_M2PRIME_AND_GRPO_RECEIPTS",
        "model_calls": 0,
        "model_loads": 0,
        "generation": 0,
        "optimizer_updates": 0,
        "evaluation": 0,
    }


def persist_preflight(path: Path, record: Mapping[str, Any]) -> str:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = (json.dumps(dict(record), sort_keys=True, indent=2) + "\n").encode("utf-8")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(payload).hexdigest()


def validate_persisted_preflight(path: Path, *, evaluation_output_root: Path,
                                 now_unix: float | None = None) -> dict[str, Any]:
    preflight_path = Path(path)
    payload = _read_regular_file(preflight_path)
    try:
        record = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Task98 persisted evaluator preflight is not valid UTF-8 JSON") from exc
    if not isinstance(record, dict):
        raise ValueError("Task98 persisted evaluator preflight must be a JSON object")
    now = _require_finite_timestamp(time.time() if now_unix is None else now_unix,
                                    "validation time")
    if record.get("status") != "TASK98R_EVAL_RESOURCE_PREFLIGHT_PASS":
        raise ValueError("Task98 persisted evaluator preflight is not PASS")
    if record.get("schema") != "task98_eval_resource_preflight_v2":
        raise ValueError("Task98 persisted evaluator preflight schema mismatch")
    if record.get("dev40_manifest_sha256") != DEV40_MANIFEST_SHA256:
        raise ValueError("Task98 persisted evaluator preflight manifest mismatch")
    if record.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256:
        raise ValueError("Task98 persisted evaluator preflight core mismatch")
    if record.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256:
        raise ValueError("Task98 persisted evaluator preflight adapter mismatch")
    if type(record.get("disk_guard_bytes")) is not int or record["disk_guard_bytes"] != DISK_GUARD_BYTES:
        raise ValueError("Task98 persisted evaluator preflight runtime guard mismatch")
    if (type(record.get("core_source_disk_guard_bytes")) is not int
            or record["core_source_disk_guard_bytes"] != CORE_SOURCE_DISK_GUARD_BYTES):
        raise ValueError("Task98 persisted evaluator preflight source guard mismatch")
    generated = _require_finite_timestamp(record.get("generated_unix"),
                                          "persisted generation time")
    age = now - generated
    if age < 0:
        raise ValueError("Task98 persisted resource preflight timestamp is in the future")
    if age > PREFLIGHT_MAX_AGE_SECONDS:
        raise ValueError("Task98 persisted resource preflight is stale")
    expected_export = _require_exact_int(record.get("expected_export_bytes"),
                                         "persisted export budget", minimum=1)
    reserve = _require_exact_int(record.get("reserve_bytes"),
                                 "persisted evaluator reserve")
    if expected_export != EXPECTED_CHAIN_EXPORT_BYTES:
        raise ValueError("Task98 persisted export budget differs from the frozen estimate")
    if reserve != EVALUATOR_RESERVE_BYTES:
        raise ValueError("Task98 persisted evaluator reserve differs from the frozen budget")
    target_fs = _evaluation_target_filesystem(evaluation_output_root)
    if record.get("evaluation_output_root") != target_fs["evaluation_output_root"]:
        raise ValueError("Task98 evaluation output root differs from the persisted preflight target")
    if record.get("filesystem_anchor_path") != target_fs["filesystem_anchor_path"]:
        raise ValueError("Task98 evaluation filesystem anchor differs from persisted preflight")
    if (type(record.get("target_filesystem_device_id")) is not int
            or record["target_filesystem_device_id"] != target_fs["target_filesystem_device_id"]):
        raise ValueError("Task98 evaluation target filesystem device differs from persisted preflight")
    if ("target_filesystem_id" not in record
            or record.get("target_filesystem_id") != target_fs["target_filesystem_id"]):
        raise ValueError("Task98 evaluation target filesystem ID differs from persisted preflight")
    current_free = _require_exact_int(
        target_fs["free_bytes"], "current target filesystem free bytes")
    recorded_free = _require_exact_int(record.get("free_bytes"),
                                       "persisted free bytes")
    projected = _require_exact_int(record.get("projected_free_bytes"),
                                   "persisted projected free bytes")
    needed = DISK_GUARD_BYTES + EXPECTED_CHAIN_EXPORT_BYTES + EVALUATOR_RESERVE_BYTES
    if current_free < needed or recorded_free < needed:
        raise OSError("Task98 current or persisted disk free bytes fail the export+reserve+guard check")
    if projected != recorded_free - EXPECTED_CHAIN_EXPORT_BYTES - EVALUATOR_RESERVE_BYTES:
        raise ValueError("Task98 persisted resource projection was altered")
    for field, expected in (("dev40_entries", 40), ("dev40_unique_slots", 40),
                            ("dev40_task_count", 10)):
        _require_exact_int(record.get(field), f"persisted {field}", minimum=1)
        if record[field] != expected:
            raise ValueError(f"Task98 persisted evaluator preflight {field} mismatch")
    if record.get("model_identity") != "PENDING_FUTURE_TASK98_M2PRIME_AND_GRPO_RECEIPTS":
        raise ValueError("Task98 persisted evaluator preflight model identity marker mismatch")
    for counter in ("model_calls", "model_loads", "generation", "optimizer_updates", "evaluation"):
        if _require_exact_int(record.get(counter), f"preflight {counter}") != 0:
            raise ValueError(f"Task98 model-free resource preflight has nonzero counter: {counter}")
    record["persisted_file_sha256"] = hashlib.sha256(payload).hexdigest()
    record["current_free_bytes"] = current_free
    return record


def build_evaluation_plan(*, model_role: str, model_root: str,
                          model_tree_sha256: str, model_config_sha256: str,
                          model_receipt_sha256: str, dev_identity: Mapping[str, Any],
                          preflight_path: Path, evaluation_output_root: Path,
                          expected_preflight_sha256: str,
                          previous_grpo_receipt: Mapping[str, Any],
                          model_receipt_path: Path | None = None,
                          model_config_path: Path | None = None) -> dict[str, Any]:
    from task98_identity import canonical_sha
    from task98_provenance import (
        validate_evaluation_model_binding, validate_grpo_completion_receipt,
    )

    if model_role not in {"M0", "TASK98_M2_PRIME", "TASK98_GRPO_FINAL"}:
        raise ValueError("Task98 evaluation model role is not authorized by the frozen plan")
    grpo_identity = validate_grpo_completion_receipt(previous_grpo_receipt)
    validate_evaluation_model_binding(
        model_role=model_role,
        model_root=model_root,
        model_tree_sha256=model_tree_sha256,
        model_config_sha256=model_config_sha256,
        model_receipt_sha256=model_receipt_sha256,
        grpo_identity=grpo_identity,
        model_receipt_path=model_receipt_path,
        model_config_path=model_config_path,
    )
    if (dev_identity.get("manifest_sha256") != DEV40_MANIFEST_SHA256
            or dev_identity.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256
            or dev_identity.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256):
        raise ValueError("Task98 evaluation plan is not bound to frozen DEV40/evaluator")
    if (not isinstance(expected_preflight_sha256, str)
            or len(expected_preflight_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in expected_preflight_sha256)):
        raise ValueError("Task98 evaluation plan requires a valid expected preflight file SHA256")
    if not Path(preflight_path).is_absolute() or not Path(evaluation_output_root).is_absolute():
        raise ValueError("Task98 evaluation plan requires absolute preflight and output paths")
    validated = validate_persisted_preflight(
        preflight_path, evaluation_output_root=evaluation_output_root)
    live_free = validated["current_free_bytes"]
    persisted_sha = validated["persisted_file_sha256"]
    if persisted_sha != expected_preflight_sha256:
        raise ValueError("Task98 evaluation plan preflight file hash differs from its bound digest")
    for label, value in (("model_tree_sha256", model_tree_sha256),
                         ("model_config_sha256", model_config_sha256),
                         ("model_receipt_sha256", model_receipt_sha256)):
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError(f"Task98 evaluation model identity invalid: {label}")
    return {
        "schema": "task98_eval_plan_v2",
        "model_role": model_role,
        "model_root": str(model_root),
        "model_tree_sha256": model_tree_sha256,
        "model_config_sha256": model_config_sha256,
        "model_receipt_sha256": model_receipt_sha256,
        "model_receipt_path": (str(Path(model_receipt_path).resolve())
                                if model_receipt_path is not None else None),
        "model_config_path": (str(Path(model_config_path).resolve())
                              if model_config_path is not None else None),
        "dev40_manifest_sha256": DEV40_MANIFEST_SHA256,
        "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
        "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        "evaluation_output_root": validated["evaluation_output_root"],
        "filesystem_anchor_path": validated["filesystem_anchor_path"],
        "target_filesystem_device_id": validated["target_filesystem_device_id"],
        "target_filesystem_id": validated["target_filesystem_id"],
        "previous_grpo_receipt_sha256": canonical_sha(dict(previous_grpo_receipt)),
        "resource_preflight_path": str(Path(preflight_path).resolve()),
        "resource_preflight_sha256": persisted_sha,
        "resource_preflight_validated_free_bytes": live_free,
        "optimizer_updates": 0,
        "generation": 0,
        "evaluation_dispatch": False,
    }


def validate_evaluation_plan(plan: Mapping[str, Any], *,
                             previous_grpo_receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Revalidate a persisted-plan candidate against its GRPO and DEV40 parents."""
    from task98_identity import canonical_sha
    from task98_provenance import (
        validate_evaluation_model_binding, validate_grpo_completion_receipt,
    )

    if plan.get("schema") != "task98_eval_plan_v2":
        raise ValueError("Task98 evaluation plan schema mismatch")
    if (type(plan.get("optimizer_updates")) is not int or plan["optimizer_updates"] != 0
            or type(plan.get("generation")) is not int or plan["generation"] != 0
            or plan.get("evaluation_dispatch") is not False):
        raise ValueError("Task98 evaluation plan must remain model-free and undispatched")
    grpo_identity = validate_grpo_completion_receipt(previous_grpo_receipt)
    if plan.get("previous_grpo_receipt_sha256") != canonical_sha(dict(previous_grpo_receipt)):
        raise ValueError("Task98 evaluation plan is not bound to this GRPO completion receipt")
    for field, expected in (("dev40_manifest_sha256", DEV40_MANIFEST_SHA256),
                            ("evaluator_core_sha256", EVALUATOR_CORE_SHA256),
                            ("evaluator_adapter_sha256", EVALUATOR_ADAPTER_SHA256)):
        if plan.get(field) != expected:
            raise ValueError(f"Task98 evaluation plan has the wrong {field}")
    validate_evaluation_model_binding(
        model_role=str(plan.get("model_role", "")),
        model_root=str(plan.get("model_root", "")),
        model_tree_sha256=str(plan.get("model_tree_sha256", "")),
        model_config_sha256=str(plan.get("model_config_sha256", "")),
        model_receipt_sha256=str(plan.get("model_receipt_sha256", "")),
        grpo_identity=grpo_identity,
        model_receipt_path=(Path(str(plan["model_receipt_path"]))
                            if plan.get("model_receipt_path") is not None else None),
        model_config_path=(Path(str(plan["model_config_path"]))
                           if plan.get("model_config_path") is not None else None),
    )
    preflight_path = Path(str(plan.get("resource_preflight_path", "")))
    output_root = Path(str(plan.get("evaluation_output_root", "")))
    expected_sha = plan.get("resource_preflight_sha256")
    if not preflight_path.is_absolute() or not output_root.is_absolute():
        raise ValueError("Task98 evaluation plan must bind absolute preflight and output paths")
    if (not isinstance(expected_sha, str) or len(expected_sha) != 64
            or any(ch not in "0123456789abcdef" for ch in expected_sha)):
        raise ValueError("Task98 evaluation plan lacks the bound preflight SHA256")
    validated = validate_persisted_preflight(
        preflight_path, evaluation_output_root=output_root)
    if validated["persisted_file_sha256"] != expected_sha:
        raise ValueError("Task98 evaluation plan preflight hash differs from the persisted file")
    if type(plan.get("target_filesystem_device_id")) is not int:
        raise ValueError("Task98 evaluation plan target device identity must be an integer")
    if (plan.get("target_filesystem_id") is not None
            and type(plan.get("target_filesystem_id")) is not int):
        raise ValueError("Task98 evaluation plan filesystem ID must be an integer or null")
    for field in ("evaluation_output_root", "filesystem_anchor_path",
                  "target_filesystem_device_id", "target_filesystem_id"):
        if plan.get(field) != validated[field]:
            raise ValueError(f"Task98 evaluation plan target filesystem binding mismatch: {field}")
    if validated["dev40_manifest_sha256"] != plan["dev40_manifest_sha256"]:
        raise ValueError("Task98 evaluation plan DEV40 identity differs from persisted preflight")
    if validated["evaluator_core_sha256"] != plan["evaluator_core_sha256"]:
        raise ValueError("Task98 evaluation plan evaluator identity differs from persisted preflight")
    if validated["evaluator_adapter_sha256"] != plan["evaluator_adapter_sha256"]:
        raise ValueError("Task98 evaluation plan adapter identity differs from persisted preflight")
    return {**dict(plan), "current_target_free_bytes": validated["current_free_bytes"]}


def _canonical_json_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _canonical_regular_path(path_value: Any, label: str) -> Path:
    path = Path(str(path_value))
    if (not path.is_absolute() or path.is_symlink() or not path.is_file()
            or str(path.resolve(strict=True)) != str(path)):
        raise ValueError(f"Task98 {label} must be an existing absolute canonical regular file")
    return path


def validate_evaluation_slot_ledger(
    rows: list[Mapping[str, Any]], expected_keys: set[tuple[str, int, int]],
) -> dict[str, int]:
    """Validate a normalized one-row-per-slot DEV40 result ledger."""
    if len(expected_keys) != 40 or len(rows) != 40:
        raise ValueError("Task98 evaluation ledger and expected manifest must both contain 40 slots")
    observed: set[tuple[str, int, int]] = set()
    successes = 0
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping):
            raise ValueError(f"Task98 evaluation ledger row {index} is not an object")
        task_id = row.get("task_id")
        seed = row.get("eval_seed", row.get("seed"))
        slot = row.get("eval_slot", row.get("slot"))
        success = row.get("success")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError(f"Task98 evaluation ledger row {index} lacks task_id")
        if type(seed) is not int or type(slot) is not int:
            raise ValueError(f"Task98 evaluation ledger row {index} has invalid seed/slot identity")
        if type(success) is not bool:
            raise ValueError(f"Task98 evaluation ledger row {index} must have a boolean success field")
        key = (task_id, seed, slot)
        if key in observed:
            raise ValueError(f"Task98 evaluation ledger contains duplicate slot: {key}")
        observed.add(key)
        successes += int(success)
    if observed != expected_keys:
        raise ValueError("Task98 evaluation ledger keys differ from the frozen DEV40 manifest")
    return {"completed_slots": len(observed), "success_count": successes}


def build_evaluation_claim_payload(*, claim_id: str, plan: Mapping[str, Any],
                                   previous_grpo_receipt: Mapping[str, Any],
                                   authorization: Mapping[str, Any],
                                   final_gate: Mapping[str, Any]) -> bytes:
    """Build a future DEV40 one-shot claim payload; this function does not write it."""
    if (authorization.get("status") != "TASK98_DEV40_EVALUATION_MODEL_CALL_AUTHORIZED"
            or authorization.get("evaluation_enabled") is not True):
        raise PermissionError("fresh Task98 DEV40 evaluation authorization is required")
    validate_evaluation_plan(plan, previous_grpo_receipt=previous_grpo_receipt)
    if final_gate.get("status") != "TASK98_EVAL_PRECLAIM_ALL_GATES_PASS":
        raise PermissionError("Task98 all-gates evaluation preclaim receipt is required")
    if final_gate.get("claim_absent") is not True or final_gate.get("output_root_absent") is not True:
        raise PermissionError("Task98 evaluation preclaim must prove claim/output root absence")
    for counter in ("model_loads", "generation", "optimizer_updates", "evaluation"):
        if _require_exact_int(final_gate.get(counter, -1), f"final gate {counter}") != 0:
            raise PermissionError(f"Task98 evaluation preclaim has nonzero counter: {counter}")
    plan_sha = _canonical_json_sha(dict(plan))
    grpo_sha = _canonical_json_sha(dict(previous_grpo_receipt))
    expected_binding = {
        "evaluation_plan_sha256": plan_sha,
        "grpo_completion_receipt_sha256": grpo_sha,
        "model_role": plan.get("model_role"),
        "model_tree_sha256": plan.get("model_tree_sha256"),
        "dev40_manifest_sha256": plan.get("dev40_manifest_sha256"),
        "evaluation_output_root": plan.get("evaluation_output_root"),
    }
    if dict(final_gate.get("immutable_binding", {})) != expected_binding:
        raise PermissionError("Task98 evaluation preclaim is not bound to this exact plan/model/DEV40")
    if not isinstance(claim_id, str) or not claim_id.strip():
        raise ValueError("Task98 evaluation claim requires a nonempty ID")
    payload = {
        "schema": "TASK98_DEV40_EVALUATION_CLAIM_V1",
        "claim_id": claim_id,
        "binding": expected_binding,
        "one_shot": {"no_retry_or_resume": True, "evaluation_trajectories": 40},
        "created_by": "Task98 evaluation runner after fresh all-gates preflight",
    }
    return (json.dumps(payload, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False) + "\n").encode("utf-8")


def create_evaluation_claim_once(*, claim_path: Path, claim_id: str,
                                plan: Mapping[str, Any],
                                previous_grpo_receipt: Mapping[str, Any],
                                authorization: Mapping[str, Any],
                                final_gate: Mapping[str, Any]) -> str:
    """Future-only exclusive claim writer. No Task98-R path invokes this function."""
    payload = build_evaluation_claim_payload(
        claim_id=claim_id,
        plan=plan,
        previous_grpo_receipt=previous_grpo_receipt,
        authorization=authorization,
        final_gate=final_gate,
    )
    target = Path(claim_path)
    if (not target.is_absolute() or target.is_symlink()
            or target.exists()):
        raise ValueError("Task98 evaluation claim path must be absolute and non-symlink")
    ancestor = target.parent
    while not ancestor.exists():
        if ancestor.is_symlink() or ancestor.parent == ancestor:
            raise ValueError("Task98 evaluation claim path has an unsafe parent chain")
        ancestor = ancestor.parent
    if ancestor.is_symlink() or not ancestor.is_dir():
        raise ValueError("Task98 evaluation claim parent must resolve through real directories")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(fd, payload[offset:])
        os.fsync(fd)
    finally:
        os.close(fd)
    dir_fd = os.open(target.parent, os.O_RDONLY)
    try:
        os.fsync(dir_fd)
    finally:
        os.close(dir_fd)
    return hashlib.sha256(payload).hexdigest()


def validate_evaluation_completion_receipt(
    receipt: Mapping[str, Any], *, eval_ready_receipt: Mapping[str, Any],
    previous_grpo_receipt: Mapping[str, Any],
) -> dict[str, Any]:
    """Verify the final DEV40 ledger against the exact plan, claim, model and manifest."""
    from task98_provenance import (
        validate_evaluation_model_binding, validate_grpo_completion_receipt,
    )

    if receipt.get("schema") != "task98_eval_completion_receipt_v1":
        raise ValueError("Task98 evaluation completion receipt schema mismatch")
    if receipt.get("status") != "TASK98_EVALUATION_COMPLETE":
        raise ValueError("Task98 evaluation completion receipt status mismatch")
    if eval_ready_receipt.get("status") != "TASK98_EVAL_READY":
        raise ValueError("Task98 evaluation completion lacks its EVAL_READY predecessor")
    plan = eval_ready_receipt.get("evaluation_plan")
    plan_sha = eval_ready_receipt.get("evaluation_plan_sha256")
    if not isinstance(plan, Mapping) or plan_sha != _canonical_json_sha(dict(plan)):
        raise ValueError("Task98 EVAL_READY plan or digest is invalid")
    grpo_identity = validate_grpo_completion_receipt(previous_grpo_receipt)
    if (type(plan.get("optimizer_updates")) is not int or plan["optimizer_updates"] != 0
            or type(plan.get("generation")) is not int or plan["generation"] != 0
            or plan.get("evaluation_dispatch") is not False):
        raise ValueError("Task98 completed evaluation plan changed its no-training/no-dispatch contract")
    if _canonical_json_sha(dict(previous_grpo_receipt)) != plan.get("previous_grpo_receipt_sha256"):
        raise ValueError("Task98 completed evaluation plan has a different GRPO predecessor")
    for field, frozen in (("dev40_manifest_sha256", DEV40_MANIFEST_SHA256),
                          ("evaluator_core_sha256", EVALUATOR_CORE_SHA256),
                          ("evaluator_adapter_sha256", EVALUATOR_ADAPTER_SHA256)):
        if plan.get(field) != frozen:
            raise ValueError(f"Task98 completed evaluation plan has the wrong {field}")
    validate_evaluation_model_binding(
        model_role=str(plan.get("model_role", "")),
        model_root=str(plan.get("model_root", "")),
        model_tree_sha256=str(plan.get("model_tree_sha256", "")),
        model_config_sha256=str(plan.get("model_config_sha256", "")),
        model_receipt_sha256=str(plan.get("model_receipt_sha256", "")),
        grpo_identity=grpo_identity,
        model_receipt_path=(Path(str(plan["model_receipt_path"]))
                            if plan.get("model_receipt_path") is not None else None),
        model_config_path=(Path(str(plan["model_config_path"]))
                           if plan.get("model_config_path") is not None else None),
    )
    preflight_path = _canonical_regular_path(plan.get("resource_preflight_path"),
                                             "resource preflight path")
    preflight_bytes = _read_regular_file(preflight_path)
    preflight_sha = hashlib.sha256(preflight_bytes).hexdigest()
    if preflight_sha != plan.get("resource_preflight_sha256"):
        raise ValueError("Task98 completed evaluation plan preflight digest mismatch")
    try:
        preflight = json.loads(preflight_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Task98 completed evaluation preflight is not valid JSON") from exc
    if (preflight.get("schema") != "task98_eval_resource_preflight_v2"
            or preflight.get("status") != "TASK98R_EVAL_RESOURCE_PREFLIGHT_PASS"
            or preflight.get("evaluation_output_root") != plan.get("evaluation_output_root")
            or preflight.get("filesystem_anchor_path") != plan.get("filesystem_anchor_path")
            or preflight.get("target_filesystem_device_id") != plan.get("target_filesystem_device_id")
            or preflight.get("target_filesystem_id") != plan.get("target_filesystem_id")
            or preflight.get("dev40_manifest_sha256") != DEV40_MANIFEST_SHA256
            or preflight.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256
            or preflight.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256
            or preflight.get("expected_export_bytes") != EXPECTED_CHAIN_EXPORT_BYTES
            or preflight.get("reserve_bytes") != EVALUATOR_RESERVE_BYTES
            or preflight.get("disk_guard_bytes") != DISK_GUARD_BYTES
            or preflight.get("core_source_disk_guard_bytes") != CORE_SOURCE_DISK_GUARD_BYTES
            or preflight.get("model_identity") != "PENDING_FUTURE_TASK98_M2PRIME_AND_GRPO_RECEIPTS"):
        raise ValueError("Task98 completed evaluation preflight differs from its frozen contract")
    output_root = Path(str(plan.get("evaluation_output_root", "")))
    if (not output_root.is_absolute() or output_root.is_symlink() or not output_root.is_dir()
            or str(output_root.resolve(strict=True)) != str(output_root)):
        raise ValueError("Task98 completed evaluation output root is missing or indirect")
    output_stat = os.stat(output_root, follow_symlinks=False)
    output_vfs = os.statvfs(output_root)
    current_fsid = getattr(output_vfs, "f_fsid", None)
    if current_fsid is not None:
        current_fsid = int(current_fsid)
    if (type(plan.get("target_filesystem_device_id")) is not int
            or int(output_stat.st_dev) != plan["target_filesystem_device_id"]
            or current_fsid != plan.get("target_filesystem_id")):
        raise ValueError("Task98 completed evaluation output is on a different filesystem")
    grpo_sha = _canonical_json_sha(dict(previous_grpo_receipt))
    expected = {
        "evaluation_plan_sha256": plan_sha,
        "grpo_completion_receipt_sha256": grpo_sha,
        "model_role": plan.get("model_role"),
        "model_root": plan.get("model_root"),
        "model_tree_sha256": plan.get("model_tree_sha256"),
        "model_config_sha256": plan.get("model_config_sha256"),
        "model_receipt_sha256": plan.get("model_receipt_sha256"),
        "dev40_manifest_sha256": plan.get("dev40_manifest_sha256"),
        "evaluator_core_sha256": plan.get("evaluator_core_sha256"),
        "evaluator_adapter_sha256": plan.get("evaluator_adapter_sha256"),
        "evaluation_output_root": plan.get("evaluation_output_root"),
    }
    for field, value in expected.items():
        if receipt.get(field) != value:
            raise ValueError(f"Task98 evaluation completion receipt binding mismatch: {field}")

    claim_path = _canonical_regular_path(receipt.get("evaluation_claim_path"),
                                         "evaluation claim path")
    claim_bytes = _read_regular_file(claim_path)
    claim_sha = hashlib.sha256(claim_bytes).hexdigest()
    if receipt.get("evaluation_claim_sha256") != claim_sha:
        raise ValueError("Task98 evaluation claim file digest mismatch")
    try:
        claim = json.loads(claim_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Task98 evaluation claim is not valid UTF-8 JSON") from exc
    claim_binding = {
        "evaluation_plan_sha256": plan_sha,
        "grpo_completion_receipt_sha256": grpo_sha,
        "model_role": plan.get("model_role"),
        "model_tree_sha256": plan.get("model_tree_sha256"),
        "dev40_manifest_sha256": plan.get("dev40_manifest_sha256"),
        "evaluation_output_root": plan.get("evaluation_output_root"),
    }
    if (claim.get("schema") != "TASK98_DEV40_EVALUATION_CLAIM_V1"
            or claim.get("binding") != claim_binding
            or claim.get("one_shot") != {"no_retry_or_resume": True, "evaluation_trajectories": 40}):
        raise ValueError("Task98 evaluation claim is not bound to this one-shot plan")

    manifest_path = _canonical_regular_path(receipt.get("dev40_manifest_path"),
                                            "DEV40 manifest path")
    manifest_bytes = _read_regular_file(manifest_path)
    if hashlib.sha256(manifest_bytes).hexdigest() != plan.get("dev40_manifest_sha256"):
        raise ValueError("Task98 evaluation manifest file differs from the frozen plan")
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    entries = manifest.get("entries") if isinstance(manifest, Mapping) else None
    if not isinstance(entries, list) or len(entries) != 40:
        raise ValueError("Task98 evaluation manifest must contain exactly 40 entries")
    expected_keys: set[tuple[str, int, int]] = set()
    for entry in entries:
        if not isinstance(entry, Mapping):
            raise ValueError("Task98 evaluation manifest contains a non-object entry")
        task_id = entry.get("task_id")
        seed = entry.get("eval_seed", entry.get("seed"))
        slot = entry.get("eval_slot", entry.get("slot"))
        if not isinstance(task_id, str) or not task_id or type(seed) is not int or type(slot) is not int:
            raise ValueError("Task98 evaluation manifest contains an invalid slot identity")
        expected_keys.add((task_id, seed, slot))
    if len(expected_keys) != 40:
        raise ValueError("Task98 evaluation manifest contains duplicate slots")

    ledger_path = _canonical_regular_path(receipt.get("trajectory_ledger_path"),
                                          "trajectory ledger path")
    if not ledger_path.is_relative_to(output_root):
        raise ValueError("Task98 trajectory ledger is outside the preflight-bound output root")
    ledger_bytes = _read_regular_file(ledger_path)
    ledger_sha = hashlib.sha256(ledger_bytes).hexdigest()
    if receipt.get("trajectory_ledger_sha256") != ledger_sha:
        raise ValueError("Task98 trajectory ledger digest mismatch")
    try:
        rows = [json.loads(line) for line in ledger_bytes.decode("utf-8").splitlines() if line.strip()]
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("Task98 trajectory ledger is not valid JSONL") from exc
    counts = validate_evaluation_slot_ledger(rows, expected_keys)
    if type(receipt.get("completed_slots")) is not int or receipt["completed_slots"] != 40:
        raise ValueError("Task98 evaluation receipt must report exactly 40 completed slots")
    if type(receipt.get("success_count")) is not int or receipt["success_count"] != counts["success_count"]:
        raise ValueError("Task98 evaluation success count differs from its trajectory ledger")
    if type(receipt.get("generation_requests")) is not int or not 0 <= receipt["generation_requests"] <= 320:
        raise ValueError("Task98 evaluation generation-request count is outside the 40×H8 bound")
    for field in ("optimizer_updates", "training_rollouts", "critic_calls", "teacher_forwards"):
        if type(receipt.get(field)) is not int or receipt[field] != 0:
            raise ValueError(f"Task98 evaluation receipt has nonzero training counter: {field}")
    return {
        "status": "TASK98_EVALUATION_RECEIPT_VERIFIED",
        "completed_slots": counts["completed_slots"],
        "success_count": counts["success_count"],
        "generation_requests": receipt["generation_requests"],
        "evaluation_claim_sha256": claim_sha,
        "trajectory_ledger_sha256": ledger_sha,
        "evaluated_model_tree_sha256": plan["model_tree_sha256"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Task98-R model-free frozen DEV40 resource qualification")
    parser.add_argument("--mode", choices=("qualify",), required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--evaluator-core", type=Path, required=True)
    parser.add_argument("--evaluator-adapter", type=Path, required=True)
    parser.add_argument("--evaluation-output-root", type=Path, required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    identity = validate_dev40(args.manifest, args.evaluator_core, args.evaluator_adapter)
    record = build_resource_preflight(
        manifest_identity=identity,
        evaluation_output_root=args.evaluation_output_root)
    digest = persist_preflight(args.attestation, record)
    validated = validate_persisted_preflight(
        args.attestation, evaluation_output_root=args.evaluation_output_root)
    if validated["persisted_file_sha256"] != digest:
        raise RuntimeError("Task98 persisted evaluator preflight changed during read-back")
    print(json.dumps({**validated, "attestation_sha256": digest}, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
