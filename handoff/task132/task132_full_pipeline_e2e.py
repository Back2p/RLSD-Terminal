#!/usr/bin/env python3
"""Same-commit Task132 synthetic Docker E2E through the production state machine."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "handoff/task132/runtime"))
import task132_runner as runner


def write_exclusive_text(path: Path, value: str, mode: int = 0o600) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def run(preflight_path: Path, code_commit: str) -> dict[str, object]:
    if sys.version.split()[0] != "3.12.14":
        raise runner.GateError(f"fixed server Python must be 3.12.14, observed {sys.version.split()[0]}")
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise runner.GateError("Task132 E2E must run with CUDA_VISIBLE_DEVICES empty")
    checkout = runner.core.verify_git_identity(REPO_ROOT, code_commit)
    preflight = runner.validate_preflight_record(preflight_path, REPO_ROOT, code_commit)
    attempt = preflight_path.parent
    e2e_root = attempt / "e2e"
    if e2e_root.exists():
        raise runner.GateError("Task132 E2E output already exists; refusing rerun")
    if runner.RUN_ROOT.exists():
        raise runner.GateError("Task132 formal run root must remain absent during synthetic E2E")
    e2e_root.mkdir(mode=0o700)

    before = runner.core.verify_image_and_daemon()
    if before["docker_root_free_bytes"] <= runner.MIN_DOCKER_FREE_BYTES:
        raise runner.GateError("Docker root is below the 40 GiB safety floor")
    runner.verify_task132_containers_absent()
    task130_before = runner.verify_task130_immutable()
    if task130_before != preflight["base"]["task130_immutable_tree"]:
        raise runner.GateError("Task130 immutable historical root changed after preflight")

    bundle_dir = REPO_ROOT / "handoff/task132/runtime"
    runtime, synthetic_runtime_identity = runner.create_e2e_runtime(
        bundle_dir, e2e_root, hashlib.sha256(runner.SYNTHETIC_SOLUTION.encode("utf-8")).hexdigest(),
    )
    deps_source = Path(preflight["pytest_dependency_path"])
    deps_target = e2e_root / "pytest_deps"
    shutil.copytree(deps_source, deps_target)
    deps_identity = runner.verify_task132_pytest_dependencies(deps_target)
    if deps_identity != preflight["pytest_dependency_identity"]:
        raise runner.GateError("Task132 E2E dependency copy differs from preflight")

    pipeline_root = e2e_root / "pipeline"
    pipeline_root.mkdir(mode=0o700)
    (pipeline_root / "evidence").mkdir(mode=0o700)
    (pipeline_root / "runs").mkdir(mode=0o700)
    events_path = pipeline_root / "events.jsonl"
    events_path.open("x", encoding="utf-8").close()
    contract = runner.load_contract(bundle_dir)
    baseline_free = before["docker_root_free_bytes"]
    phase_contexts: dict[str, dict[str, object]] = {}

    def prepare_phase(phase: str) -> dict[str, object]:
        stage, evidence, logs = runner.core.create_phase_dirs(pipeline_root, phase)
        tests, home = stage / "tests", stage / "home"
        tests.mkdir(mode=0o700)
        home.mkdir(mode=0o700)
        (home / "logs").mkdir(mode=0o700)
        write_exclusive_text(tests / "test_initial_state.py", runner.INITIAL_TESTS)
        if phase == "pristine":
            test_source = runner.PRISTINE_TESTS
        elif phase == "reference":
            test_source = runner.REFERENCE_TESTS
        else:
            test_source = "def test_engineering_placeholder():\n    assert True\n"
        test_file = tests / "test_case.py"
        write_exclusive_text(test_file, test_source)
        synthetic_case = None
        if phase in {"pristine", "reference"}:
            synthetic_case = runner.task132_synthetic_case(
                phase, test_file, synthetic_runtime_identity["synthetic_solution_sha256"],
            )
            write_exclusive_text(
                tests / "TASK132_SYNTHETIC_CASE.json",
                json.dumps(synthetic_case, sort_keys=True, indent=2) + "\n",
            )
        name = f"task132-e2e-{phase}"
        command = [
            "docker", "run", "--rm", "--pull=never", "--name", name,
            "--label", f"{runner.TASK132_LABEL_KEY}={runner.TASK132_LABEL}",
            "--label", f"{runner.TASK132_LABEL_KEY}.phase=engineering-e2e",
            "--cpus=1", "--memory=2g", "--pids-limit=256", "--network", "none",
            "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
            "--env", "CUDA_VISIBLE_DEVICES=", "--env", "PYTHONDONTWRITEBYTECODE=1",
            "--env", "PYTHONPATH=/task132-deps", "--env", "PYTHONNOUSERSITE=1",
            "--env", "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1", "--env", "NO_COLOR=1",
        ]
        command.extend(runner.task132_mount_args(runtime, tests, evidence, logs, home_dir=home))
        command.extend([
            "--entrypoint", "/bin/bash", runner.IMAGE_ID,
            "/task132/task132_synthetic_phase.sh", phase,
        ])
        context = {
            "stage": stage, "evidence": evidence, "logs": logs, "tests": tests,
            "home": home, "name": name, "command": command,
            "synthetic_case": synthetic_case,
            "event_fields": {
                "task_namespace": "TASK132", "engineering_only": True,
                "container_name": name, "network": "none", "docker_image_id": runner.IMAGE_ID,
                "container_argv_sha256": hashlib.sha256(
                    json.dumps(command, separators=(",", ":")).encode("utf-8")
                ).hexdigest(),
            },
        }
        phase_contexts[phase] = context
        return context

    def execute_phase(phase: str, context: dict[str, object]) -> dict[str, object]:
        result = runner.core.run_container_once(
            context["command"], phase=phase,
            log_path=pipeline_root / f"{phase}.docker.log",
            docker_root=Path(before["docker_root"]), baseline_free=baseline_free,
            timeout_seconds=180, disk_log_path=pipeline_root / f"{phase}.docker-disk.tsv",
            container_name=str(context["name"]),
            owner_label_key=runner.TASK132_LABEL_KEY,
            owner_label_value=runner.TASK132_LABEL,
        )
        result["evidence_dir"] = str(context["evidence"])
        result["logs_dir"] = str(context["logs"])
        return result

    def validate_phase(phase: str, result: dict[str, object], context: dict[str, object]) -> dict[str, object]:
        kwargs = {}
        if context.get("synthetic_case") is not None:
            kwargs["synthetic_case"] = context["synthetic_case"]
        return runner.core.validate_stage(
            phase, result, contract, identity_namespace="TASK132", **kwargs,
        )

    def emit_event(event: dict[str, object]) -> None:
        runner.core.append_event(events_path, event | {
            "at_utc": runner.core.utc_now(), "task_namespace": "TASK132", "engineering_only": True,
        })

    def persist_phase_result(phase: str, result: dict[str, object]) -> None:
        runner.write_exclusive_json(
            pipeline_root / "evidence" / f"{phase.upper().replace('-', '_')}_RESULT.json",
            {"schema": "TASK132_SYNTHETIC_PHASE_RESULT_V1", "phase": phase,
             "engineering_only": True, "result": result},
        )

    pipeline = runner.core.orchestrate_four_phases(
        prepare_phase=prepare_phase, execute_phase=execute_phase,
        validate_phase=validate_phase, emit_event=emit_event,
        persist_phase_result=persist_phase_result,
    )
    summary = runner.core.build_pipeline_summary(
        pipeline,
        {
            "task_namespace": "TASK132", "code_commit": code_commit,
            "task_id": runner.TASK_ID, "image_id": runner.IMAGE_ID,
            "preflight_receipt_sha256": runner.sha256_file(preflight_path),
        },
        synthetic_only=True, synthetic_namespace="TASK132",
    )
    runner.validate_summary_namespace(summary, synthetic=True)
    summary_path = pipeline_root / "evidence" / "TASK132_SYNTHETIC_SUMMARY.json"
    summary_check = runner.core.write_and_revalidate_summary(summary_path, summary)
    starts = [event for event in (json.loads(line) for line in events_path.read_text().splitlines())
              if event.get("event") == "phase_started"]
    validated = [event for event in (json.loads(line) for line in events_path.read_text().splitlines())
                 if event.get("event") == "phase_validated"]
    if ([event.get("phase") for event in starts] != list(runner.PHASE_SEQUENCE)
            or [event.get("phase") for event in validated] != list(runner.PHASE_SEQUENCE)):
        raise runner.GateError("Task132 E2E phase event sequence is incomplete")
    if any((e2e_root / forbidden).exists() for forbidden in (
        "TASK132_QUALIFICATION_CLAIM.json", "TASK132_RUN_STARTED.json", "TASK132_FINAL_CLAIM.json",
    )):
        raise runner.GateError("Task132 synthetic E2E produced a formal Claim or run receipt")
    after = runner.core.verify_image_and_daemon()
    growth = baseline_free - after["docker_root_free_bytes"]
    if after["docker_root_free_bytes"] <= runner.MIN_DOCKER_FREE_BYTES or growth >= runner.GROWTH_STOP_BYTES:
        raise runner.GateError("Task132 E2E Docker storage safety limit reached")
    runner.verify_task132_containers_absent()
    if runner.verify_task130_immutable() != task130_before:
        raise runner.GateError("Task130 immutable root changed during Task132 E2E")

    return {
        "schema": "TASK132_FULL_PIPELINE_E2E_V1",
        "status": "TASK132_FULL_ORCHESTRATION_ENGINEERING_PASS",
        "checked_at_utc": runner.core.utc_now(),
        "code_commit": code_commit, "source_checkout": checkout,
        "host_runtime_identity": runner.host_runtime_identity(REPO_ROOT),
        "preflight_receipt_sha256": runner.sha256_file(preflight_path),
        "runtime_identity": preflight["runtime_identity"],
        "pytest_dependency_identity": preflight["pytest_dependency_identity"],
        "synthetic_runtime_identity": synthetic_runtime_identity,
        "cpu_regressions": preflight["cpu_regressions"],
        "pipeline": {
            "phase_sequence": list(runner.PHASE_SEQUENCE),
            "phase_started_count": len(starts), "phase_validated_count": len(validated),
            "phase_statuses": {
                phase: pipeline["phase_results"][phase]["validation_status"]
                for phase in runner.PHASE_SEQUENCE
            },
            "pristine_reward": pipeline["phase_results"]["pristine"]["verifier"]["reward"],
            "reference_reward": pipeline["phase_results"]["reference"]["verifier"]["reward"],
            "snapshot_comparisons": pipeline["comparison_to_pristine"],
            "summary_status": summary["status"], "summary_revalidation": summary_check["status"],
            "summary_relative_path": str(summary_path.relative_to(e2e_root)),
            "summary_sha256": summary_check["summary_sha256"],
            "events_relative_path": str(events_path.relative_to(e2e_root)),
            "events_sha256": runner.sha256_file(events_path),
        },
        "docker_root_free_before_bytes": baseline_free,
        "docker_root_free_after_bytes": after["docker_root_free_bytes"],
        "docker_root_growth_bytes": growth,
        "network": "none", "gpu": False,
        "frozen_task_verifier_executed": False,
        "frozen_reference_solution_executed": False,
        "formal_claim_created": False, "run_started_created": False,
        "image_built_or_pulled": False,
    }


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("preflight_record", type=Path)
    parser.add_argument("code_commit")
    args = parser.parse_args()
    try:
        record = run(args.preflight_record, args.code_commit)
        output = args.preflight_record.parent / "e2e" / "TASK132_FULL_PIPELINE_E2E_RESULTS.json"
        runner.write_exclusive_json(output, record)
        print(json.dumps(record, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:
        blocked = {
            "schema": "TASK132_FULL_PIPELINE_E2E_V1", "status": "ENGINEERING_GATE_BLOCKED",
            "error_type": type(exc).__name__, "reason": str(exc)[:500],
            "formal_claim_created": False, "run_started_created": False,
        }
        print(json.dumps(blocked, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
