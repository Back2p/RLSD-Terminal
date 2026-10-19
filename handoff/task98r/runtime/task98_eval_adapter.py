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


def build_resource_preflight(*, manifest_identity: Mapping[str, Any], free_bytes: int,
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
    free_bytes = _require_exact_int(free_bytes, "available disk bytes")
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
        "schema": "task98_eval_resource_preflight_v1",
        "status": "TASK98R_EVAL_RESOURCE_PREFLIGHT_PASS",
        "generated_unix": generated,
        "dev40_manifest_sha256": DEV40_MANIFEST_SHA256,
        "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
        "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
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


def validate_persisted_preflight(path: Path, *, current_free: int,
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
    if record.get("schema") != "task98_eval_resource_preflight_v1":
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
    current_free = _require_exact_int(current_free, "current free bytes")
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
    return record


def build_evaluation_plan(*, model_role: str, model_root: str,
                          model_tree_sha256: str, model_config_sha256: str,
                          model_receipt_sha256: str, dev_identity: Mapping[str, Any],
                          preflight_path: Path, filesystem_path: Path,
                          expected_preflight_sha256: str) -> dict[str, Any]:
    if model_role not in {"M0", "TASK98_M2_PRIME", "TASK98_GRPO_FINAL"}:
        raise ValueError("Task98 evaluation model role is not authorized by the frozen plan")
    if (dev_identity.get("manifest_sha256") != DEV40_MANIFEST_SHA256
            or dev_identity.get("evaluator_core_sha256") != EVALUATOR_CORE_SHA256
            or dev_identity.get("evaluator_adapter_sha256") != EVALUATOR_ADAPTER_SHA256):
        raise ValueError("Task98 evaluation plan is not bound to frozen DEV40/evaluator")
    if (not isinstance(expected_preflight_sha256, str)
            or len(expected_preflight_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in expected_preflight_sha256)):
        raise ValueError("Task98 evaluation plan requires a valid expected preflight file SHA256")
    if not Path(preflight_path).is_absolute() or not Path(filesystem_path).is_absolute():
        raise ValueError("Task98 evaluation plan requires absolute preflight and filesystem paths")
    live_free = current_free_bytes(filesystem_path)
    validated = validate_persisted_preflight(
        preflight_path, current_free=live_free)
    persisted_sha = validated["persisted_file_sha256"]
    if persisted_sha != expected_preflight_sha256:
        raise ValueError("Task98 evaluation plan preflight file hash differs from its bound digest")
    for label, value in (("model_tree_sha256", model_tree_sha256),
                         ("model_config_sha256", model_config_sha256),
                         ("model_receipt_sha256", model_receipt_sha256)):
        if len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
            raise ValueError(f"Task98 evaluation model identity invalid: {label}")
    return {
        "schema": "task98_eval_plan_v1",
        "model_role": model_role,
        "model_root": str(model_root),
        "model_tree_sha256": model_tree_sha256,
        "model_config_sha256": model_config_sha256,
        "model_receipt_sha256": model_receipt_sha256,
        "dev40_manifest_sha256": DEV40_MANIFEST_SHA256,
        "evaluator_core_sha256": EVALUATOR_CORE_SHA256,
        "evaluator_adapter_sha256": EVALUATOR_ADAPTER_SHA256,
        "resource_preflight_path": str(Path(preflight_path).resolve()),
        "resource_preflight_sha256": persisted_sha,
        "resource_preflight_validated_free_bytes": live_free,
        "optimizer_updates": 0,
        "generation": 0,
        "evaluation_dispatch": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Task98-R model-free frozen DEV40 resource qualification")
    parser.add_argument("--mode", choices=("qualify",), required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--evaluator-core", type=Path, required=True)
    parser.add_argument("--evaluator-adapter", type=Path, required=True)
    parser.add_argument("--filesystem", type=Path, required=True)
    parser.add_argument("--attestation", type=Path, required=True)
    args = parser.parse_args()
    identity = validate_dev40(args.manifest, args.evaluator_core, args.evaluator_adapter)
    record = build_resource_preflight(
        manifest_identity=identity, free_bytes=current_free_bytes(args.filesystem))
    digest = persist_preflight(args.attestation, record)
    validated = validate_persisted_preflight(
        args.attestation, current_free=current_free_bytes(args.filesystem))
    if validated["persisted_file_sha256"] != digest:
        raise RuntimeError("Task98 persisted evaluator preflight changed during read-back")
    print(json.dumps({**validated, "attestation_sha256": digest}, sort_keys=True, indent=2), flush=True)


if __name__ == "__main__":
    main()
