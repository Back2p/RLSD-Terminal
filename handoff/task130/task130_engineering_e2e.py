#!/usr/bin/env python3
"""Run synthetic pytest/adapter contracts in the frozen Docker image only."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent / "runtime"))
import task130_runner as runner


SCENARIOS: dict[str, dict[str, Any]] = {
    "all-pass": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4)),
        "phase": "reference", "fault": "none", "status": "VALID_POSITIVE", "reward": "1",
    },
    "all-assertion-fail": {
        "source": "".join(f"def test_case_{i}():\n    assert False, 'synthetic assertion'\n\n" for i in range(4)),
        "phase": "pristine", "fault": "none", "status": "VALID_NEGATIVE", "reward": "0",
    },
    "mixed-assertion-and-expected-missing-output": {
        "source": (
            "def test_case_0():\n    assert False, 'synthetic assertion'\n\n"
            "def test_case_1():\n    assert False, 'synthetic assertion'\n\n"
            "def test_case_2():\n    open('/home/user/task130-output-a.txt').read()\n\n"
            "def test_case_3():\n    open('/home/user/task130-output-b.txt').read()\n"
        ),
        "phase": "pristine", "fault": "none", "status": "VALID_NEGATIVE", "reward": "0",
        "negative_absence_case_indexes": {2: "/home/user/task130-output-a.txt", 3: "/home/user/task130-output-b.txt"},
    },
    "unexpected-file-not-found": {
        "source": (
            "def test_case_0():\n    open('/home/user/task130-unapproved.txt').read()\n\n"
            + "".join(f"def test_case_{i}():\n    assert False, 'synthetic assertion'\n\n" for i in range(1, 4))
        ),
        "phase": "pristine", "fault": "none", "status": "INVALID_EXIT_OR_MIXED_RESULT", "reward": None,
    },
    "fixture-setup-error": {
        "source": (
            "import pytest\n\n"
            "@pytest.fixture(autouse=True)\n"
            "def task130_setup():\n    raise FileNotFoundError('synthetic setup failure')\n\n"
            + "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4))
        ),
        "phase": "reference", "fault": "none", "status": "INVALID_EXECUTION_ERROR", "reward": None,
    },
    "collection-error": {
        "source": "def test_broken(:\n    pass\n",
        "phase": "reference", "fault": "none", "status": "INVALID_EXECUTION_ERROR", "reward": None,
    },
    "import-error": {
        "source": "import task130_missing_synthetic_dependency\n\ndef test_case():\n    assert True\n",
        "phase": "reference", "fault": "none", "status": "INVALID_EXECUTION_ERROR", "reward": None,
    },
    "insufficient-count": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(3)),
        "phase": "reference", "fault": "none", "status": "INVALID_TEST_COUNT", "reward": None,
    },
    "missing-xml": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4)),
        "phase": "reference", "fault": "missing-xml", "status": "INVALID_XML_MISSING", "reward": None,
    },
    "corrupt-xml": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4)),
        "phase": "reference", "fault": "corrupt-xml", "status": "INVALID_XML", "reward": None,
    },
    "warning-does-not-change-result": {
        "source": (
            "import warnings\n\n"
            "def test_case_0():\n    warnings.warn('synthetic warning', UserWarning)\n    assert True\n\n"
            + "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(1, 4))
        ),
        "phase": "reference", "fault": "none", "status": "VALID_POSITIVE", "reward": "1",
    },
    "returncode-mismatch": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4)),
        "phase": "reference", "fault": "returncode-mismatch", "status": "INVALID_EXIT_OR_MIXED_RESULT", "reward": None,
    },
    "console-mismatch": {
        "source": "".join(f"def test_case_{i}():\n    assert True\n\n" for i in range(4)),
        "phase": "reference", "fault": "console-mismatch", "status": "INVALID_CONSOLE_SUMMARY", "reward": None,
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_exclusive_json(path: Path, value: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def prepare_runtime(source_bundle: Path, attempt: Path) -> tuple[Path, Path, dict[str, Any]]:
    expected = runner.parse_runtime_manifest(source_bundle)
    runtime = attempt / "runtime"
    runtime.mkdir(mode=0o700)
    for name in sorted(expected):
        shutil.copyfile(source_bundle / name, runtime / name)
        os.chmod(runtime / name, 0o644)
    shutil.copyfile(source_bundle / runner.RUNTIME_MANIFEST_NAME, runtime / runner.RUNTIME_MANIFEST_NAME)
    os.chmod(runtime / runner.RUNTIME_MANIFEST_NAME, 0o644)
    deps = attempt / "pytest_deps"
    deps_manifest = runner.stage_pytest_dependencies(deps)
    runtime_hashes = runner.parse_runtime_manifest(runtime)
    if runtime_hashes != expected:
        raise runner.GateError("engineering runtime copy differs from the source bundle")
    return runtime, deps, {
        "runtime_manifest_sha256": runner.sha256_file(runtime / runner.RUNTIME_MANIFEST_NAME),
        "runtime_files_sha256": runtime_hashes,
        "pytest_dependencies": deps_manifest,
    }


def expected_scenario(case_id: str, scenario: dict[str, Any]) -> dict[str, Any]:
    expected_ids = [
        hashlib.sha256(f"test_case::test_case_{index}".encode()).hexdigest()
        for index in range(4)
    ]
    absences = {
        expected_ids[index]: hashlib.sha256(path.encode()).hexdigest()
        for index, path in scenario.get("negative_absence_case_indexes", {}).items()
    }
    return {
        "schema": "TASK130_SYNTHETIC_CASE_V1",
        "case_id": f"synthetic-{case_id}",
        "test_file_sha256": scenario["test_sha256"],
        "phase": scenario.get("phase", "reference"),
        "expected_case_id_sha256": expected_ids,
        "negative_absence_allowlist": absences,
        "purpose": "synthetic engineering contract only; no frozen task/test/solution data",
    }


def run_e2e(source_bundle: Path, root: Path, *, repo_root: Path, code_commit: str) -> dict[str, Any]:
    if sys.version.split()[0] != "3.12.14":
        raise runner.GateError(f"fixed server Python must be 3.12.14, observed {sys.version.split()[0]}")
    if len(code_commit) != 40 or any(char not in "0123456789abcdef" for char in code_commit):
        raise runner.GateError("engineering E2E requires a full lowercase source commit")
    source_identity = runner.verify_git_identity(repo_root, code_commit)
    if root.exists():
        raise runner.GateError("engineering E2E attempt directory already exists; refusing reuse")
    if root == runner.TASK130_ROOT or runner.TASK130_ROOT in root.parents:
        raise runner.GateError("synthetic engineering output must not create the formal Task130 root")
    base = runner.verify_image_and_daemon()
    if base["docker_root_free_bytes"] <= runner.MIN_DOCKER_FREE_BYTES:
        raise runner.GateError("Docker root has less than the 40 GiB minimum before synthetic E2E")
    root.mkdir(mode=0o700, parents=True)
    cpu_tests = runner.run_cpu_tests(repo_root, root / "cpu-tests.log")
    if cpu_tests["status"] != "PASS":
        raise runner.GateError("fixed-server-Python regression suite did not pass")
    runtime, deps, runtime_identity = prepare_runtime(source_bundle, root)
    baseline_free = base["docker_root_free_bytes"]
    results: list[dict[str, Any]] = []
    try:
        for index, (case_id, definition) in enumerate(SCENARIOS.items(), start=1):
            case_root = root / case_id
            tests = case_root / "tests"
            evidence = case_root / "evidence"
            logs = case_root / "logs"
            (logs / "verifier").mkdir(parents=True, mode=0o700)
            tests.mkdir(parents=True, mode=0o700)
            evidence.mkdir(mode=0o700)
            test_file = tests / "test_case.py"
            with test_file.open("x", encoding="utf-8") as stream:
                stream.write(definition["source"])
                stream.flush()
                os.fsync(stream.fileno())
            test_hash = sha256(test_file)
            contract_path = tests / runner.SYNTHETIC_CASE_FILE
            write_exclusive_json(
                contract_path,
                expected_scenario(case_id, definition | {"test_sha256": test_hash}),
            )
            phase = f"engineering-{case_id}"
            name = f"task130-e2e-{case_id}"
            command = runner.synthetic_container_argv(
                name, runtime, tests, evidence, logs,
                phase=definition.get("phase", "reference"), fault=definition["fault"],
            )
            log_path = case_root / "docker.log"
            disk_path = case_root / "docker-disk.tsv"
            container = runner.run_container_once(
                command, phase=phase, log_path=log_path,
                docker_root=Path(base["docker_root"]), baseline_free=baseline_free,
                timeout_seconds=180, disk_log_path=disk_path,
            )
            record_path = evidence / "verifier_adapter_result.json"
            if not record_path.is_file():
                raise runner.GateError(f"synthetic case produced no adapter result: {case_id}")
            record = json.loads(record_path.read_text(encoding="utf-8"))
            reward_path = logs / "verifier" / "reward.txt"
            reward = reward_path.read_text(encoding="ascii").strip() if reward_path.is_file() else None
            status_match = record.get("status") == definition["status"]
            reward_match = reward == definition["reward"]
            valid_reward_written = record.get("reward_written") is True
            if definition["reward"] is None:
                valid_reward_written = not reward_path.exists() and record.get("reward_written") is False
            case_pass = (
                status_match and reward_match and valid_reward_written
                and container["stop_reason"] is None
                and (container["returncode"] == 0 if definition["reward"] in {"0", "1"} else container["returncode"] == 51)
            )
            item = {
                "case_id": case_id,
                "expected_status": definition["status"],
                "observed_status": record.get("status"),
                "expected_reward": definition["reward"],
                "observed_reward_file": reward,
                "reward_written": record.get("reward_written"),
                "container_returncode": container["returncode"],
                "container_removed": True,
                "case_pass": case_pass,
                "test_fixture_sha256": test_hash,
                "adapter_result_sha256": sha256(record_path),
                "junit_sha256": record.get("junit_sha256"),
                "docker_log_sha256": container["log_sha256"],
            }
            runner.write_exclusive_json(case_root / "case_result.json", item)
            results.append(item)
            if not case_pass:
                raise runner.GateError(f"synthetic Docker E2E contract mismatch: {case_id}")
            current_free = runner.free_space_bytes(Path(base["docker_root"]))
            if runner.disk_stop_reason(baseline_free, current_free, 0, 180):
                raise runner.GateError("Docker root crossed the Task130 resource stop threshold")
        leftovers = runner.docker_output([
            "docker", "ps", "-aq", "--filter", f"label={runner.TASK130_LABEL_KEY}={runner.TASK130_LABEL}"
        ])
        if leftovers:
            raise runner.GateError("Task130-owned container remains after synthetic E2E")
        final_free = runner.free_space_bytes(Path(base["docker_root"]))
        if final_free <= runner.MIN_DOCKER_FREE_BYTES:
            raise runner.GateError("Docker root crossed the 40 GiB floor after synthetic E2E")
        return {
            "schema": "TASK130_DOCKER_E2E_RESULTS_V1",
            "status": "TASK130_ENGINEERING_E2E_PASS" if len(results) == len(SCENARIOS) else "ENGINEERING_GATE_BLOCKED",
            "checked_at_utc": runner.utc_now(),
            "code_commit": code_commit,
            "source_checkout": source_identity,
            "python": sys.version.split()[0],
            "pytest": runner.PINNED_VERIFIER_DISTRIBUTIONS["pytest"],
            "docker_image_id": runner.IMAGE_ID,
            "runtime_identity": runtime_identity,
            "host_runtime_identity": runner.host_runtime_identity(repo_root),
            "cpu_tests": {
                "status": cpu_tests["status"],
                "python_version": cpu_tests["python_version"],
                "suite_count": len(cpu_tests["suites"]),
                "returncodes": cpu_tests["returncodes"],
                "log_sha256": cpu_tests["log_sha256"],
            },
            "scenario_count": len(results),
            "scenario_results": results,
            "docker_root_free_before_bytes": baseline_free,
            "docker_root_free_after_bytes": final_free,
            "docker_root_growth_bytes": baseline_free - final_free,
            "network": "none",
            "gpu": False,
            "frozen_task_tests_executed": False,
            "reference_solution_executed": False,
            "formal_claim_created": False,
            "run_started_created": False,
            "image_built_or_pulled": False,
        }
    except BaseException:
        # Every container is run with --rm and the monitored helper only stops
        # a container after confirming its Task130 ownership label.
        raise


def main() -> int:
    if len(sys.argv) != 5:
        print("usage: task130_engineering_e2e.py RUNTIME_BUNDLE ATTEMPT_ROOT REPO_ROOT CODE_COMMIT", file=sys.stderr)
        return 2
    source_bundle, root, repo_root = map(Path, sys.argv[1:4])
    code_commit = sys.argv[4]
    try:
        result = run_e2e(source_bundle, root, repo_root=repo_root, code_commit=code_commit)
        output = root / "TASK130_DOCKER_E2E_RESULTS.json"
        runner.write_exclusive_json(output, result)
        print(json.dumps(result, sort_keys=True, ensure_ascii=False))
        return 0 if result["status"] == "TASK130_ENGINEERING_E2E_PASS" else 2
    except Exception as exc:
        partial = []
        if root.is_dir():
            for case_id in SCENARIOS:
                item_path = root / case_id / "case_result.json"
                if item_path.is_file():
                    partial.append(json.loads(item_path.read_text(encoding="utf-8")))
        blocked = {
            "schema": "TASK130_DOCKER_E2E_RESULTS_V1",
            "status": "ENGINEERING_GATE_BLOCKED",
            "error_type": type(exc).__name__,
            "reason": str(exc)[:500],
            "code_commit": code_commit,
            "scenario_count": len(partial),
            "scenario_results": partial,
            "formal_claim_created": False,
            "run_started_created": False,
        }
        if root.is_dir() and not (root / "TASK130_DOCKER_E2E_RESULTS.json").exists():
            runner.write_exclusive_json(root / "TASK130_DOCKER_E2E_RESULTS.json", blocked)
        print(json.dumps(blocked, sort_keys=True), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
