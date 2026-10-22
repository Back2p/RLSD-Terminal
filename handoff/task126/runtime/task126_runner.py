#!/usr/bin/env python3
"""One-shot Task126 Pristine -> Reference -> Reset Docker qualification runner.

This runner never builds or pulls images. It uses only the previously qualified
Task125 repair image, verifies frozen inputs before creating a fresh run root,
and launches only Task126-labelled containers with bounded resources.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
from typing import Any


TASK_ID = "task_000000_f592bd63"
TASK_INDEX = 134
TASK_SOURCE = Path(
    "/mnt/data/ywj/formal_v22_endless_scale_v22/source_batch_01/task_000000_f592bd63"
)
TASK125_ROOT = Path("/mnt/data/ywj/task125_f592bd63_20261022")
RUN_ROOT = Path("/mnt/data/ywj/task126_f592bd63_20261022")
IMAGE_ID = "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
IMAGE_TAG = "rlsd-task125/f592bd63:repair1"
FROZEN_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
SOLUTION_SHA256 = "c586c1958360dfb080870e71d66135c5ee0af4b71f498fc5b2f2e49fc5a81fef"
TASK125_LABEL = "task125-f592bd63-20261022"
TASK126_LABEL = "task126-f592bd63-20261022"
TASK126_LABEL_KEY = "org.rlsd.task126"
CONTAINER_NAMES = {
    "pristine": "task126-f592bd63-pristine",
    "reference": "task126-f592bd63-reference",
    "reset-01": "task126-f592bd63-reset-01",
    "reset-02": "task126-f592bd63-reset-02",
}
SOURCE_FILE_SHA256 = {
    "task.toml": "5e8c77884777068ff42eeac6cccbaa5336c212e92137649eecc38f31dcd11d6d",
    "instruction.md": "81292d3d2e463fddbc5cabc647994c9ae03e4129097efe61f3f4752749e6c168",
    "environment/task.json": "9c019a261777e64de4158a4115dcd56a795c80047ee43ba8b75b77a60cfaef93",
    "environment/Dockerfile": "4942c10b3452fe1f4dab084ee6e9705e3466e57c932fc931fed1e9a510c9a55c",
    "environment/test_initial_state.py": "6ddb98087f33b87b51e55b58ad4c578877ca1e2dec9c85272386da076b0e823d",
    "tests/test.sh": "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298",
    "tests/test_final_state.py": "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15",
    "solution/solve.sh": SOLUTION_SHA256,
}
TASK125_EVIDENCE_SHA256 = {
    "inputs/reference_solve.sh": SOLUTION_SHA256,
    "inputs/Python-3.12.15.tgz": "de1a241a519e0a3374fea98988d0b52c886743f9d953f23be8269cc7b59c5fab",
    "logs/build.log": "59b084f517a375ff14b4a2dac4ed09b461b57633017eaaea773c1bebdb767eca",
    "logs/build-repair1.log": "fa6a941508709af26103f0233c023f10f4fc869852b3f13dcf1bd73d022a8596",
    "logs/pristine-repair1.log": "b83dc190f02da42c56aa8f95163fb6360be4e722f34503abda74767cf643b350",
    "runs/pristine-repair1/evidence/verifier.stdout.txt": "5603c339196369f9eae90cb4860c10e2cab45e45f6bc943bedbd438cbbcfeeed",
    "runs/pristine-repair1/evidence/verifier.stderr.txt": "a53e0565429dbf64377f1ec5231c905f2cd0d7fac6039a1ad74d342ddb052f5e",
    "runs/pristine-repair1/verifier/reward.txt": "9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa",
    "logs/reference.log": "867f721de195a8b9246c22b48cb62176b7622ca7d0003a99edd50f51cd7d1046",
    "runs/reference/qualified-attempt-01/evidence/action.returncode.txt": "703d2c10fa601276a4dd96193faed68902a642a44eb5b01b40d6fc8499e12822",
    "runs/reference/qualified-attempt-01/evidence/action.stderr.txt": "90814ce2f0e98b40d554373d5131b08ad178e934c4b4115ae73a7b163a4f216b",
    "runs/reference/qualified-attempt-01/evidence/action.stdout.txt": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "build/Dockerfile.task125.repair1": "62eca450f06628985341eada15eaeea06117cb7ccabaf62effb246285f52c239",
}
MIN_FREE_BYTES = 40 * 1024**3
WARNING_FREE_BYTES = 44 * 1024**3
GROWTH_STOP_BYTES = int(2.25 * 1024**3)
PHASE_TIMEOUT_SECONDS = 600
BUNDLE_REQUIRED = {
    "run_pristine.sh",
    "run_reference.sh",
    "run_reset.sh",
    "task126_snapshot_initial_state.py",
    "task126_verifier_contract.py",
}


class GateError(RuntimeError):
    pass


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def free_space_bytes(path: Path) -> int:
    info = os.statvfs(path)
    return info.f_bavail * info.f_frsize


def disk_stop_reason(
    baseline_free_bytes: int,
    current_free_bytes: int,
    elapsed_seconds: float,
    timeout_seconds: int = PHASE_TIMEOUT_SECONDS,
) -> str | None:
    growth = baseline_free_bytes - current_free_bytes
    if growth >= GROWTH_STOP_BYTES:
        return "growth-stop-threshold"
    if current_free_bytes <= MIN_FREE_BYTES:
        return "minimum-free-space-threshold"
    if elapsed_seconds >= timeout_seconds:
        return "phase-timeout"
    return None


def canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def write_exclusive_json(path: Path, value: Any) -> None:
    payload = json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def docker_output(argv: list[str], timeout: int = 30) -> str:
    result = subprocess.run(
        argv, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout, env=minimal_env(),
    )
    if result.returncode:
        raise GateError(f"read-only Docker check failed ({argv[1]}): {result.stderr.strip()[:500]}")
    return result.stdout.strip()


def minimal_env() -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/home/ywj"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }


def verify_task_source() -> dict[str, Any]:
    if not TASK_SOURCE.is_dir():
        raise GateError("frozen Task source directory is missing")
    observed_tree = source_tree_sha256(TASK_SOURCE)
    if observed_tree != FROZEN_TREE_SHA256:
        raise GateError("frozen Task source tree hash mismatch")
    observed_files: dict[str, str] = {}
    for relative, expected in SOURCE_FILE_SHA256.items():
        path = TASK_SOURCE / relative
        if not path.is_file():
            raise GateError(f"frozen Task input missing: {relative}")
        actual = sha256_file(path)
        if actual != expected:
            raise GateError(f"frozen Task file hash mismatch: {relative}")
        observed_files[relative] = actual
    return {"tree_sha256": observed_tree, "files": observed_files, "verified_files": len(observed_files)}


def verify_task125_evidence() -> dict[str, Any]:
    observed: dict[str, str] = {}
    for relative, expected in TASK125_EVIDENCE_SHA256.items():
        path = TASK125_ROOT / relative
        if not path.is_file():
            raise GateError(f"Task125 immutable evidence missing: {relative}")
        actual = sha256_file(path)
        if actual != expected:
            raise GateError(f"Task125 immutable evidence changed: {relative}")
        observed[relative] = actual
    return {"files_checked": len(observed), "sha256": observed}


def verify_bundle(bundle_dir: Path) -> dict[str, str]:
    manifest_path = bundle_dir / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt"
    if not manifest_path.is_file():
        raise GateError("runtime bundle SHA256 manifest missing")
    manifest: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        parts = line.split("  ", 1)
        if len(parts) != 2:
            continue
        digest, name = parts
        if len(digest) == 64 and name:
            manifest[name] = digest
    if set(manifest) != BUNDLE_REQUIRED:
        raise GateError("runtime bundle file set differs from the required set")
    for name, expected in manifest.items():
        path = bundle_dir / name
        if not path.is_file() or sha256_file(path) != expected:
            raise GateError(f"runtime bundle SHA256 mismatch: {name}")
    return manifest


def verify_image_and_daemon() -> dict[str, Any]:
    docker_root = Path(docker_output(["docker", "info", "--format", "{{.DockerRootDir}}"])).resolve()
    daemon_version = docker_output(["docker", "info", "--format", "{{.ServerVersion}}"])
    raw = docker_output([
        "docker", "image", "inspect", IMAGE_ID,
        "--format",
        "{{.Id}}|{{.Os}}|{{.Architecture}}|{{.Size}}|"
        "{{index .Config.Labels \"org.rlsd.task125.task-id\"}}|"
        "{{index .Config.Labels \"org.rlsd.task125.variant\"}}",
    ])
    parts = raw.split("|")
    if len(parts) != 6:
        raise GateError("repair image identity output is malformed")
    image_id, os_name, arch, size, task_label, variant = parts
    if (image_id, os_name, arch, task_label, variant) != (
        IMAGE_ID, "linux", "amd64", TASK_ID, "repair1"
    ):
        raise GateError("reusable Task125 repair image identity mismatch")
    if IMAGE_TAG not in docker_output([
        "docker", "image", "inspect", IMAGE_ID, "--format", "{{json .RepoTags}}"
    ]):
        raise GateError("expected Task125 repair tag is not bound to the frozen image")
    task126_containers = docker_output([
        "docker", "ps", "-aq", "--filter", f"label={TASK126_LABEL_KEY}={TASK126_LABEL}"
    ])
    if task126_containers:
        raise GateError("a Task126-labelled container already exists")
    return {
        "docker_root": str(docker_root),
        "docker_server_version": daemon_version,
        "image_id": image_id,
        "image_tag": IMAGE_TAG,
        "image_os": os_name,
        "image_architecture": arch,
        "image_size_bytes": int(size),
        "image_task_label": task_label,
        "image_variant_label": variant,
        "task126_existing_container_count": 0,
        "docker_root_free_bytes": free_space_bytes(docker_root),
    }


def preflight(bundle_dir: Path) -> dict[str, Any]:
    if RUN_ROOT.exists():
        raise GateError("Task126 run root already exists; refusing reuse or overwrite")
    if not RUN_ROOT.parent.is_dir() or not os.access(RUN_ROOT.parent, os.W_OK):
        raise GateError("Task126 output parent is missing or not writable")
    source = verify_task_source()
    task125 = verify_task125_evidence()
    bundle = verify_bundle(bundle_dir)
    daemon = verify_image_and_daemon()
    root_free = daemon["docker_root_free_bytes"]
    if root_free <= WARNING_FREE_BYTES:
        raise GateError("Docker root free space is at/below the 44 GiB warning floor")
    data_free = free_space_bytes(Path("/mnt/data"))
    return {
        "schema": "TASK126_PREFLIGHT_V1",
        "checked_at_utc": utc_now(),
        "task_id": TASK_ID,
        "task_index": TASK_INDEX,
        "task_source": source,
        "reusable_image": daemon,
        "runtime_bundle": bundle,
        "runtime_bundle_manifest_sha256": sha256_file(
            bundle_dir / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt"
        ),
        "task125_immutable_evidence": {
            "files_checked": task125["files_checked"],
            "all_hashes_match": True,
        },
        "output_root_absent": True,
        "mnt_data_free_bytes": data_free,
        "resource_limits": {
            "container_cpus": 1,
            "container_memory": "2g",
            "container_pids": 256,
            "minimum_docker_root_free_bytes": MIN_FREE_BYTES,
            "warning_docker_root_free_bytes": WARNING_FREE_BYTES,
            "growth_stop_bytes": GROWTH_STOP_BYTES,
            "phase_timeout_seconds": PHASE_TIMEOUT_SECONDS,
        },
        "scope": {
            "docker_build": False,
            "docker_pull": False,
            "model_or_gpu": False,
            "verifier_stages": ["pristine", "reference"],
            "reset_instances": 2,
            "task_count": 1,
            "task125_mutation": False,
        },
    }


def append_event(path: Path, event: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(event, sort_keys=True, separators=(",", ":")) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def stop_owned_container(name: str, log_handle: Any) -> bool:
    result = subprocess.run(
        [
            "docker", "inspect", "--format",
            f"{{{{index .Config.Labels \"{TASK126_LABEL_KEY}\"}}}}", name,
        ], check=False, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, timeout=15, env=minimal_env(),
    )
    if result.returncode or result.stdout.strip() != TASK126_LABEL:
        return False
    subprocess.run(
        ["docker", "stop", "--time", "10", name], check=False,
        stdout=log_handle, stderr=subprocess.STDOUT, timeout=20, env=minimal_env(),
    )
    return True


def container_argv(
    phase: str,
    runtime_dir: Path,
    task_tests: Path,
    evidence_dir: Path,
    logs_dir: Path,
) -> list[str]:
    name = CONTAINER_NAMES[phase]
    script = {
        "pristine": "/task126/run_pristine.sh",
        "reference": "/task126/run_reference.sh",
        "reset-01": "/task126/run_reset.sh",
        "reset-02": "/task126/run_reset.sh",
    }[phase]
    network = "none" if phase.startswith("reset-") else "bridge"
    return [
        "docker", "run", "--rm", "--pull=never",
        "--name", name,
        "--label", f"{TASK126_LABEL_KEY}={TASK126_LABEL}",
        "--label", f"{TASK126_LABEL_KEY}.phase={phase}",
        "--cpus=1", "--memory=2g", "--pids-limit=256",
        "--network", network,
        "--cap-drop=NET_RAW", "--security-opt=no-new-privileges",
        "--env", "CUDA_VISIBLE_DEVICES=",
        "--mount", f"type=bind,src={runtime_dir},dst=/task126,readonly",
        "--mount", f"type=bind,src={task_tests},dst=/tests,readonly",
        "--mount", f"type=bind,src={evidence_dir},dst=/evidence",
        "--mount", f"type=bind,src={logs_dir},dst=/logs",
        "--workdir", "/home/user",
        "--entrypoint", "/bin/bash",
        IMAGE_ID, script,
    ]


def run_guarded_phase(
    phase: str,
    root: Path,
    docker_root: Path,
    baseline_free: int,
) -> dict[str, Any]:
    container_name = CONTAINER_NAMES[phase]
    stage_root = root / "runs" / phase
    evidence_dir = stage_root / "evidence"
    logs_dir = stage_root / "logs"
    stage_root.mkdir(mode=0o700)
    evidence_dir.mkdir(mode=0o700)
    logs_dir.mkdir(mode=0o700)
    (logs_dir / "verifier").mkdir(mode=0o700)
    log_path = root / "logs" / f"{phase}.log"
    disk_path = root / "logs" / f"{phase}-disk.tsv"
    if log_path.exists() or disk_path.exists():
        raise GateError(f"phase evidence already exists; refusing: {phase}")
    command = container_argv(
        phase,
        root / ("runtime_positive" if phase == "reference" else "runtime"),
        TASK_SOURCE / "tests",
        evidence_dir,
        logs_dir,
    )
    if docker_output(["docker", "ps", "-aq", "--filter", f"name=^{container_name}$"]):
        raise GateError(f"phase container name already exists: {container_name}")
    append_event(root / "events.jsonl", {
        "event": "phase_started", "phase": phase, "at_utc": utc_now(),
        "container_name": container_name, "network": "none" if phase.startswith("reset-") else "bridge",
        "command_sha256": hashlib.sha256(json.dumps(command).encode()).hexdigest(),
    })
    stop_reason: str | None = None
    warned = False
    started = time.monotonic()
    with log_path.open("x", encoding="utf-8") as log, disk_path.open("x", encoding="utf-8") as disk:
        disk.write("utc\tfree_bytes\tdelta_from_baseline_bytes\tstate\n")
        disk.flush()
        child = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True, close_fds=True, env=minimal_env(),
        )
        try:
            while child.poll() is None:
                free = free_space_bytes(docker_root)
                growth = baseline_free - free
                state = "running"
                if not warned and free <= WARNING_FREE_BYTES:
                    state = "warning-free-space"
                    warned = True
                stop_reason = disk_stop_reason(baseline_free, free, time.monotonic() - started)
                if stop_reason:
                    state = f"stop:{stop_reason}"
                disk.write(f"{utc_now()}\t{free}\t{growth}\t{state}\n")
                disk.flush()
                if stop_reason:
                    try:
                        os.killpg(child.pid, signal.SIGINT)
                    except ProcessLookupError:
                        pass
                    try:
                        child.wait(timeout=20)
                    except subprocess.TimeoutExpired:
                        try:
                            os.killpg(child.pid, signal.SIGTERM)
                        except ProcessLookupError:
                            pass
                        try:
                            child.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            try:
                                os.killpg(child.pid, signal.SIGKILL)
                            except ProcessLookupError:
                                pass
                            child.wait()
                    stop_owned_container(container_name, log)
                    break
                time.sleep(2)
        except BaseException:
            try:
                os.killpg(child.pid, signal.SIGINT)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=20)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    child.wait()
            stop_owned_container(container_name, log)
            raise
        rc = child.wait()
        final_free = free_space_bytes(docker_root)
        final_growth = baseline_free - final_free
        disk.write(f"{utc_now()}\t{final_free}\t{final_growth}\tfinal:rc={rc};stop={stop_reason or 'none'}\n")
        disk.flush()
        os.fsync(disk.fileno())
        log.flush()
        os.fsync(log.fileno())
    append_event(root / "events.jsonl", {
        "event": "phase_finished", "phase": phase, "at_utc": utc_now(),
        "container_returncode": rc, "stop_reason": stop_reason,
        "docker_root_free_bytes": final_free, "docker_root_growth_bytes": final_growth,
        "container_name": container_name,
    })
    return {
        "phase": phase,
        "container_name": container_name,
        "returncode": rc,
        "stop_reason": stop_reason,
        "docker_root_free_bytes": final_free,
        "docker_root_growth_bytes": final_growth,
        "log_sha256": sha256_file(log_path),
        "disk_log_sha256": sha256_file(disk_path),
        "evidence_dir": str(evidence_dir),
        "logs_dir": str(logs_dir),
    }


def read_reward(path: Path) -> str:
    if not path.is_file():
        raise GateError("Verifier reward file is missing")
    value = path.read_text(encoding="utf-8").strip()
    if value not in {"0", "1"}:
        raise GateError("Verifier reward is not a binary value")
    return value


def validate_container_stage(phase: str, result: dict[str, Any], parser: Any) -> dict[str, Any]:
    if result["returncode"] != 0 or result["stop_reason"] is not None:
        raise GateError(f"container stage failed: {phase}, rc={result['returncode']}, stop={result['stop_reason']}")
    evidence = Path(result["evidence_dir"])
    logs = Path(result["logs_dir"])
    initial_stdout = evidence / "initial_state.stdout.txt"
    initial_rc = evidence / "initial_state.returncode.txt"
    initial_result: dict[str, Any] | None = None
    if phase in {"pristine", "reference"}:
        if not initial_stdout.is_file() or not initial_rc.is_file() or initial_rc.read_text().strip() != "0":
            raise GateError(f"initial-state check did not complete successfully: {phase}")
        initial_result = parser.parse_pytest_summary(
            initial_stdout.read_text(encoding="utf-8", errors="replace"),
            expected_count=3,
            expected_kind="passed",
        )
    if phase == "pristine":
        verifier_stdout = evidence / "verifier.stdout.txt"
        verifier_rc = evidence / "verifier_script.returncode.txt"
        if not verifier_stdout.is_file() or not verifier_rc.is_file() or verifier_rc.read_text().strip() != "0":
            raise GateError("Pristine Verifier did not complete normally")
        summary = parser.parse_pytest_summary(
            verifier_stdout.read_text(encoding="utf-8", errors="replace"),
            expected_count=4,
            expected_kind="failed",
        )
        reward = parser.validate_reward(
            read_reward(logs / "verifier" / "reward.txt"), expected="0"
        )
        return {
            "status": "PRISTINE_EXPECTED_NEGATIVE_PASS",
            "initial_state_tests": initial_result,
            "verifier_tests": summary,
            "reward": reward,
            "verifier_stdout_sha256": sha256_file(verifier_stdout),
            "verifier_stderr_sha256": sha256_file(evidence / "verifier.stderr.txt"),
            "reward_file_sha256": sha256_file(logs / "verifier" / "reward.txt"),
        }
    if phase == "reference":
        action_rc = evidence / "action.returncode.txt"
        if not action_rc.is_file() or action_rc.read_text().strip() != "0":
            raise GateError("frozen reference action did not complete with return code 0")
        verifier_stdout = evidence / "verifier.stdout.txt"
        verifier_rc = evidence / "verifier_script.returncode.txt"
        if not verifier_stdout.is_file() or not verifier_rc.is_file() or verifier_rc.read_text().strip() != "0":
            raise GateError("Reference Verifier did not complete normally")
        summary = parser.parse_pytest_summary(
            verifier_stdout.read_text(encoding="utf-8", errors="replace"),
            expected_count=4,
            expected_kind="passed",
        )
        reward = parser.validate_reward(
            read_reward(logs / "verifier" / "reward.txt"), expected="1"
        )
        action_sha = (evidence / "action.sha256.txt").read_text().strip()
        action_mode = (evidence / "action.mode.txt").read_text().strip()
        if action_sha != SOLUTION_SHA256 or action_mode != "600":
            raise GateError("container reference file identity or mode mismatch")
        return {
            "status": "REFERENCE_EXPECTED_POSITIVE_PASS",
            "initial_state_tests": initial_result,
            "action_returncode": 0,
            "action_stdout_sha256": sha256_file(evidence / "action.stdout.txt"),
            "action_stderr_sha256": sha256_file(evidence / "action.stderr.txt"),
            "action_sha256": action_sha,
            "action_mode_octal": action_mode,
            "verifier_tests": summary,
            "reward": reward,
            "verifier_stdout_sha256": sha256_file(verifier_stdout),
            "verifier_stderr_sha256": sha256_file(evidence / "verifier.stderr.txt"),
            "reward_file_sha256": sha256_file(logs / "verifier" / "reward.txt"),
        }
    if phase.startswith("reset-"):
        snapshot = evidence / "initial_snapshot.json"
        if not snapshot.is_file() or not (evidence / "initial_snapshot.stderr.txt").is_file():
            raise GateError(f"reset snapshot missing: {phase}")
        return {
            "status": "RESET_SNAPSHOT_CAPTURED",
            "snapshot_sha256": sha256_file(snapshot),
            "snapshot": json.loads(snapshot.read_text(encoding="utf-8")),
        }
    raise GateError(f"unknown phase: {phase}")


def copy_runtime_assets(root: Path, bundle_dir: Path, code_commit: str) -> dict[str, Any]:
    manifest = verify_bundle(bundle_dir)
    runtime = root / "runtime"
    runtime_positive = root / "runtime_positive"
    runtime.mkdir(mode=0o700)
    runtime_positive.mkdir(mode=0o700)
    for name in sorted(manifest):
        for target_root in (runtime, runtime_positive):
            shutil.copyfile(bundle_dir / name, target_root / name)
            os.chmod(target_root / name, 0o644)
    shutil.copyfile(bundle_dir / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt", runtime / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt")
    shutil.copyfile(bundle_dir / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt", runtime_positive / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt")
    os.chmod(runtime / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt", 0o644)
    os.chmod(runtime_positive / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt", 0o644)
    runner_path = Path(__file__).resolve()
    shutil.copyfile(runner_path, runtime / "task126_runner.py")
    shutil.copyfile(runner_path, runtime_positive / "task126_runner.py")
    initial_state = TASK_SOURCE / "environment/test_initial_state.py"
    for target_root in (runtime, runtime_positive):
        shutil.copyfile(initial_state, target_root / "test_initial_state.py")
        os.chmod(target_root / "test_initial_state.py", 0o644)
    solution_source = TASK_SOURCE / "solution/solve.sh"
    solution_target = runtime_positive / "solve.sh"
    with solution_source.open("rb") as src, solution_target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    os.chmod(solution_target, 0o600)
    if sha256_file(solution_target) != SOLUTION_SHA256:
        raise GateError("private Task126 reference copy SHA256 mismatch")
    bundle_hashes = {
        name: sha256_file(runtime / name) for name in sorted(manifest)
    }
    return {
        "code_commit": code_commit,
        "runner_sha256": sha256_file(runner_path),
        "bundle_files_sha256": bundle_hashes,
        "bundle_manifest_sha256": sha256_file(runtime / "TASK126_RUNTIME_BUNDLE_SHA256SUMS.txt"),
        "initial_state_test_sha256": sha256_file(runtime / "test_initial_state.py"),
        "reference_solution_sha256": sha256_file(solution_target),
        "reference_solution_mode_octal": format(solution_target.stat().st_mode & 0o777, "03o"),
        "reference_solution_present_in_pristine_runtime": False,
    }


def execute(bundle_dir: Path, code_commit: str) -> dict[str, Any]:
    preflight_result = preflight(bundle_dir)
    RUN_ROOT.mkdir(mode=0o700)
    (RUN_ROOT / "logs").mkdir(mode=0o700)
    (RUN_ROOT / "evidence").mkdir(mode=0o700)
    (RUN_ROOT / "runs").mkdir(mode=0o700)
    (RUN_ROOT / "events.jsonl").open("x", encoding="utf-8").close()
    try:
        runtime_identity = copy_runtime_assets(RUN_ROOT, bundle_dir, code_commit)
        frozen_identity = preflight_result["task_source"]
        task125_identity = verify_task125_evidence()
        preflight_result["runtime_identity"] = runtime_identity
        preflight_result["task125_immutable_evidence"]["files_checked"] = task125_identity["files_checked"]
        write_exclusive_json(RUN_ROOT / "PRECHECK.json", preflight_result)
        write_exclusive_json(RUN_ROOT / "RUN_STARTED.json", {
            "schema": "TASK126_RUN_STARTED_V1",
            "started_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "run_root": str(RUN_ROOT),
            "code_commit": code_commit,
            "task_source_tree_sha256": frozen_identity["tree_sha256"],
            "image_id": IMAGE_ID,
            "runtime_sha256": runtime_identity["runner_sha256"],
            "execution_budget": {
                "pristine_instances": 1,
                "reference_instances": 1,
                "reset_instances": 2,
                "models": 0,
                "gpu": 0,
                "builds": 0,
                "pulls": 0,
            },
        })
        append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_started", "at_utc": utc_now(), "code_commit": code_commit,
        })
        docker_root = Path(preflight_result["reusable_image"]["docker_root"])
        baseline_free = preflight_result["reusable_image"]["docker_root_free_bytes"]
        # Keep only the bundle's parser on the import path; this is a local, pinned file.
        sys.path.insert(0, str(bundle_dir))
        import task126_verifier_contract as verifier_contract

        phase_records: dict[str, Any] = {}
        initial_snapshots: dict[str, Any] = {}
        for phase in ("pristine", "reference", "reset-01", "reset-02"):
            result = run_guarded_phase(phase, RUN_ROOT, docker_root, baseline_free)
            validation = validate_container_stage(phase, result, verifier_contract)
            phase_records[phase] = {**result, **{k: v for k, v in validation.items() if k != "snapshot"}}
            if "snapshot" in validation:
                initial_snapshots[phase] = validation["snapshot"]
                phase_records[phase]["snapshot_sha256"] = validation["snapshot_sha256"]
            elif phase in {"pristine", "reference"}:
                snap_path = Path(result["evidence_dir"]) / "initial_snapshot.json"
                if not snap_path.is_file():
                    raise GateError(f"initial environment snapshot missing: {phase}")
                initial_snapshots[phase] = json.loads(snap_path.read_text(encoding="utf-8"))
                phase_records[phase]["initial_snapshot_sha256"] = sha256_file(snap_path)
            append_event(RUN_ROOT / "events.jsonl", {
                "event": "phase_validated", "phase": phase, "at_utc": utc_now(),
                "status": validation["status"],
            })

        pristine_snapshot = initial_snapshots["pristine"]
        comparable = [
            "reference", "reset-01", "reset-02",
        ]
        reset_comparisons: dict[str, bool] = {}
        for phase in comparable:
            reset_comparisons[phase] = initial_snapshots[phase] == pristine_snapshot
        if not all(reset_comparisons.values()):
            raise GateError("normalized fresh-container initial-state snapshots differ")

        after_task125 = verify_task125_evidence()
        if after_task125["sha256"] != task125_identity["sha256"]:
            raise GateError("Task125 immutable evidence changed during Task126")
        final_free = free_space_bytes(docker_root)
        remaining_containers = docker_output([
            "docker", "ps", "-aq", "--filter", f"label={TASK126_LABEL_KEY}={TASK126_LABEL}"
        ])
        if remaining_containers:
            raise GateError("Task126 container remains after all phases")
        summary = {
            "schema": "TASK126_SINGLE_ENV_RESULT_V1",
            "status": "TASK126_SINGLE_ENV_QUALIFIED",
            "completed_at_utc": utc_now(),
            "task_id": TASK_ID,
            "task_index": TASK_INDEX,
            "code_commit": code_commit,
            "run_started_sha256": sha256_file(RUN_ROOT / "RUN_STARTED.json"),
            "precheck_sha256": sha256_file(RUN_ROOT / "PRECHECK.json"),
            "task_source_tree_sha256": frozen_identity["tree_sha256"],
            "image_id": IMAGE_ID,
            "runtime_identity": runtime_identity,
            "phase_results": phase_records,
            "reset_snapshot_comparisons_to_pristine": reset_comparisons,
            "reset_snapshot_sha256": {
                phase: canonical_sha256(initial_snapshots[phase]) for phase in initial_snapshots
            },
            "task125_immutable_files_checked_before_and_after": after_task125["files_checked"],
            "task125_evidence_unchanged": True,
            "docker_root_free_before_bytes": baseline_free,
            "docker_root_free_after_bytes": final_free,
            "task126_remaining_container_count": 0,
            "docker_builds": 0,
            "docker_pulls": 0,
            "models": 0,
            "gpu": 0,
        }
        write_exclusive_json(RUN_ROOT / "summary.json", summary)
        append_event(RUN_ROOT / "events.jsonl", {
            "event": "run_completed", "at_utc": utc_now(), "status": summary["status"],
        })
        return summary
    except BaseException as exc:
        failure = {
            "schema": "TASK126_FAILURE_V1",
            "failed_at_utc": utc_now(),
            "task_id": TASK_ID,
            "run_root": str(RUN_ROOT),
            "stage": "launch_or_phase_execution",
            "exception_type": type(exc).__name__,
            "reason": str(exc)[:1000],
            "run_started": (RUN_ROOT / "RUN_STARTED.json").is_file(),
            "one_shot_rule": "No automatic retry, resume, or replacement instance.",
        }
        if RUN_ROOT.exists() and not (RUN_ROOT / "FAILURE.json").exists():
            try:
                write_exclusive_json(RUN_ROOT / "FAILURE.json", failure)
                append_event(RUN_ROOT / "events.jsonl", {
                    "event": "run_failed", "at_utc": utc_now(),
                    "exception_type": type(exc).__name__, "reason": str(exc)[:500],
                })
            except Exception:
                pass
        raise


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("preflight", "launch"), required=True)
    parser.add_argument("--bundle-dir", type=Path, required=True)
    parser.add_argument("--code-commit", default="UNSET")
    args = parser.parse_args()
    signal.signal(signal.SIGINT, lambda _signum, _frame: (_ for _ in ()).throw(KeyboardInterrupt()))
    signal.signal(signal.SIGTERM, lambda _signum, _frame: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        if args.mode == "preflight":
            result = preflight(args.bundle_dir)
        else:
            if args.code_commit == "UNSET":
                raise GateError("launch requires the frozen Task126 code commit")
            result = execute(args.bundle_dir, args.code_commit)
        print(json.dumps(result, sort_keys=True, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({
            "status": "PREBUILD_BLOCKED" if args.mode == "preflight" else "FAILED_ONE_SHOT",
            "error_type": type(exc).__name__,
            "reason": str(exc)[:1000],
            "run_root_exists": RUN_ROOT.exists(),
        }, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
