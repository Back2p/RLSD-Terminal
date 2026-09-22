#!/usr/bin/env python3
"""Formal v2.3 r2 offline gate and forward-only model-free qualification.

This runner is intentionally separate from the r1 replay code.  It reuses the
canonical task/verifier qualifier, but injects a frozen managed CPython tree,
an offline uv cache, and a fail-closed relay.  It preserves historical r1
qualification rows and only materializes new candidates in ascending ordered
index order.

No model, reward-screening, critic, teacher, optimizer, or evaluation call is
made here.  The only rewards observed are model-free pristine/reference
verifier rewards used by the runtime contract.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import formal_v22_endless_fresh_runtime_qualify as legacy_qualifier
import formal_v23_clean_pool_qualification as clean_pool


R2_RUNTIME_VERSION = "formal-v23-forward-only-offline-runtime-20260922-r2"
R2_RELAY_VERSION = "formal-v23-forward-only-offline-relay-20260922-r2"
SOURCE_COMMIT = clean_pool.SOURCE_COMMIT
DATASET_REVISION = clean_pool.DATASET_REVISION
PRIMARY_COUNT = 16
ALTERNATE_COUNT = 8
TRAINING_COUNT = 96
KNOWN_STABLE_FAILURES = {191, 206, 217}
R2_GATE_INDICES = (137, 151, 218, 133, 216)
DOWNLOAD_RE = re.compile(
    r"(?i)(?:\bdownloading\b|\bdownloaded\b|\bfetching\b|"
    r"connecting to|connection timed out|failed to fetch|network is unreachable|"
    r"no network access|network request)"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_summary(path: Path) -> dict[str, Any]:
    files: list[tuple[str, int, str, str]] = []
    unreadable: list[str] = []
    if path.exists():
        for item in sorted(path.rglob("*")):
            relative = item.relative_to(path).as_posix()
            try:
                if item.is_symlink():
                    target = os.readlink(item)
                    raw = target.encode("utf-8")
                    files.append((relative, len(raw), hashlib.sha256(raw).hexdigest(), "symlink"))
                elif item.is_file():
                    files.append((relative, item.stat().st_size, sha256_file(item), "file"))
            except OSError:
                unreadable.append(relative)
    digest = hashlib.sha256()
    for relative, size, file_hash, kind in files:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(kind.encode("ascii"))
        digest.update(bytes.fromhex(file_hash))
    return {
        "exists": path.is_dir(),
        "file_count": len(files),
        "total_bytes": sum(size for _, size, _, _ in files),
        "tree_sha256": digest.hexdigest(),
        "symlink_count": sum(kind == "symlink" for _, _, _, kind in files),
        "unreadable_paths": unreadable,
        "complete_file_hash": not unreadable,
    }


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)


def append_jsonl(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


class CapturingEnv(legacy_qualifier.TermiGenSifEnv):
    """Capture command stdout/stderr so offline violations are auditable."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._capture_index = 0

    def _execute_in_instance(self, command: str, **kwargs: Any):  # type: ignore[no-untyped-def]
        result, timed_out, started_at, finished_at = super()._execute_in_instance(command, **kwargs)
        episode_root = getattr(self, "_episode_root", None)
        if episode_root is not None:
            path = episode_root / f"exec_{self._capture_index:04d}.json"
            self._capture_index += 1
            atomic_json(
                path,
                {
                    "command": command,
                    "returncode": int(result.returncode),
                    "timed_out": bool(timed_out),
                    "started_at": started_at,
                    "finished_at": finished_at,
                    "stdout": result.stdout or "",
                    "stderr": result.stderr or "",
                },
            )
        return result, timed_out, started_at, finished_at


def scan_execution_outputs(runtime_root: Path) -> dict[str, Any]:
    hits: list[dict[str, Any]] = []
    files = []
    for path in sorted(runtime_root.rglob("exec_*.json")) if runtime_root.exists() else []:
        files.append(str(path))
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # pragma: no cover - evidence corruption path
            hits.append({"path": str(path), "error": f"capture_read_error:{type(exc).__name__}"})
            continue
        for field in ("stdout", "stderr"):
            text = str(record.get(field, ""))
            for line in text.splitlines():
                if DOWNLOAD_RE.search(line):
                    hits.append({"path": str(path), "field": field, "line": line[:1000]})
    return {
        "status": "PASS" if not hits else "FAIL",
        "captured_exec_files": files,
        "download_or_network_hits": hits,
        "zero_verifier_time_download_output": not bool(hits),
    }


def make_bundle_manifest(bundle: Path, output: Path) -> dict[str, Any]:
    relay = bundle / "relay"
    managed_python = bundle / "managed_python"
    required = [
        relay / "root_local_bin" / name for name in ("apt-get", "curl", "env", "uv", "uvx", "uvx-real")
    ] + [
        relay / "apt_archives",
        relay / "uv_cache_seed",
        managed_python / "cpython-3.12.14-linux-x86_64-gnu" / "bin" / "python3.12",
    ]
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("r2 bundle incomplete: " + ", ".join(missing))
    executables = {}
    for path in required:
        if path.is_file():
            executables[str(path.relative_to(bundle))] = {
                "bytes": path.stat().st_size,
                "mode": oct(path.stat().st_mode & 0o777),
                "sha256": sha256_file(path),
            }
    payload: dict[str, Any] = {
        "schema_version": "formal_v23_r2_offline_bundle_manifest_v1",
        "runtime_version": R2_RUNTIME_VERSION,
        "relay_version": R2_RELAY_VERSION,
        "source_commit": SOURCE_COMMIT,
        "dataset_revision": DATASET_REVISION,
        "offline_policy": {
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "public_network_dependency_fetch": False,
            "canonical_task_verifier_bytes_modified": False,
        },
        "executables": executables,
        "relay_root_local_bin": tree_summary(relay / "root_local_bin"),
        "apt_archives": tree_summary(relay / "apt_archives"),
        "uv_cache_seed": tree_summary(relay / "uv_cache_seed"),
        "managed_python": tree_summary(managed_python),
        "mount_contract": [
            "relay/root_local_bin:/root/.local/bin:ro",
            "relay/apt_archives:/var/cache/apt/archives:ro",
            "attempt/cache:/root/.cache/uv:rw",
            "managed_python:/root/.local/share/uv/python:ro",
            "attempt/relay_logs:/root/formal-v23-logs:rw",
        ],
        "instance_environment": {
            "HOME": "/root",
            "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
            "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
            "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_PYTHON_INSTALL_DIR": "/root/.local/share/uv/python",
            "UV_CACHE_DIR": "/root/.cache/uv",
            "UV_PYTHON": "/root/.local/share/uv/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12",
        },
    }
    payload["manifest_sha256"] = canonical_sha(payload)
    atomic_json(output, payload)
    return payload


def copy_seed(seed: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=False)
    for source in sorted(seed.iterdir()):
        target = destination / source.name
        if source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)


def source_for(task_id: str, source_bases: list[Path]) -> Path:
    candidates = [base / task_id for base in source_bases if (base / task_id).is_dir()]
    if len(candidates) != 1:
        raise RuntimeError(f"expected exactly one canonical source for {task_id}, found {candidates}")
    return candidates[0]


def configure_qualifier(
    *,
    runtime_root: Path,
    attempt_root: Path,
    bundle: Path,
    apptainer: Path,
    source_commit: str,
    runtime_manifest_sha256: str,
    relay_manifest_sha256: str,
) -> argparse.Namespace:
    relay = bundle / "relay"
    cache = attempt_root / "cache"
    relay_logs = attempt_root / "relay_logs"
    relay_logs.mkdir(parents=True, exist_ok=True)
    args = argparse.Namespace()
    args.runtime_root = runtime_root
    args.apptainer = apptainer
    args.source_commit = source_commit
    args.command_timeout = 300.0
    args.verifier_timeout = None
    args.runtime_version = R2_RUNTIME_VERSION
    args.runtime_manifest_sha256 = runtime_manifest_sha256
    args.relay_version = R2_RELAY_VERSION
    args.relay_manifest_sha256 = relay_manifest_sha256
    args.dependency_strategy = "formal_v23_r2_fully_offline_managed_cpython_uv_cache"
    args.instance_binds = (
        f"{relay / 'root_local_bin'}:/root/.local/bin:ro",
        f"{relay / 'apt_archives'}:/var/cache/apt/archives:ro",
        f"{cache}:/root/.cache/uv:rw",
        f"{bundle / 'managed_python'}:/root/.local/share/uv/python:ro",
        f"{relay_logs}:/root/formal-v23-logs:rw",
    )
    args.instance_environment = {
        "HOME": "/root",
        "PATH": "/root/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
        "FORMAL_V23_RELAY_BIN": "/root/.local/bin",
        "FORMAL_V23_APT_RELAY_LOG": "/root/formal-v23-logs/apt.log",
        "UV_OFFLINE": "1",
            "UV_PYTHON_DOWNLOADS": "never",
            "UV_PYTHON_INSTALL_DIR": "/root/.local/share/uv/python",
            "UV_CACHE_DIR": "/root/.cache/uv",
            "UV_PYTHON": "/root/.local/share/uv/python/cpython-3.12.14-linux-x86_64-gnu/bin/python3.12",
            "PIP_NO_INDEX": "1",
    }
    return args


def run_qualification(
    *,
    root: Path,
    task: dict[str, Any],
    task_dir: Path,
    sif: Path,
    bundle: Path,
    apptainer: Path,
    runtime_manifest_sha256: str,
    relay_manifest_sha256: str,
    attempt_label: str,
) -> dict[str, Any]:
    task_id = str(task["task_id"])
    idx = int(task["ordered_index"])
    attempt_root = root / "attempts" / attempt_label
    attempt_root.mkdir(parents=True, exist_ok=False)
    copy_seed(bundle / "relay" / "uv_cache_seed", attempt_root / "cache")
    runtime_root = attempt_root / "runtime"
    args = configure_qualifier(
        runtime_root=runtime_root,
        attempt_root=attempt_root,
        bundle=bundle,
        apptainer=apptainer,
        source_commit=SOURCE_COMMIT,
        runtime_manifest_sha256=runtime_manifest_sha256,
        relay_manifest_sha256=relay_manifest_sha256,
    )
    legacy_qualifier.TermiGenSifEnv = CapturingEnv
    row = legacy_qualifier.qualify_one(args, task_dir, sif)
    row.update(
        {
            "ordered_index": idx,
            "source_relative_path": task.get("source_relative_path", task_id),
            "source_task_tree_sha256": task["task_tree_sha256"],
            "canonical_source_path": str(task_dir),
            "r2_attempt_label": attempt_label,
            "r2_attempt_root": str(attempt_root),
            "r2_runtime_output_scan": scan_execution_outputs(runtime_root),
            "r2_apt_relay_log": str(attempt_root / "relay_logs" / "apt.log"),
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        }
    )
    if row["r2_runtime_output_scan"]["status"] != "PASS":
        row["status_before_offline_scan"] = row.get("status")
        row["status"] = "R2_OFFLINE_NETWORK_VIOLATION"
    return row


def gate_pass(row: dict[str, Any], runtime_sha: str, relay_sha: str) -> bool:
    timeout = row.get("timeout_contract") or {}
    return (
        row.get("status") == "RUNTIME_QUALIFIED"
        and row.get("pristine_verifier", {}).get("reward") == 0.0
        and row.get("reference_solution", {}).get("status") == "PASS"
        and row.get("final_verifier", {}).get("reward") == 1.0
        and timeout.get("declared_verifier_timeout_sec") is not None
        and float(timeout["declared_verifier_timeout_sec"]) == float(timeout["effective_verifier_timeout_sec"])
        and row.get("runtime_manifest_sha256") == runtime_sha
        and row.get("relay_manifest_sha256") == relay_sha
        and row.get("r2_runtime_output_scan", {}).get("status") == "PASS"
        and all(int(row.get(k, 0)) == 0 for k in (
            "model_calls", "target_model_reward_rollouts", "optimizer_updates",
            "critic_calls", "teacher_forwards", "formal_evaluation_trajectories",
        ))
    )


def load_replay_rows(path: Path) -> dict[int, dict[str, Any]]:
    rows: dict[int, dict[str, Any]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            idx = int(row["ordered_index"])
            if idx in rows:
                raise RuntimeError(f"duplicate replay index {idx}")
            rows[idx] = row
    return rows


def manifest_record(row: dict[str, Any], item: dict[str, Any], role: str, rank: int) -> dict[str, Any]:
    return {
        "rank": rank,
        "ordered_index": int(row["ordered_index"]),
        "task_id": row["task_id"],
        "source_relative_path": item.get("source_relative_path", row["task_id"]),
        "task_tree_sha256": item["task_tree_sha256"],
        "sif": row.get("sif"),
        "status": row.get("status"),
        "role": role,
        "qualification_row_sha256": hashlib.sha256(
            json.dumps(row, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "runtime_version": row.get("runtime_version"),
        "runtime_manifest_sha256": row.get("runtime_manifest_sha256"),
        "relay_version": row.get("relay_version"),
        "relay_manifest_sha256": row.get("relay_manifest_sha256"),
        "qualification_provenance": {
            "status": row.get("status"),
            "r1_status": row.get("old_status"),
            "r2_attempt_label": row.get("r2_attempt_label"),
        },
        "timeout_contract": row.get("timeout_contract"),
    }


def write_final_manifests(
    *, root: Path, ordered: dict[int, dict[str, Any]], primary: list[dict[str, Any]],
    alternates: list[dict[str, Any]], training: list[dict[str, Any]], history: dict[str, Any],
) -> dict[str, Any]:
    out = root / "evidence" / "manifests"
    out.mkdir(parents=True, exist_ok=True)

    def build(name: str, rows: list[dict[str, Any]], role: str) -> dict[str, Any]:
        return {
            "schema_version": "formal_v23_forward_only_clean_pool_manifest_v1",
            "status": "FROZEN_MODEL_FREE",
            "manifest_name": name,
            "dataset_revision": DATASET_REVISION,
            "source_commit": SOURCE_COMMIT,
            "records": [manifest_record(row, ordered[int(row["ordered_index"])], role, rank) for rank, row in enumerate(rows, 1)],
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        }

    payloads = {
        "blind_primary_16.json": build("formal_v23_forward_only_blind_primary_16", primary, "BLIND_PRIMARY"),
        "blind_alternate_8.json": build("formal_v23_forward_only_blind_alternate_8", alternates, "BLIND_ALTERNATE"),
        "training_screen_96.json": build("formal_v23_forward_only_training_screen_96", training, "TRAINING_SCREEN"),
    }
    manifest_meta = {}
    for filename, payload in payloads.items():
        path = out / filename
        atomic_json(path, payload)
        manifest_meta[filename] = {"path": str(path), "sha256": sha256_file(path)}
    summary = {
        "schema_version": "formal_v23_forward_only_phase_a_summary_v1",
        "status": "PHASE_A_CLEAN_POOL_COMPLETE_FORWARD_ONLY",
        "dataset_revision": DATASET_REVISION,
        "source_commit": SOURCE_COMMIT,
        "counts": {"blind_primary": len(primary), "blind_alternate": len(alternates), "training_screen": len(training)},
        "historical_preserved_qualified": history["historical_preserved_qualified"],
        "stable_exclusions": sorted(KNOWN_STABLE_FAILURES),
        "r2_gate_indices": list(R2_GATE_INDICES),
        "forward_attempt_count": history["forward_attempt_count"],
        "forward_excluded_count": history["forward_excluded_count"],
        "replacement_indices": history["replacement_indices"],
        "manifests": manifest_meta,
        "counters": {
            "model_calls": 0,
            "target_model_reward_rollouts": 0,
            "optimizer_updates": 0,
            "critic_calls": 0,
            "teacher_forwards": 0,
            "formal_evaluation_trajectories": 0,
        },
    }
    atomic_json(root / "evidence" / "phase_a_summary.json", summary)
    return summary


def run(args: argparse.Namespace) -> int:
    os.umask(0o022)
    root = args.root.resolve()
    bundle = args.bundle.resolve()
    ordered_payload = json.loads(args.ordered_universe.read_text(encoding="utf-8"))
    ordered = {int(item["ordered_index"]): item for item in ordered_payload["tasks"]}
    source_bases = [path.resolve() for path in args.source_base]
    staged_root = args.staged_root.resolve()
    for path in (
        root / "attempts",
        root / "evidence",
        root / "sif",
        root / "logs",
        root / "forward" / "tmp",
    ):
        path.mkdir(parents=True, exist_ok=True)

    bundle_manifest_path = root / "evidence" / "r2_offline_bundle_manifest.json"
    bundle_manifest = make_bundle_manifest(bundle, bundle_manifest_path)
    runtime_sha = bundle_manifest["manifest_sha256"]
    relay_sha = canonical_sha({"runtime_manifest_sha256": runtime_sha, "relay_version": R2_RELAY_VERSION, "relay": bundle_manifest["relay_root_local_bin"], "uv_cache_seed": bundle_manifest["uv_cache_seed"]})
    atomic_json(root / "evidence" / "r2_runtime_identity.json", {
        "runtime_version": R2_RUNTIME_VERSION,
        "runtime_manifest_sha256": runtime_sha,
        "relay_version": R2_RELAY_VERSION,
        "relay_manifest_sha256": relay_sha,
        "bundle_manifest_path": str(bundle_manifest_path),
        "bundle_manifest_sha256": sha256_file(bundle_manifest_path),
    })

    replay_rows = load_replay_rows(args.replay_rows)
    if sum(row.get("status") == "RUNTIME_QUALIFIED" for row in replay_rows.values()) != 81:
        raise RuntimeError("historical replay does not contain exactly 81 qualified rows")

    gate_rows: list[dict[str, Any]] = []
    gate_failures: list[dict[str, Any]] = []
    for slot, idx in enumerate(R2_GATE_INDICES, 1):
        item = ordered[idx]
        source_dir = source_for(item["task_id"], source_bases)
        task_dir = staged_root / item["task_id"]
        clean_pool.validate_source(item, task_dir, source_dir)
        if idx in replay_rows:
            old_sif = replay_rows[idx].get("sif", {})
            sif = Path(str(old_sif["path"]))
            if not sif.is_file() or sif.stat().st_size != int(old_sif["bytes"]) or sha256_file(sif) != old_sif["sha256"]:
                raise RuntimeError(f"historical SIF identity mismatch for gate index {idx}")
        else:
            raise RuntimeError(f"missing historical SIF for gate index {idx}")
        row = run_qualification(
            root=root / "gate",
            task=item,
            task_dir=task_dir,
            sif=sif,
            bundle=bundle,
            apptainer=args.apptainer,
            runtime_manifest_sha256=runtime_sha,
            relay_manifest_sha256=relay_sha,
            attempt_label=f"gate_{slot:02d}_{idx}_{item['task_id']}",
        )
        row["gate_slot"] = slot
        if idx in replay_rows:
            row["old_row_sha256"] = hashlib.sha256(
                json.dumps(replay_rows[idx], sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()
            row["old_status"] = replay_rows[idx].get("status")
        gate_rows.append(row)
        append_jsonl(root / "evidence" / "r2_gate_rows.jsonl", row)
        if not gate_pass(row, runtime_sha, relay_sha):
            gate_failures.append(row)
        print(json.dumps({"phase": "r2_gate", "slot": slot, "ordered_index": idx, "task_id": item["task_id"], "status": row.get("status")}, sort_keys=True), flush=True)

    gate_summary = {
        "schema_version": "formal_v23_r2_validation_gate_v1",
        "status": "PASS" if not gate_failures else "R2_FORWARD_RUNTIME_GATE_FAILED",
        "required_rows": len(R2_GATE_INDICES),
        "passed_rows": sum(gate_pass(row, runtime_sha, relay_sha) for row in gate_rows),
        "indices": list(R2_GATE_INDICES),
        "failures": [{"ordered_index": row.get("ordered_index"), "task_id": row.get("task_id"), "status": row.get("status")} for row in gate_failures],
        "runtime_manifest_sha256": runtime_sha,
        "relay_manifest_sha256": relay_sha,
        "counters": {"model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0},
    }
    atomic_json(root / "evidence" / "r2_gate_summary.json", gate_summary)
    if gate_failures:
        atomic_json(root / "evidence" / "state.json", gate_summary)
        return 2

    by_index: dict[int, dict[str, Any]] = {
        idx: dict(row) for idx, row in replay_rows.items() if row.get("status") == "RUNTIME_QUALIFIED"
    }
    for row in gate_rows:
        by_index[int(row["ordered_index"])] = row

    # The proposal identities define role order.  Existing historical rows are
    # preserved, while r2 replaces only the two transient blockers and the
    # forward stream fills the three stable exclusions.
    blind_proposal = json.loads(args.blind_proposal.read_text(encoding="utf-8"))["tasks"]
    training_proposal = json.loads(args.training_proposal.read_text(encoding="utf-8"))["tasks"]
    primary_items = sorted(blind_proposal, key=lambda x: int(x["ordered_index"]))[:PRIMARY_COUNT]
    alternate_items = sorted(blind_proposal, key=lambda x: int(x["ordered_index"]))[PRIMARY_COUNT:PRIMARY_COUNT + ALTERNATE_COUNT]
    training_items = sorted(training_proposal, key=lambda x: int(x["ordered_index"]))

    forward_items: list[dict[str, Any]] = []
    for item in sorted(ordered.values(), key=lambda x: int(x["ordered_index"])):
        idx = int(item["ordered_index"])
        if idx >= 219:
            forward_items.append(item)
    forward_pointer = 0
    forward_rows: list[dict[str, Any]] = []
    forward_excluded: list[dict[str, Any]] = []
    retry_counts: dict[int, int] = {}
    replacement_indices: list[int] = []

    def qualify_forward(item: dict[str, Any], attempt_no: int) -> dict[str, Any]:
        idx = int(item["ordered_index"])
        task_id = str(item["task_id"])
        source_dir = source_for(task_id, source_bases)
        task_dir = staged_root / task_id
        clean_pool.validate_source(item, task_dir, source_dir)
        sif_path = root / "forward" / "sif" / f"{task_id}.sif"
        build = clean_pool.build_sif(
            root=root / "forward",
            task_id=task_id,
            task_dir=task_dir,
            sif_path=sif_path,
            apptainer=args.apptainer,
            log_path=root / "forward" / "logs" / f"{idx:04d}_{task_id}_attempt{attempt_no}.build.log",
            timeout_s=args.build_timeout_s,
        )
        append_jsonl(root / "evidence" / "forward_builds.jsonl", {"ordered_index": idx, "task_id": task_id, "attempt": attempt_no, "build": build})
        if build.get("status") not in {"BUILD_PASS", "REUSED_EXISTING_SIF"}:
            return {"ordered_index": idx, "task_id": task_id, "status": str(build.get("status")), "build": build, "source_task_tree_sha256": item["task_tree_sha256"], "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0}
        return run_qualification(
            root=root / "forward",
            task=item,
            task_dir=source_dir,
            sif=sif_path,
            bundle=bundle,
            apptainer=args.apptainer,
            runtime_manifest_sha256=runtime_sha,
            relay_manifest_sha256=relay_sha,
            attempt_label=f"forward_{idx:04d}_{task_id}_attempt{attempt_no}",
        )

    def ensure_forward_row(item: dict[str, Any]) -> dict[str, Any] | None:
        nonlocal forward_pointer
        idx = int(item["ordered_index"])
        attempt = 1
        while attempt <= 3:
            row = qualify_forward(item, attempt)
            if row.get("status") in {"RUNTIME_QUALIFIED", "RUNTIME_QUALIFIED_AFTER_TRANSIENT_INFRA_RETRY"}:
                if attempt > 1:
                    row["status"] = "RUNTIME_QUALIFIED_AFTER_TRANSIENT_INFRA_RETRY"
                row["forward_attempt"] = attempt
                append_jsonl(root / "evidence" / "forward_qualification.jsonl", row)
                forward_rows.append(row)
                return row
            status = row.get("status")
            row["forward_attempt"] = attempt
            append_jsonl(root / "evidence" / "forward_qualification.jsonl", row)
            task_specific = status in {"TASK_SPECIFIC_VERIFIER_CONTRACT_FAILURE", "RUNTIME_QUALIFICATION_FAILED"}
            integrity = "HASH" in str(status).upper() or "INTEGRITY" in str(status).upper()
            if integrity:
                raise RuntimeError(f"integrity failure at forward index {idx}: {status}")
            if task_specific:
                forward_excluded.append(row)
                return None
            if attempt >= 3:
                row["status"] = "EXCLUDED_UNSTABLE_RUNTIME_CANDIDATE"
                forward_excluded.append(row)
                return None
            attempt += 1
            retry_counts[idx] = attempt - 1
        return None

    # First qualify every not-yet-qualified candidate in the frozen training
    # window (219..252).  Then consume the next ordered candidates as
    # deterministic replacements for the three historical exclusions and any
    # failures discovered inside that window.
    training_window_indices = {
        int(item["ordered_index"]) for item in training_items if int(item["ordered_index"]) >= 219
    }
    forward_by_index: dict[int, dict[str, Any]] = {}
    window_missing = 0
    extras: list[dict[str, Any]] = []
    for item in forward_items:
        idx = int(item["ordered_index"])
        if idx <= 252:
            row = ensure_forward_row(item)
            if row is None:
                window_missing += 1
            else:
                forward_by_index[idx] = row
                by_index[idx] = row
            continue
        required_extras = len(KNOWN_STABLE_FAILURES) + window_missing
        if len(extras) >= required_extras:
            break
        row = ensure_forward_row(item)
        if row is not None:
            extras.append(row)
            replacement_indices.append(idx)
    required_extras = len(KNOWN_STABLE_FAILURES) + window_missing
    if len(forward_by_index) < len(training_window_indices) - window_missing or len(extras) < required_extras:
        atomic_json(root / "evidence" / "state.json", {
            "status": "FORWARD_POOL_INCOMPLETE",
            "qualified_training_window": len(forward_by_index),
            "required_training_window": len(training_window_indices),
            "window_missing": window_missing,
            "qualified_replacements": len(extras),
            "required_replacements": required_extras,
            "model_calls": 0,
        })
        return 3

    # Assign the fixed proposal roles, replacing only the three excluded
    # training identities with the first three forward-qualified rows.
    primary_rows = [by_index[int(item["ordered_index"])] for item in primary_items]
    alternate_rows = [by_index[int(item["ordered_index"])] for item in alternate_items]
    if any(row.get("status") not in {"RUNTIME_QUALIFIED", "RUNTIME_QUALIFIED_WITH_TRANSIENT_R1_HISTORY"} for row in primary_rows + alternate_rows):
        raise RuntimeError("blind proposal row is not qualified after r2 gate")
    training_rows: list[dict[str, Any]] = []
    replacements_iter = iter(extras)
    for item in training_items:
        idx = int(item["ordered_index"])
        if idx in KNOWN_STABLE_FAILURES or idx >= 219 and idx not in forward_by_index:
            replacement = next(replacements_iter)
            replacement = dict(replacement)
            replacement["replacement_for_ordered_index"] = idx
            training_rows.append(replacement)
        elif idx in by_index and by_index[idx].get("status") in {
            "RUNTIME_QUALIFIED", "RUNTIME_QUALIFIED_WITH_TRANSIENT_R1_HISTORY",
            "RUNTIME_QUALIFIED_AFTER_TRANSIENT_INFRA_RETRY",
        }:
            training_rows.append(by_index[idx])
        else:
            raise RuntimeError(f"missing historical qualified row for training index {idx}")
    if len(training_rows) != TRAINING_COUNT:
        raise RuntimeError(f"training row count mismatch: {len(training_rows)}")

    history = {
        "historical_preserved_qualified": 81,
        "forward_attempt_count": sum(1 + retry_counts.get(int(row["ordered_index"]), 0) for row in forward_rows) + len(forward_excluded),
        "forward_excluded_count": len(forward_excluded),
        "replacement_indices": replacement_indices,
    }
    summary = write_final_manifests(root=root, ordered=ordered, primary=primary_rows, alternates=alternate_rows, training=training_rows, history=history)
    atomic_json(root / "evidence" / "exclusion_retry_ledger.json", {
        "schema_version": "formal_v23_forward_only_exclusion_retry_ledger_v1",
        "stable_historical_exclusions": sorted(KNOWN_STABLE_FAILURES),
        "forward_excluded": forward_excluded,
        "retry_counts": retry_counts,
        "replacement_indices": replacement_indices,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
    })
    atomic_json(root / "evidence" / "state.json", summary)
    print(json.dumps(summary, sort_keys=True), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--ordered-universe", type=Path, required=True)
    parser.add_argument("--replay-rows", type=Path, required=True)
    parser.add_argument("--blind-proposal", type=Path, required=True)
    parser.add_argument("--training-proposal", type=Path, required=True)
    parser.add_argument("--source-base", type=Path, action="append", required=True)
    parser.add_argument("--staged-root", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--build-timeout-s", type=float, default=1800.0)
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
