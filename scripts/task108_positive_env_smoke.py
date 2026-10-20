#!/usr/bin/env python3
"""One-shot, model-free Task108 certified-reference positive environment smoke."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Mapping


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_ROOT = REPO_ROOT / "scripts"
if str(SCRIPTS_ROOT) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_ROOT))
import task106_real_env_smoke as task106


TASK108_RUN_ID = "task108-train-only-positive-smoke-20261020"
OUTPUT_PARENT = Path("/mnt/data/ywj")
TASK108_RUN_ROOT = Path("/mnt/data/ywj/task108_positive_env_smoke_20261020")
TASK108_QUALIFICATION_ROOT = Path(
    "/mnt/data/ywj/task108_positive_env_smoke_20261020_qualification_v2"
)
TASK108_CONTROL = "certified_reference_positive"
TASK108_CLAIM_NAME = "TASK108_EXECUTION_CLAIM.json"
TASK108_PREFLIGHT_NAME = "TASK108_PREFLIGHT.json"
TASK108_QUALIFICATION_NAME = "TASK108_QUALIFICATION.json"
TASK108_FAILURE_NAME = "TASK108_FAILURE.json"
TASK108_SUMMARY_NAME = "TASK108_SUMMARY.json"
TASK108_PHASE_NAME = "TASK108_PHASE.json"
TASK108_BUDGET = {
    "tasks": 1,
    "positive_controls": 1,
    "real_termigen_instances_max": 1,
    "certified_reference_commands": 1,
    "fake_inference_calls_max": 2,
    "real_model_loads": 0,
    "api_calls": 0,
    "gpu": 0,
    "training_updates": 0,
    "dev40": 0,
    "automatic_retries": 0,
}


class Task108GateError(RuntimeError):
    pass


def _source_commit_ok(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{40}", value))


def _runtime_files(repo_root: Path) -> list[Path]:
    helper = task106._runtime_files(repo_root)
    files = [repo_root / "scripts/task108_positive_env_smoke.py", *helper]
    unique: dict[str, Path] = {path.relative_to(repo_root).as_posix(): path for path in files}
    return [unique[key] for key in sorted(unique)]


def _runtime_bundle_identity(repo_root: Path) -> tuple[str, list[dict[str, str]]]:
    entries: list[dict[str, str]] = []
    for path in _runtime_files(repo_root):
        if not path.is_file():
            raise Task108GateError(f"missing Task108 runtime source: {path.name}")
        entries.append({"path": path.relative_to(repo_root).as_posix(),
                        "sha256": task106.sha256_file(path)})
    canonical = "\n".join(f"{item['sha256']}  {item['path']}" for item in entries).encode()
    return hashlib.sha256(canonical).hexdigest(), entries


def _validate_runtime_manifest(repo_root: Path,
                               entries: list[dict[str, str]]) -> None:
    manifest = repo_root / "handoff/task108/RUNTIME_SHA256SUMS.txt"
    if not manifest.is_file():
        raise Task108GateError("Task108 runtime SHA256 manifest is missing")
    expected: dict[str, str] = {}
    try:
        for line in manifest.read_text(encoding="utf-8").splitlines():
            if not line:
                continue
            digest, path = line.split("  ", 1)
            if not re.fullmatch(r"[0-9a-f]{64}", digest) or path in expected:
                raise ValueError
            expected[path] = digest
    except (ValueError, OSError) as exc:
        raise Task108GateError("Task108 runtime hash manifest is malformed") from exc
    observed = {item["path"]: item["sha256"] for item in entries}
    if expected != observed:
        raise Task108GateError("Task108 runtime files differ from the committed hash manifest")


def _set_task108_roots() -> None:
    # Reuse only Task107-verified component logic.  The Task106 paths on the
    # remote host are never used by this runner.
    task106.RUN_ROOT = TASK108_RUN_ROOT
    task106.QUALIFICATION_ROOT = TASK108_QUALIFICATION_ROOT


def _assert_fresh_paths(*, allow_qualified_directory: bool = False) -> None:
    if os.path.lexists(TASK108_RUN_ROOT):
        raise Task108GateError("Task108 run root already exists; refusing reuse or retry")
    qualification_exists = os.path.lexists(TASK108_QUALIFICATION_ROOT)
    if qualification_exists and not allow_qualified_directory:
        raise Task108GateError("Task108 qualification path already exists; refusing reuse")
    if allow_qualified_directory and qualification_exists:
        if TASK108_QUALIFICATION_ROOT.is_symlink() or not TASK108_QUALIFICATION_ROOT.is_dir():
            raise Task108GateError("Task108 qualification path is not a private directory")
    if TASK108_RUN_ROOT.parent != OUTPUT_PARENT:
        raise Task108GateError("Task108 run root escaped the frozen output parent")
    if TASK108_QUALIFICATION_ROOT.parent != OUTPUT_PARENT:
        raise Task108GateError("Task108 qualification root escaped the frozen output parent")
    if TASK108_RUN_ROOT == TASK108_QUALIFICATION_ROOT:
        raise Task108GateError("Task108 run and qualification roots must be distinct")


def _assert_no_conflicting_instance() -> None:
    command = [str(task106.APPTAINER_DEFAULT), "instance", "list"]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Task108GateError("cannot verify active TermiGen instance list") from exc
    if result.returncode != 0:
        raise Task108GateError("Apptainer instance-list check failed")
    # Do not print or persist unrelated instance names.  Only the exact frozen
    # task identifier is relevant to this one-task smoke.
    if task106.TASK_ID in (result.stdout + "\n" + result.stderr):
        raise Task108GateError("a potentially conflicting instance for the frozen task is active")


def _validate_frozen_contract(gate: Mapping[str, Any]) -> None:
    if gate.get("status") != "PASS" or gate.get("task_id") != task106.TASK_ID:
        raise Task108GateError("Task106 frozen-input preflight did not pass for the selected TRAIN task")
    if gate.get("sif_sha256") != task106.EXPECTED_SIF_SHA256:
        raise Task108GateError("Task108 SIF identity differs from the frozen contract")
    if gate.get("reference_rollout_id") != task106.REFERENCE_ROLLOUT_ID:
        raise Task108GateError("Task108 reference rollout identity differs from the frozen contract")
    if gate.get("reference_command_sha256") != task106.EXPECTED_REFERENCE_COMMAND_SHA256:
        raise Task108GateError("Task108 reference command identity differs from the frozen contract")
    if gate.get("heldout_overlap") is not False:
        raise Task108GateError("selected TRAIN task is not proven disjoint from heldout tasks")


def build_preflight_record(repo_root: Path, source_commit: str,
                           *, allow_qualified_directory: bool = False) -> dict[str, Any]:
    if not _source_commit_ok(source_commit):
        raise Task108GateError("a full 40-character Task108 source commit is required")
    _assert_fresh_paths(allow_qualified_directory=allow_qualified_directory)
    _set_task108_roots()
    frozen = task106.preflight()
    _validate_frozen_contract(frozen)
    frozen = dict(frozen)
    frozen["controls"] = [TASK108_CONTROL]
    _assert_no_conflicting_instance()
    code_sha, runtime_entries = _runtime_bundle_identity(repo_root)
    _validate_runtime_manifest(repo_root, runtime_entries)
    return {
        "schema": "task108_positive_only_preflight_v1",
        "status": "PASS",
        "run_id": TASK108_RUN_ID,
        "source_commit": source_commit,
        "runtime_bundle_sha256": code_sha,
        "runtime_files": runtime_entries,
        "task_id": task106.TASK_ID,
        "control": TASK108_CONTROL,
        "controls": [TASK108_CONTROL],
        "reference_rollout_id": task106.REFERENCE_ROLLOUT_ID,
        "reference_command_sha256": task106.EXPECTED_REFERENCE_COMMAND_SHA256,
        "expected_verifier_reward": 1.0,
        "run_root": str(TASK108_RUN_ROOT),
        "run_root_absent": True,
        "qualification_root": str(TASK108_QUALIFICATION_ROOT),
        "qualification_root_absent": not os.path.lexists(TASK108_QUALIFICATION_ROOT),
        "claim_absent": True,
        "active_matching_instances": 0,
        "frozen_environment_gate": frozen,
        "budget": dict(TASK108_BUDGET),
        "raw_evidence_policy": "server_only_not_uploaded",
    }


def _write_phase(run_root: Path, phase: str) -> None:
    task106._write_replace(run_root / TASK108_PHASE_NAME, {
        "run_id": TASK108_RUN_ID,
        "phase": phase,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "claim_consumed": (run_root / TASK108_CLAIM_NAME).is_file(),
    })


def _persist_failure(run_root: Path, exc: Exception, phase: str) -> bool:
    record = {
        "schema": "task108_failure_v1",
        "status": "FAILED / ONE_SHOT_CONSUMED",
        "failed_at_utc": datetime.now(timezone.utc).isoformat(),
        "run_id": TASK108_RUN_ID,
        "phase": phase,
        "exception_type": type(exc).__name__,
        "exception_message_sha256": hashlib.sha256(
            str(exc).encode("utf-8", errors="replace")
        ).hexdigest(),
        "exception_message_redacted": True,
        "no_retry": True,
    }
    try:
        task106._write_exclusive(run_root / TASK108_FAILURE_NAME, record)
        return True
    except FileExistsError:
        return False


def qualify(repo_root: Path, source_commit: str) -> dict[str, Any]:
    preflight = build_preflight_record(repo_root, source_commit)
    code_sha = preflight["runtime_bundle_sha256"]
    qualification = task106.qualify_pinned_source(
        repo_root, TASK108_QUALIFICATION_ROOT, source_commit, code_sha
    )
    qualification = {
        **qualification,
        "schema": "task108_pinned_skyrl_qualification_v1",
        "run_id": TASK108_RUN_ID,
        "control": TASK108_CONTROL,
        "runtime_files": preflight["runtime_files"],
    }
    task106._write_exclusive(
        TASK108_QUALIFICATION_ROOT / TASK108_QUALIFICATION_NAME, qualification
    )
    return {"status": "PASS", "preflight": preflight, "qualification": qualification}


def _load_qualification(preflight: Mapping[str, Any]) -> dict[str, Any]:
    path = TASK108_QUALIFICATION_ROOT / TASK108_QUALIFICATION_NAME
    if not path.is_file():
        raise Task108GateError("Task108 pinned SkyRL qualification is missing")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Task108GateError("Task108 pinned SkyRL qualification is unreadable") from exc
    if (value.get("status") != "PASS"
            or value.get("source_commit") != preflight["source_commit"]
            or value.get("runtime_bundle_sha256") != preflight["runtime_bundle_sha256"]
            or value.get("upstream_commit") != task106.EXPECTED_SKYRL_COMMIT
            or value.get("upstream_sha256") != task106.EXPECTED_SKYRL_SHA256
            or value.get("patched_agent_loop_sha256") is None):
        raise Task108GateError("Task108 qualification does not bind to this runner and pinned source")
    patched = (TASK108_QUALIFICATION_ROOT / "runtime_assembly" / task106.SKYRL_RELATIVE)
    if not patched.is_file() or task106.sha256_file(patched) != value["patched_agent_loop_sha256"]:
        raise Task108GateError("qualified Task108 pinned SkyRL source changed")
    return value


def launch(repo_root: Path, source_commit: str) -> dict[str, Any]:
    # All gates are re-evaluated in the same process immediately before claim.
    preflight = build_preflight_record(
        repo_root, source_commit, allow_qualified_directory=True
    )
    qualification = _load_qualification(preflight)
    if os.path.lexists(TASK108_RUN_ROOT):
        raise Task108GateError("Task108 run root appeared after preflight; refusing claim")
    task106._validate_live_inputs(preflight["frozen_environment_gate"])
    code_sha, runtime_entries = _runtime_bundle_identity(repo_root)
    _validate_runtime_manifest(repo_root, runtime_entries)
    if code_sha != preflight["runtime_bundle_sha256"]:
        raise Task108GateError("Task108 runtime code changed after preflight")
    # Repeat the conflict check at the irreversible boundary.
    _assert_no_conflicting_instance()
    responses, reference_identity = task106._load_certified_reference()
    if len(responses) != 2 or reference_identity["rollout_id"] != task106.REFERENCE_ROLLOUT_ID:
        raise Task108GateError("frozen positive reference is not exactly two authenticated turns")

    previous_umask = os.umask(0o077)
    try:
        TASK108_RUN_ROOT.mkdir(mode=0o700, parents=False, exist_ok=False)
    finally:
        os.umask(previous_umask)
    claim = {
        "schema": "task108_positive_only_one_shot_claim_v1",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": "CONSUMED",
        "run_id": TASK108_RUN_ID,
        "source_commit": source_commit,
        "runtime_bundle_sha256": code_sha,
        "runtime_files": runtime_entries,
        "qualification": qualification,
        "preflight": preflight,
        "budget": preflight["budget"],
        "no_retry": True,
    }
    claim_path = TASK108_RUN_ROOT / TASK108_CLAIM_NAME
    try:
        task106._write_exclusive(claim_path, claim)
    except Exception as exc:
        if claim_path.is_file():
            _persist_failure(TASK108_RUN_ROOT, exc, "claim_creation.uncertain")
        raise
    current_phase = "post_claim.initialize"

    def phase(value: str) -> None:
        nonlocal current_phase
        current_phase = value
        _write_phase(TASK108_RUN_ROOT, value)

    previous_cuda_visibility = os.environ.get("CUDA_VISIBLE_DEVICES")
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    try:
        task106._write_exclusive(TASK108_RUN_ROOT / TASK108_PREFLIGHT_NAME, preflight)
        phase("post_claim.verify_frozen_inputs")
        task106._validate_live_inputs(preflight["frozen_environment_gate"])
        current_sha, current_entries = _runtime_bundle_identity(repo_root)
        _validate_runtime_manifest(repo_root, current_entries)
        if current_sha != code_sha:
            raise Task108GateError("Task108 runtime source changed after claim")
        phase("certified_reference_positive.agent_loop")
        result = task106._run_control(
            repo_root,
            TASK108_RUN_ROOT,
            TASK108_CONTROL,
            task106._load_task_row(),
            responses,
            1.0,
            task106.EXPECTED_REFERENCE_COMMAND_SHA256,
            source_commit,
            code_sha,
            qualification["patched_agent_loop_sha256"],
            phase_callback=phase,
            run_id=TASK108_RUN_ID,
        )
        if result.get("inference_request_count") != 2:
            raise Task108GateError("positive control did not consume exactly two fake inference calls")
        if result.get("tool_command_count") != 1 or result.get("verifier_reward") != 1.0:
            raise Task108GateError("positive control command count or real Verifier reward mismatch")
        if not result.get("hash_chain_valid") or not result.get("completion_event_valid"):
            raise Task108GateError("positive control receipt is incomplete or invalid")
        phase("certified_reference_positive.persist_control_result")
        task106._write_exclusive(
            TASK108_RUN_ROOT / "controls" / TASK108_CONTROL / "CONTROL_RESULT.json", result
        )
        summary = {
            "schema": "task108_positive_only_summary_v1",
            "status": "PASS",
            "run_id": TASK108_RUN_ID,
            "task_id": task106.TASK_ID,
            "control": TASK108_CONTROL,
            "run_root": str(TASK108_RUN_ROOT),
            "source_commit": source_commit,
            "runtime_bundle_sha256": code_sha,
            "pinned_skyrl_commit": task106.EXPECTED_SKYRL_COMMIT,
            "patched_skyrl_source_sha256": qualification["patched_agent_loop_sha256"],
            "sif_sha256": task106.EXPECTED_SIF_SHA256,
            "task_tree_sha256": task106.EXPECTED_TASK_TREE_SHA256,
            "verifier_tree_sha256": task106.EXPECTED_TESTS_TREE_SHA256,
            "reference_rollout_id": task106.REFERENCE_ROLLOUT_ID,
            "reference_command_sha256": task106.EXPECTED_REFERENCE_COMMAND_SHA256,
            "real_termigen_instances": 1,
            "fake_inference_calls": result["inference_request_count"],
            "real_model_loads": 0,
            "api_calls": 0,
            "gpu": 0,
            "training_updates": 0,
            "dev40": 0,
            "positive_control": result,
            "raw_evidence_policy": "server_only_not_uploaded_to_GitHub",
        }
        task106._write_exclusive(TASK108_RUN_ROOT / TASK108_SUMMARY_NAME, summary)
        return summary
    except Exception as exc:
        _persist_failure(TASK108_RUN_ROOT, exc, current_phase)
        raise
    finally:
        if previous_cuda_visibility is None:
            os.environ.pop("CUDA_VISIBLE_DEVICES", None)
        else:
            os.environ["CUDA_VISIBLE_DEVICES"] = previous_cuda_visibility


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "qualify", "launch"), required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--confirm-one-shot-positive-control", action="store_true")
    args = parser.parse_args()
    try:
        if args.mode == "preflight":
            result = build_preflight_record(REPO_ROOT, args.source_commit)
        elif args.mode == "qualify":
            result = qualify(REPO_ROOT, args.source_commit)
        else:
            if not args.confirm_one_shot_positive_control:
                raise Task108GateError("explicit one-shot confirmation flag is required")
            result = launch(REPO_ROOT, args.source_commit)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0
    except Exception as exc:
        # Do not expose the frozen command, assistant response, stdout/stderr,
        # exception text, credentials, or unrelated active instance names.
        print(json.dumps({
            "status": "BLOCKED" if isinstance(exc, (Task108GateError, task106.GateError)) else "FAILED",
            "exception_type": type(exc).__name__,
            "message_sha256": hashlib.sha256(
                str(exc).encode("utf-8", errors="replace")
            ).hexdigest(),
            "message_redacted": True,
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
