#!/usr/bin/env python3
"""Real-Docker synthetic four-phase run through Task130's production orchestration core."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "handoff/task130/runtime"))
import task130_runner as runner


INITIAL_TESTS = """\
def test_initial_path_is_rooted():
    from pathlib import Path
    assert Path('/home/user').is_dir()

def test_logs_directory_is_present():
    from pathlib import Path
    assert Path('/home/user/logs').is_dir()

def test_synthetic_runtime_is_python():
    import sys
    assert sys.version_info.major == 3
"""

PRISTINE_TESTS = """\
from pathlib import Path

def test_case_0():
    assert False, 'synthetic expected negative'

def test_case_1():
    assert False, 'synthetic expected negative'

def test_case_2():
    Path('/home/user/task131-output-a.txt').read_text()

def test_case_3():
    Path('/home/user/task131-output-b.txt').read_text()
"""

REFERENCE_TESTS = """\
from pathlib import Path

def test_case_0():
    assert Path('/home/user/task131-output-a.txt').read_text() == 'synthetic-a\\n'

def test_case_1():
    assert Path('/home/user/task131-output-b.txt').read_text() == 'synthetic-b\\n'

def test_case_2():
    assert Path('/home/user/task131-output-a.txt').is_file()

def test_case_3():
    assert Path('/home/user/task131-output-b.txt').is_file()
"""

SYNTHETIC_SOLUTION = """#!/usr/bin/env bash
set -eu
printf 'synthetic-a\\n' > /home/user/task131-output-a.txt
printf 'synthetic-b\\n' > /home/user/task131-output-b.txt
printf '%s\\n' 'synthetic reference action complete'
"""

NORMALIZATION = "Excludes mtimes, container ID/hostname, and other ephemeral metadata."


def sha256(path: Path) -> str:
    return runner.sha256_file(path)


def write_exclusive_text(path: Path, value: str, mode: int = 0o600) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, mode)


def build_case(phase: str, test_file: Path, solution_sha: str) -> dict[str, object]:
    expected_ids = [
        hashlib.sha256(f"test_case::test_case_{index}".encode("utf-8")).hexdigest()
        for index in range(4)
    ]
    absences = {}
    if phase == "pristine":
        for index, path in {
            2: "/home/user/task131-output-a.txt",
            3: "/home/user/task131-output-b.txt",
        }.items():
            absences[expected_ids[index]] = hashlib.sha256(path.encode("utf-8")).hexdigest()
    return {
        "schema": "TASK130_SYNTHETIC_CASE_V1",
        "case_id": f"synthetic-task131-{phase}",
        "test_file_sha256": sha256(test_file),
        "phase": phase,
        "expected_case_id_sha256": expected_ids,
        "negative_absence_allowlist": absences,
        "solution_sha256": solution_sha,
        "purpose": "Task131 synthetic engineering only; no frozen task, verifier, or solution inputs",
    }


def stage_runtime(bundle: Path, attempt: Path) -> tuple[Path, dict[str, object]]:
    expected = runner.parse_runtime_manifest(bundle)
    runtime = attempt / "runtime"
    runtime.mkdir(mode=0o700)
    for name, digest in expected.items():
        shutil.copyfile(bundle / name, runtime / name)
        os.chmod(runtime / name, 0o644)
        if sha256(runtime / name) != digest:
            raise runner.GateError(f"Task130 runtime file copy mismatch: {name}")
    shutil.copyfile(bundle / runner.RUNTIME_MANIFEST_NAME, runtime / runner.RUNTIME_MANIFEST_NAME)
    os.chmod(runtime / runner.RUNTIME_MANIFEST_NAME, 0o644)
    synthetic_script = REPO_ROOT / "handoff/task130/runtime/task131_synthetic_phase.sh"
    shutil.copyfile(synthetic_script, runtime / synthetic_script.name)
    os.chmod(runtime / synthetic_script.name, 0o644)
    solution = runtime / "solve.sh"
    write_exclusive_text(solution, SYNTHETIC_SOLUTION, 0o600)
    deps = attempt / "pytest_deps"
    deps_identity = runner.stage_pytest_dependencies(deps)
    return runtime, {
        "runtime_files_sha256": expected,
        "runtime_manifest_sha256": sha256(runtime / runner.RUNTIME_MANIFEST_NAME),
        "synthetic_phase_script_sha256": sha256(runtime / synthetic_script.name),
        "synthetic_solution_sha256": sha256(solution),
        "synthetic_solution_mode_octal": format(solution.stat().st_mode & 0o777, "03o"),
        "pytest_dependencies": deps_identity,
    }


def verify_engineering_boundaries(root: Path) -> None:
    forbidden = {
        "TASK130_QUALIFICATION_CLAIM.json", "RUN_STARTED.json", "TASK130_RUN_STARTED.json",
        "TASK130_SINGLE_ENV_RESULT.json", "TASK130_ENV_QUALIFICATION_CLAIM.json",
    }
    observed = {path.name for path in root.rglob("*") if path.is_file()}
    if forbidden & observed:
        raise runner.GateError("synthetic E2E output contains a formal run/claim filename")


def run_e2e(bundle: Path, attempt: Path, code_commit: str) -> dict[str, object]:
    if sys.version.split()[0] != "3.12.14":
        raise runner.GateError(f"fixed server Python must be 3.12.14, observed {sys.version.split()[0]}")
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "":
        raise runner.GateError("Task131 process must run with CUDA_VISIBLE_DEVICES empty")
    source_checkout = runner.verify_git_identity(REPO_ROOT, code_commit)
    if attempt.exists():
        raise runner.GateError("Task131 engineering output already exists; refusing reuse")
    if attempt == runner.TASK130_ROOT or runner.TASK130_ROOT in attempt.parents:
        raise runner.GateError("Task131 output cannot be under the immutable Task130 root")
    if not attempt.parent.is_dir() or not os.access(attempt.parent, os.W_OK):
        raise runner.GateError("Task131 parent directory is not writable")

    base = runner.verify_image_and_daemon()
    if base["docker_root_free_bytes"] <= runner.MIN_DOCKER_FREE_BYTES:
        raise runner.GateError("Docker root is below the 40 GiB safety floor")
    if runner.docker_output([
        "docker", "ps", "-aq", "--filter", f"label={runner.TASK131_LABEL_KEY}={runner.TASK131_LABEL}"
    ]):
        raise runner.GateError("an existing Task131-labelled container is present")

    attempt.mkdir(mode=0o700, parents=True)
    cpu_result = runner.run_cpu_tests(REPO_ROOT, attempt / "cpu-tests.log")
    if cpu_result["status"] != "PASS":
        raise runner.GateError("fixed-server Task126-131 CPU regression suite failed")
    runtime, runtime_identity = stage_runtime(bundle, attempt)
    contract = runner.load_contract(runtime)
    interfaces = runner.validate_runtime_interfaces(contract)
    deps = attempt / "pytest_deps"
    baseline_free = base["docker_root_free_bytes"]
    pipeline_root = attempt / "pipeline"
    pipeline_root.mkdir(mode=0o700)
    (pipeline_root / "evidence").mkdir(mode=0o700)
    events_path = pipeline_root / "events.jsonl"
    events_path.open("x", encoding="utf-8").close()
    phase_contexts: dict[str, dict[str, object]] = {}
    active_phase = "engineering_setup"

    def prepare_phase(phase: str) -> dict[str, object]:
        nonlocal active_phase
        active_phase = phase
        stage = pipeline_root / "runs" / phase
        evidence, logs, tests, home = stage / "evidence", stage / "logs", stage / "tests", stage / "home"
        for directory in (stage, evidence, logs, tests, home, home / "logs", logs / "verifier"):
            directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        initial_test = tests / "test_initial_state.py"
        write_exclusive_text(initial_test, INITIAL_TESTS, 0o600)
        test_file = tests / "test_case.py"
        source = PRISTINE_TESTS if phase == "pristine" else REFERENCE_TESTS
        if phase.startswith("reset-"):
            source = "def test_engineering_placeholder():\n    assert True\n"
        write_exclusive_text(test_file, source, 0o600)
        synthetic_case = None
        if phase in {"pristine", "reference"}:
            synthetic_case = build_case(phase, test_file, runtime_identity["synthetic_solution_sha256"])
            contract_path = tests / runner.SYNTHETIC_CASE_FILE
            write_exclusive_text(contract_path, json.dumps(synthetic_case, sort_keys=True, indent=2) + "\n")
        name = f"task131-e2e-{phase}"
        command = runner.task131_synthetic_container_argv(
            name, runtime, tests, evidence, logs, home, phase=phase,
        )
        context = {
            "stage": stage, "evidence": evidence, "logs": logs, "tests": tests,
            "home": home, "name": name, "command": command,
            "synthetic_case": synthetic_case,
            "event_fields": {
                "container_name": name,
                "network": "none",
                "container_argv_sha256": hashlib.sha256(
                    json.dumps(command, separators=(",", ":")).encode("utf-8")
                ).hexdigest(),
                "engineering_only": True,
            },
        }
        phase_contexts[phase] = context
        return context

    def execute_phase(phase: str, context: dict[str, object]) -> dict[str, object]:
        result = runner.run_container_once(
            context["command"], phase=phase,
            log_path=pipeline_root / f"{phase}.docker.log",
            docker_root=Path(base["docker_root"]), baseline_free=baseline_free,
            timeout_seconds=180, disk_log_path=pipeline_root / f"{phase}.docker-disk.tsv",
            container_name=str(context["name"]),
            owner_label_key=runner.TASK131_LABEL_KEY,
            owner_label_value=runner.TASK131_LABEL,
        )
        result["evidence_dir"] = str(context["evidence"])
        result["logs_dir"] = str(context["logs"])
        return result

    def validate_phase(phase: str, result: dict[str, object], context: dict[str, object]) -> dict[str, object]:
        kwargs = {}
        if context.get("synthetic_case") is not None:
            kwargs["synthetic_case"] = context["synthetic_case"]
        return runner.validate_stage(phase, result, contract, **kwargs)

    def emit_event(event: dict[str, object]) -> None:
        runner.append_event(events_path, event | {"at_utc": runner.utc_now(), "engineering_only": True})

    def persist_phase_result(phase: str, result: dict[str, object]) -> None:
        runner.write_exclusive_json(
            pipeline_root / "evidence" / f"{phase.upper().replace('-', '_')}_RESULT.json", result,
        )

    pipeline = runner.orchestrate_four_phases(
        prepare_phase=prepare_phase,
        execute_phase=execute_phase,
        validate_phase=validate_phase,
        emit_event=emit_event,
        persist_phase_result=persist_phase_result,
    )
    summary = runner.build_pipeline_summary(pipeline, {
        "completed_at_utc": runner.utc_now(),
        "source_commit": code_commit,
        "image_id": runner.IMAGE_ID,
        "host_python": sys.version.split()[0],
        "container_python": "3.12.15",
        "pytest": runner.PINNED_VERIFIER_DISTRIBUTIONS["pytest"],
        "runtime_interface_check": interfaces["status"],
        "network": "none",
        "gpu": False,
    }, synthetic_only=True)
    summary_path = pipeline_root / "TASK131_SYNTHETIC_SUMMARY.json"
    summary_check = runner.write_and_revalidate_summary(summary_path, summary)
    events = [json.loads(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line]
    starts = [event for event in events if event.get("event") == "phase_started"]
    validated = [event for event in events if event.get("event") == "phase_validated"]
    if ([event.get("phase") for event in starts] != list(runner.PHASE_SEQUENCE)
            or [event.get("phase") for event in validated] != list(runner.PHASE_SEQUENCE)):
        raise runner.GateError("Task131 synthetic pipeline events are incomplete or out of order")
    if runner.docker_output([
        "docker", "ps", "-aq", "--filter", f"label={runner.TASK131_LABEL_KEY}={runner.TASK131_LABEL}"
    ]):
        raise runner.GateError("Task131 synthetic Docker container remains after E2E")
    final_free = runner.free_space_bytes(Path(base["docker_root"]))
    growth = baseline_free - final_free
    if (final_free <= runner.MIN_DOCKER_FREE_BYTES or growth >= runner.GROWTH_STOP_BYTES):
        raise runner.GateError("Task131 Docker disk safety limit reached")

    verify_engineering_boundaries(attempt)
    return {
        "schema": "TASK131_FULL_PIPELINE_E2E_V1",
        "status": "TASK131_FULL_ORCHESTRATION_ENGINEERING_PASS",
        "checked_at_utc": runner.utc_now(),
        "code_commit": code_commit,
        "source_checkout": source_checkout,
        "host_runtime_identity": runner.host_runtime_identity(REPO_ROOT),
        "runtime_identity": runtime_identity,
        "cpu_tests": {
            "status": cpu_result["status"],
            "python_version": cpu_result["python_version"],
            "returncodes": cpu_result["returncodes"],
            "suites": cpu_result["suites"],
            "log_sha256": cpu_result["log_sha256"],
        },
        "pipeline": {
            "phase_sequence": list(runner.PHASE_SEQUENCE),
            "phase_started_count": len(starts),
            "phase_validated_count": len(validated),
            "phase_statuses": {phase: pipeline["phase_results"][phase]["validation_status"]
                                for phase in runner.PHASE_SEQUENCE},
            "pristine_reward": pipeline["phase_results"]["pristine"]["verifier"]["reward"],
            "reference_reward": pipeline["phase_results"]["reference"]["verifier"]["reward"],
            "snapshot_comparisons": pipeline["comparison_to_pristine"],
            "summary_status": summary["status"],
            "summary_revalidation": summary_check["status"],
            "summary_relative_path": str(summary_path.relative_to(attempt)),
            "summary_sha256": summary_check["summary_sha256"],
            "events_relative_path": str(events_path.relative_to(attempt)),
            "events_sha256": sha256(events_path),
        },
        "failure_injections": {
            "covered_by_task131_cpu_suite": True,
            "suite_log_sha256": cpu_result["log_sha256"],
            "cases": [
                "pristine validation failure stops before reference",
                "reference validation failure stops before reset",
                "reset mismatch prevents successful summary",
                "missing API and callback signature mismatch reject before stage execution",
                "malformed result fields reject and stop later stages",
                "missing phase summary cannot qualify",
            ],
        },
        "docker_root_free_before_bytes": baseline_free,
        "docker_root_free_after_bytes": final_free,
        "docker_root_growth_bytes": growth,
        "network": "none",
        "gpu": False,
        "frozen_task_verifier_executed": False,
        "frozen_reference_solution_executed": False,
        "formal_claim_created": False,
        "run_started_created": False,
        "image_built_or_pulled": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("runtime_bundle", type=Path)
    parser.add_argument("attempt_root", type=Path)
    parser.add_argument("code_commit")
    args = parser.parse_args()
    try:
        result = run_e2e(args.runtime_bundle, args.attempt_root, args.code_commit)
        output = args.attempt_root / "TASK131_FULL_PIPELINE_E2E_RESULTS.json"
        runner.write_exclusive_json(output, result)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return 0
    except Exception as exc:
        blocked = {
            "schema": "TASK131_FULL_PIPELINE_E2E_V1",
            "status": "ENGINEERING_GATE_BLOCKED",
            "error_type": type(exc).__name__,
            "reason": str(exc)[:500],
            "formal_claim_created": False,
            "run_started_created": False,
        }
        if args.attempt_root.is_dir():
            output = args.attempt_root / "TASK131_FULL_PIPELINE_E2E_RESULTS.json"
            if not output.exists():
                runner.write_exclusive_json(output, blocked)
        print(json.dumps(blocked, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
