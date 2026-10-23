#!/usr/bin/env python3
"""Read-only replay of the sealed Task153 verifier evidence on its server.

This utility prints only sanitized counts, statuses, and hashes. It never
writes into the Task153 run root and does not create a Task153 reward, capture,
receipt, Claim, Docker container, or model execution.
"""
from __future__ import annotations

import hashlib
import json
import os
import argparse
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
for _path in (REPO_ROOT, REPO_ROOT / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from handoff.task152.runtime.task152_reward_bridge import normalize_adapter_evidence


TASK153_EXECUTION_COMMIT = "c4854ab7ce5167f08510d0bc94c97671fff9443e"
TASK153_SOURCE_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
TASK153_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
TASK153_WRAPPER_SHA256 = "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298"
TASK153_DEPS_SHA256 = "ffd37b63d7c5c12d84082d86a057eaab027046606ac688215870129c7e428443"
TASK151_PROTOCOL_SHA256 = "d3d6f088dc527d15b3adf8186622205c13bb3d1753a469cb4cbcb473f8ca0611"
EXPECTED_RUNTIME_SOURCE_NAMES = {
    "stage0a_agent_loop", "task132_snapshot", "task132_verifier_adapter",
    "task132_verifier_contract", "task150_capture", "task151_protocol_validator",
    "task152_docker_adapter", "task153_adapter", "task153_receipt",
    "task153_runner", "termigen_result_contract", "termigen_skyrl_wrapper",
}
EXPECTED_RUNTIME_SOURCE_SHA256 = {
    "stage0a_agent_loop": "b5e8f86685a702bec3a66806cd6a5aa0286b7a6757ab524858b5758d10e199a3",
    "task132_snapshot": "7a60b22da3842c0069d3d0fbec11e1fd9d7c749b865de1d2cd99425542cc3417",
    "task132_verifier_adapter": "cb80594875269286429c4efdfd88d235ee765a12b5061c37d78fbadad4394234",
    "task132_verifier_contract": "f610432f98b78113cca4ead1bae698a9297f18b6be2a9b32fa014327da7dbfb7",
    "task150_capture": "3cb24cc9cbb5fd02128cbf8b99c8f0fff2c96a79f862dc26518e90592d99bbad",
    "task151_protocol_validator": "5fffc2e6f68e69ad072fca082bf5eec3da2042212139597b81c22a827703b950",
    "task152_docker_adapter": "9780b02bdaf65e9dd4df3bef0e83e1e63d05af06f5d2a427a3c692f0d284cb7c",
    "task153_adapter": "e00016e2e1704eaf5ce26579995d615ef56f2202da6671bb7a7f6aeb32209469",
    "task153_receipt": "ccb4d65b1a686b37e93a88c18ea2587b2819bfd5bcf083c868972641a333d91a",
    "task153_runner": "fd156269da0c5de94c425d320514bfbd584133880e1489644f29321cf5d9f6e8",
    "termigen_result_contract": "c4aaeb1670a2c8da37ce3cfbef7e7dcaa83c4a7dd50d265453b87f1b57a75b41",
    "termigen_skyrl_wrapper": "945e54eee3f63988eec09b225f38ea82b33673920dda804b98a442e884ebbb8f",
}

FROZEN_HASHES = {
    "TASK153_PRIVATE_PREFLIGHT.json": "3e817de46a23ec5f59d0bb9bbaf27c0df4a6be7fc7d3abb66700e820c527613e",
    "TASK153_ENGINEERING_CANARY_FAILURE.json": "798d44102348c6b8f816630d5d84986755771648a177739413f190b3b67a4f2f",
    "TASK153_PRIVATE_TRACEBACK.json": "6699d43136256fd81fb395b75585fba32264c6312d219f6b03b1f866fab5cbc7",
    "docker_evidence/verifier_adapter_result.json": "2d88ae1ca964c9746f280fe456767ca7241517ee5fc385b1a77e7d48c68fb764",
    "docker_evidence/verifier.junit.xml": "e863345f2004a8acc80ed67a2498d078191f81deeca206e50f8c9e50aef469f0",
    "docker_evidence/verifier.stdout.txt": "3ceab6bd7d7f6f84fb0c79e14ca91a7f35693bfcb8a1156d6a8962e1b3b8923a",
    "docker_evidence/verifier.stderr.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "docker_evidence/pytest.returncode.txt": "4355a46b19d348dc2f57c046f8ef63d4538ebb936000f3c9ee954a27460dd865",
    "docker_logs/verifier/reward.txt": "9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa",
    "stage0a_runtime/task150_capture/events.jsonl": "b383f067f7fb664f75a4206bdfadc3350528fae166d7816a9a10f8fffccf758c",
    "stage0a_runtime/task150_capture/identity.json": "e3906d91c3b8ab6d45383e9a6163ddc98fe561ec983b87def58971fc81ddf1c5",
    "stage0a_runtime/raw_assistant_outputs.jsonl": "5531bf9d5444bb2bc91fd748f4098feb87b154366c8a8f03e8ec39b5d830e16d",
    "docker_evidence/task152_initial_snapshot.json": "a42b21f82afef89598a7fc8fcaa0c97060e5b62405c622e05b4d56d0283f5b01",
}


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _tree_inventory(root: Path) -> tuple[int, str]:
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("sealed Task153 run root is absent or symlinked")
    digest = hashlib.sha256()
    paths = sorted(root.rglob("*"), key=lambda item: item.relative_to(root).as_posix())
    files = []
    for path in paths:
        if path.is_symlink():
            raise RuntimeError("sealed Task153 run contains a symlink")
        if path.is_file():
            raw = path.read_bytes()
            files.append((path.relative_to(root).as_posix(), len(raw), _sha(raw)))
    for relative, size, file_sha in files:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(bytes.fromhex(file_sha))
    return len(files), digest.hexdigest()


def _hash_inventory(root: Path) -> dict[str, str]:
    result = {}
    for relative, expected in FROZEN_HASHES.items():
        path = root / relative
        if path.is_symlink() or not path.is_file():
            raise RuntimeError("a frozen Task153 evidence file is absent or symlinked")
        observed = _sha(path.read_bytes())
        if observed != expected:
            raise RuntimeError("a Task153 evidence SHA256 differs from its sealed index")
        result[relative] = observed
    return result


def replay(run_root: Path) -> dict[str, Any]:
    run_root = Path(run_root)
    if (run_root.name != "canary-001"
            or run_root.parent.name != "task153_real_docker_verifier_20261023"):
        raise RuntimeError("evidence root is not the sealed Task153 canary directory")
    consumed_marker = run_root.parent / "TASK153_ENGINEERING_CANARY_CONSUMED.json"
    if run_root != Path(os.path.realpath(run_root)):
        raise RuntimeError("Task153 run root resolves through a noncanonical path")
    run_started_path = run_root / "RUN_STARTED.json"
    preflight_path = run_root / "TASK153_PRIVATE_PREFLIGHT.json"
    if (run_started_path.is_symlink() or not run_started_path.is_file()
            or consumed_marker.is_symlink() or not consumed_marker.is_file()
            or preflight_path.is_symlink() or not preflight_path.is_file()):
        raise RuntimeError("Task153 consumed-run identities are incomplete")
    if (run_root / "TASK153_REAL_DOCKER_VERIFIER_RESULT.json").exists():
        raise RuntimeError("unexpected Task153 completion receipt exists")
    if (run_root / "stage0a_runtime/task150_capture/capture_manifest.json").exists():
        raise RuntimeError("Task153 capture unexpectedly has a finalized manifest")
    if (run_root / "docker_evidence/verifier_reward_bridge.json").exists():
        raise RuntimeError("Task153 unexpectedly contains a post-run reward bridge")

    before_count, before_tree_sha = _tree_inventory(run_root)
    before_marker_sha = _sha(consumed_marker.read_bytes())
    hashes = _hash_inventory(run_root)

    run_started = json.loads(run_started_path.read_text(encoding="utf-8"))
    consumed = json.loads(consumed_marker.read_text(encoding="utf-8"))
    preflight = json.loads(preflight_path.read_text(encoding="utf-8"))
    expected_start = {
        "schema": "TASK153_ENGINEERING_CANARY_START_V1",
        "run_id": "task153-canary-001",
        "execution_commit": TASK153_EXECUTION_COMMIT,
        "preflight_status": "PRECLAIM_PASS",
        "task151_slots_executed": 0,
    }
    if run_started != expected_start or consumed != expected_start:
        raise RuntimeError("Task153 start/consumption records do not match the frozen execution identity")
    runtime_sources = preflight.get("runtime_source_sha256")
    if (preflight.get("status") != "PRECLAIM_PASS"
            or preflight.get("task_id") != "task_000000_f592bd63"
            or preflight.get("source_tree_sha256") != TASK153_SOURCE_TREE_SHA256
            or preflight.get("verifier_test_sha256") != TASK153_TEST_SHA256
            or preflight.get("verifier_wrapper_sha256") != TASK153_WRAPPER_SHA256
            or preflight.get("dependency_tree_sha256") != TASK153_DEPS_SHA256
            or preflight.get("task151_protocol_sha256") != TASK151_PROTOCOL_SHA256
            or preflight.get("task151_slots_executed") != 0
            or preflight.get("host_python") != "3.12.14"
            or not isinstance(runtime_sources, dict)
            or set(runtime_sources) != EXPECTED_RUNTIME_SOURCE_NAMES
            or runtime_sources != EXPECTED_RUNTIME_SOURCE_SHA256
            or any(not isinstance(value, str) or len(value) != 64
                   or any(ch not in "0123456789abcdef" for ch in value)
                   for value in runtime_sources.values())):
        raise RuntimeError("Task153 preflight source/runtime identity differs from its frozen contract")
    docker_facts = preflight.get("docker")
    if (not isinstance(docker_facts, dict)
            or docker_facts.get("image_id") != "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
            or docker_facts.get("image_architecture") != "amd64"
            or docker_facts.get("image_os") != "linux"):
        raise RuntimeError("Task153 preflight Docker image identity differs from its frozen contract")

    adapter_path = run_root / "docker_evidence/verifier_adapter_result.json"
    reward_path = run_root / "docker_logs/verifier/reward.txt"
    evidence = run_root / "docker_evidence"
    raw_files = {
        "adapter_result_raw": adapter_path.read_bytes(),
        "reward_file_raw": reward_path.read_bytes(),
        "junit_raw": (evidence / "verifier.junit.xml").read_bytes(),
        "stdout_raw": (evidence / "verifier.stdout.txt").read_bytes(),
        "stderr_raw": (evidence / "verifier.stderr.txt").read_bytes(),
        "pytest_returncode_raw": (evidence / "pytest.returncode.txt").read_bytes(),
    }
    bridge = normalize_adapter_evidence(**raw_files)

    failure = json.loads((run_root / "TASK153_ENGINEERING_CANARY_FAILURE.json").read_text(encoding="utf-8"))
    if (failure.get("status") != "ENGINEERING_CANARY_FAILED"
            or failure.get("exception_type") != "VerifierContractError"
            or failure.get("reason") != "Task152 frozen Verifier returned an invalid classification"
            or failure.get("run_id") != "task153-canary-001"
            or failure.get("execution_commit") != TASK153_EXECUTION_COMMIT):
        raise RuntimeError("sealed Task153 failure record does not match the reward boundary failure")

    after_count, after_tree_sha = _tree_inventory(run_root)
    after_marker_sha = _sha(consumed_marker.read_bytes())
    unchanged = (before_count == after_count and before_tree_sha == after_tree_sha
                 and before_marker_sha == after_marker_sha)
    if not unchanged:
        raise RuntimeError("Task153 historical evidence changed during read-only replay")
    return {
        "schema": "TASK154_POSTHOC_READ_ONLY_REPLAY_V1",
        "status": "POSTHOC_READ_ONLY_REPLAY_PASS",
        "historical_task153_status": "ENGINEERING_CANARY_FAILED / ONE_SHOT_CONSUMED",
        "task153_run_started": True,
        "task153_consumed_marker": True,
        "claim_created": False,
        "historical_completion_receipt_present": False,
        "historical_capture_manifest_present": False,
        "adapter_status": bridge["status"],
        "raw_reward": bridge["raw_reward"],
        "raw_reward_type": type(bridge["raw_reward"]).__name__,
        "normalized_reward": bridge["normalized_reward"],
        "pytest": {
            "test_count": bridge["test_count"], "passed": bridge["passed"],
            "failed": bridge["failed"], "errors": bridge["errors"],
            "skipped": bridge["skipped"], "returncode": bridge["pytest_returncode"],
        },
        "frozen_evidence_hashes_verified": len(hashes),
        "frozen_evidence_sha256s": hashes,
        "task153_execution_commit": TASK153_EXECUTION_COMMIT,
        "runtime_source_identity_count": len(runtime_sources),
        "runtime_source_sha256": runtime_sources,
        "preflight_source_identity_verified": True,
        "run_root_file_count_before_after": [before_count, after_count],
        "run_root_tree_sha256_before_after": [before_tree_sha, after_tree_sha],
        "consumed_marker_sha256_before_after": [before_marker_sha, after_marker_sha],
        "historical_evidence_unchanged": unchanged,
        "no_task153_reward_capture_manifest_or_completion_receipt_created": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only replay of sealed Task153 evidence")
    parser.add_argument("--evidence-root", type=Path, required=True)
    arguments = parser.parse_args()
    try:
        print(json.dumps(replay(arguments.evidence_root), sort_keys=True))
    except Exception as exc:
        # Do not expose private task paths, outputs, or exception text.
        print(json.dumps({
            "schema": "TASK154_POSTHOC_READ_ONLY_REPLAY_V1",
            "status": "REPLAY_BLOCKED",
            "exception_type": type(exc).__name__,
        }, sort_keys=True))
        raise SystemExit(1)
