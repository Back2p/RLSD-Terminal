"""Disposable Docker-backed adapter for the Task152 CPU engineering canary.

This implements the narrow adapter interface consumed by the production
TermiGenSkyRLEnv. It is not an environment-qualification runner and cannot
create a Claim. The only accepted command is a harmless fixed printf action.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time
from typing import Any, Mapping
from uuid import uuid4

from terminal_rlsd.termigen_env import StepResult, VerifyResult, VerifierContractError
from handoff.task152.runtime.task152_reward_bridge import (
    RewardBridgeError,
    canonical_bridge_bytes,
    normalize_adapter_evidence,
    validate_reward_projection,
)


TASK_ID = "task_000000_f592bd63"
IMAGE_ID = "sha256:226745399b545fa5f8004926054d9008f82f801acd3859d1b8b5194b74d9d334"
FROZEN_TREE_SHA256 = "354abb5611e785f88c64b19cb476cf71e18bde9910fdcda48d425e7d2652e245"
FROZEN_VERIFIER_SHA256 = "52d87e5cb768634d6a7bda203b72ea77c802fdb9e8700d3d7cdcf631080c3298"
FROZEN_TEST_SHA256 = "4c12e08e66ca5350bb42d2c22e2a6be486d56d8eaabf8f109ffe34c7a922fd15"
FROZEN_SNAPSHOT_SHA256 = "7a60b22da3842c0069d3d0fbec11e1fd9d7c749b865de1d2cd99425542cc3417"
FROZEN_ADAPTER_SHA256 = "cb80594875269286429c4efdfd88d235ee765a12b5061c37d78fbadad4394234"
FROZEN_CONTRACT_SHA256 = "f610432f98b78113cca4ead1bae698a9297f18b6be2a9b32fa014327da7dbfb7"
FROZEN_ACTION = "printf 'task152-engineering-canary-ok\\n'"
TASK153_FIXED_ACTION = "printf 'task153-engineering-canary-ok\\n'"
TASK155_FIXED_ACTION = "printf 'task155-engineering-canary-ok\\n'"
TASK157_FIXED_ACTION = "printf 'task157-engineering-canary-ok\\n'"
MIN_DOCKER_FREE_BYTES = 40 * 1024**3
WARN_DOCKER_FREE_BYTES = 44 * 1024**3
MAX_DOCKER_GROWTH_BYTES = int(2.25 * 1024**3)
FROZEN_VERIFIER_CONTAINER_ENV = (
    "CUDA_VISIBLE_DEVICES=",
    "PYTHONDONTWRITEBYTECODE=1",
    "PYTHONPATH=/task132-deps",
    "PYTHONNOUSERSITE=1",
    "PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
    "NO_COLOR=1",
)
EXPECTED_PYTEST_DISTRIBUTIONS = {
    "pytest": "8.4.1", "pluggy": "1.6.0", "iniconfig": "2.3.0",
    "packaging": "25.0", "pygments": "2.19.2",
}


class Task152DockerError(RuntimeError):
    pass


def _verify_result_from_reward_bridge(
    bridge: Mapping[str, Any], *, command: str, stdout: str, stderr: str,
    returncode: int, timed_out: bool, reward_path: str, observation: str,
    started_at: float, finished_at: float,
) -> VerifyResult:
    """Project a fully validated bridge into TermiGen's numeric API once."""
    try:
        validate_reward_projection(
            status=bridge.get("status"), raw_reward=bridge.get("raw_reward"),
            reward=bridge.get("normalized_reward"),
            reward_written=bridge.get("reward_written"),
        )
    except RewardBridgeError as exc:
        raise VerifierContractError("normalized reward bridge is invalid") from exc
    expected_phase = "pristine" if bridge.get("status") == "VALID_NEGATIVE" else "reference"
    if bridge.get("phase") != expected_phase:
        raise VerifierContractError("Verifier status and phase are inconsistent")
    if type(returncode) is not int or returncode != 0 or type(timed_out) is not bool or timed_out:
        raise VerifierContractError("adapter execution did not complete successfully")
    return VerifyResult(
        command=command, stdout=stdout, stderr=stderr, returncode=returncode,
        timed_out=timed_out, reward=float(bridge["normalized_reward"]),
        reward_text=bridge["raw_reward"], reward_path=reward_path,
        observation=observation, started_at=started_at, finished_at=finished_at,
        duration_s=finished_at - started_at,
    )


def _normalized_capabilities(value: Any) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        return None
    normalized = []
    for item in value:
        name = item.upper()
        if name.startswith("CAP_"):
            name = name[4:]
        normalized.append(name)
    return sorted(normalized)


def _validate_verifier_container_env(env: Any) -> None:
    if not isinstance(env, list) or any(not isinstance(item, str) for item in env):
        raise Task152DockerError("container environment inventory is malformed")
    for expected in FROZEN_VERIFIER_CONTAINER_ENV:
        key = expected.split("=", 1)[0]
        observed = [item for item in env if item.split("=", 1)[0] == key]
        if observed != [expected]:
            raise Task152DockerError("container verifier runtime environment differs from Task132")


def validate_pytest_environment_probe(value: Any) -> dict[str, Any]:
    """Validate metadata/import evidence produced inside the isolated image.

    The probe is intentionally stronger than checking Docker's Env inventory:
    it proves that ``python3 -S`` can resolve pytest and its distribution
    metadata from the read-only Task132 dependency mount.
    """
    if not isinstance(value, Mapping):
        raise Task152DockerError("pytest environment probe is not an object")
    versions = value.get("distributions")
    metadata_paths = value.get("metadata_paths")
    sys_path = value.get("sys_path")
    pytest_module = value.get("pytest_module")
    if (value.get("python") != "3.12.15"
            or versions != EXPECTED_PYTEST_DISTRIBUTIONS
            or not isinstance(metadata_paths, Mapping)
            or set(metadata_paths) != set(EXPECTED_PYTEST_DISTRIBUTIONS)
            or not isinstance(sys_path, list)
            or "/task132-deps" not in sys_path
            or not isinstance(pytest_module, str)
            or not pytest_module.startswith("/task132-deps/")):
        raise Task152DockerError("pytest runtime or distribution metadata differs from Task132")
    for path in metadata_paths.values():
        if not isinstance(path, str) or not path.startswith("/task132-deps/"):
            raise Task152DockerError("pytest distribution metadata was not found under /task132-deps")
    return dict(value)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_tree_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in Path(root).rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(path.stat().st_size.to_bytes(8, "big"))
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


class Task152DockerAdapter:
    """One owned container, one fixed command, then the frozen Task132 Verifier."""

    def __init__(self, *, config: Mapping[str, Any], **kwargs: Any):
        del kwargs  # The production wrapper passes its SIF adapter kwargs too.
        self.config = dict(config)
        self.task_id = str(self.config["task_id"])
        self.image_id = str(self.config["image_id"])
        self.task_source = Path(self.config["task_source"])
        self.tests_path = Path(self.config["tests_path"])
        self.runtime_path = Path(self.config["runtime_path"])
        self.dependencies_path = Path(self.config["dependencies_path"])
        self.evidence_path = Path(self.config["evidence_path"])
        self.logs_path = Path(self.config["logs_path"])
        self.run_id = str(self.config["run_id"])
        self.owner_namespace = str(self.config.get("owner_namespace", "task152"))
        if (not re.fullmatch(r"task[0-9]{3}", self.owner_namespace)
                or self.owner_namespace not in {"task152", "task153", "task155", "task157"}):
            raise Task152DockerError("Docker ownership namespace is not approved")
        self.require_pytest_environment = self.config.get("require_pytest_environment", False)
        if type(self.require_pytest_environment) is not bool:
            raise Task152DockerError("pytest environment preflight flag must be boolean")
        if self.owner_namespace in {"task153", "task155", "task157"} and not self.require_pytest_environment:
            raise Task152DockerError("Task153/Task155/Task157 requires the in-container pytest metadata preflight")
        expected_action = {
            "task152": FROZEN_ACTION,
            "task153": TASK153_FIXED_ACTION,
            "task155": TASK155_FIXED_ACTION,
            "task157": TASK157_FIXED_ACTION,
        }[self.owner_namespace]
        if self.config.get("fixed_action", expected_action) != expected_action:
            raise Task152DockerError("fixed engineering action differs from its ownership namespace")
        self.fixed_action = expected_action
        self.docker_cli = str(self.config.get("docker_cli", "docker"))
        self.agent_timeout_s = float(self.config.get("agent_timeout_s", 30.0))
        self.verifier_timeout_s = float(self.config.get("verifier_timeout_s", 180.0))
        self.outer_verifier_timeout_s = self.verifier_timeout_s + 30.0
        self.container_name = f"{self.owner_namespace}-canary-{self.run_id}-{uuid4().hex[:8]}"
        self.episode_id = f"{self.owner_namespace}-episode-{uuid4().hex}"
        self.active = False
        self.closed = False
        self._verified = False
        self._step_count = 0
        self._docker_root = ""
        self.docker_root_free_before_bytes: int | None = None
        self.docker_root_free_after_bytes: int | None = None
        self.container_facts: dict[str, Any] = {}
        self.snapshot_sha256: str | None = None
        self.verifier_result: dict[str, Any] | None = None
        self.verifier_reward_bridge: dict[str, Any] | None = None
        self.cleanup_status = "NOT_STARTED"

    def _run(self, argv: list[str], *, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            argv, check=False, capture_output=True, text=True,
            timeout=timeout, stdin=subprocess.DEVNULL,
        )

    def _require_ok(self, argv: list[str], *, timeout: float = 30.0) -> subprocess.CompletedProcess[str]:
        result = self._run(argv, timeout=timeout)
        if result.returncode != 0:
            raise Task152DockerError(
                f"owned Docker operation failed rc={result.returncode}: {Path(argv[1]).name}"
            )
        return result

    def _docker_root_free(self) -> tuple[str, int]:
        result = self._require_ok(
            [self.docker_cli, "info", "--format", "{{.DockerRootDir}}"], timeout=15.0,
        )
        root = Path(result.stdout.strip()).resolve(strict=True)
        statvfs = os.statvfs(root)
        free = statvfs.f_bavail * statvfs.f_frsize
        return str(root), int(free)

    def _check_space(self, *, before: bool = False) -> int:
        root, free = self._docker_root_free()
        if self._docker_root and root != self._docker_root:
            raise Task152DockerError("Docker root changed during the canary")
        self._docker_root = root
        if before:
            if free <= WARN_DOCKER_FREE_BYTES:
                raise Task152DockerError("Docker root is at/below the 44 GiB warning threshold")
            self.docker_root_free_before_bytes = free
        else:
            if free <= MIN_DOCKER_FREE_BYTES:
                raise Task152DockerError("Docker root reached the 40 GiB hard reserve")
            if (self.docker_root_free_before_bytes is not None
                    and self.docker_root_free_before_bytes - free >= MAX_DOCKER_GROWTH_BYTES):
                raise Task152DockerError("Task152 Docker growth reached the stop threshold")
        return free

    def _image_identity(self) -> dict[str, Any]:
        result = self._require_ok([
            self.docker_cli, "image", "inspect", self.image_id,
            "--format", "{{json .}}",
        ], timeout=20.0)
        try:
            record = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise Task152DockerError("Docker image inspect response is not JSON") from exc
        if record.get("Id") != self.image_id:
            raise Task152DockerError("reusable Task132 image ID does not match")
        if record.get("Os") != "linux" or record.get("Architecture") != "amd64":
            raise Task152DockerError("reusable Task132 image platform differs from frozen platform")
        return {
            "image_id": record.get("Id"),
            "created": record.get("Created"),
            "size_bytes": record.get("Size"),
            "os": record.get("Os"),
            "architecture": record.get("Architecture"),
            "labels": record.get("Config", {}).get("Labels", {}),
        }

    def _inspect_container(self) -> dict[str, Any]:
        result = self._require_ok([
            self.docker_cli, "container", "inspect", self.container_name,
        ], timeout=15.0)
        try:
            rows = json.loads(result.stdout)
            if len(rows) != 1:
                raise ValueError("unexpected inspect row count")
            row = rows[0]
        except (json.JSONDecodeError, ValueError) as exc:
            raise Task152DockerError("owned container inspect output is malformed") from exc
        host = row.get("HostConfig", {})
        if row.get("Config", {}).get("Image") != self.image_id:
            raise Task152DockerError("container image differs from frozen Task132 image")
        if host.get("NetworkMode") != "none" or host.get("Privileged") is not False:
            raise Task152DockerError("container network/privilege boundary mismatch")
        if host.get("Memory") != 2 * 1024**3 or host.get("PidsLimit") != 256:
            raise Task152DockerError("container memory or PID limit differs from contract")
        if host.get("CpuQuota") not in (100000, 0) or host.get("NanoCpus") not in (1000000000, 0):
            raise Task152DockerError("container CPU limit differs from contract")
        cap_drop = host.get("CapDrop")
        cap_add = host.get("CapAdd")
        if (_normalized_capabilities(cap_drop) != ["ALL"]
                or _normalized_capabilities(cap_add) != ["DAC_OVERRIDE"]):
            raise Task152DockerError("container capability contract differs from Task152")
        if host.get("DeviceRequests"):
            raise Task152DockerError("container unexpectedly requests GPU devices")
        mounts = row.get("Mounts", [])
        destinations = {item.get("Destination") for item in mounts}
        expected = {"/task132", "/task132-deps", "/evidence", "/logs"}
        if destinations != expected:
            raise Task152DockerError("container mount set differs from Task152 allowlist")
        expected_sources = {
            "/task132": str(self.runtime_path.resolve()),
            "/task132-deps": str(self.dependencies_path.resolve()),
            "/evidence": str(self.evidence_path.resolve()),
            "/logs": str(self.logs_path.resolve()),
        }
        for item in mounts:
            if item.get("Source") != expected_sources.get(item.get("Destination")):
                raise Task152DockerError("container bind source differs from Task152 allowlist")
            if item.get("Destination") in {"/task132", "/task132-deps"} and item.get("RW") is not False:
                raise Task152DockerError("runtime/dependency input mount is writable")
            if item.get("Destination") in {"/evidence", "/logs"} and item.get("RW") is not True:
                raise Task152DockerError("evidence/log output mount is not writable")
        env = row.get("Config", {}).get("Env", [])
        _validate_verifier_container_env(env)
        if row.get("HostConfig", {}).get("AutoRemove") is not True:
            raise Task152DockerError("Task152 container is not configured for owned auto-removal")
        return {
            "container_id": row.get("Id"),
            "name": row.get("Name", "").lstrip("/"),
            "image_id": row.get("Config", {}).get("Image"),
            "uid": 0,
            "network": host.get("NetworkMode"),
            "cpu_quota": host.get("CpuQuota"),
            "memory_bytes": host.get("Memory"),
            "pids_limit": host.get("PidsLimit"),
            "privileged": host.get("Privileged"),
            "cap_drop": host.get("CapDrop"),
            "cap_add": host.get("CapAdd"),
            "cap_drop_normalized": _normalized_capabilities(cap_drop),
            "cap_add_normalized": _normalized_capabilities(cap_add),
            "gpu_device_requests": len(host.get("DeviceRequests") or []),
            "mounts": sorted(destinations),
            "reference_mount_present": any("reference" in str(item.get("Source", "")).lower()
                                            or "solution" in str(item.get("Source", "")).lower()
                                            for item in mounts),
            "docker_socket_mount_present": any(
                "docker.sock" in str(item.get("Source", "")) for item in mounts
            ),
            "cuda_visible_devices_empty": "CUDA_VISIBLE_DEVICES=" in env,
        }

    def _inspect_owned_container_state(self) -> dict[str, Any] | None:
        result = self._run([self.docker_cli, "container", "inspect", self.container_name], timeout=10.0)
        if result.returncode != 0:
            # A failed inspect is not automatically treated as absence: confirm
            # through a name-filtered Docker listing, which also fails closed if
            # the daemon is unavailable. The filter is restricted to this
            # Task152-owned exact container name.
            listing = self._require_ok([
                self.docker_cli, "container", "ls", "--all", "--quiet",
                "--filter", f"name=^{self.container_name}$",
            ], timeout=10.0)
            if listing.stdout.strip():
                raise Task152DockerError("owned container appears in Docker listing but inspect failed")
            return None
        try:
            rows = json.loads(result.stdout)
            if len(rows) != 1:
                raise ValueError("unexpected inspect row count")
            row = rows[0]
        except (json.JSONDecodeError, ValueError) as exc:
            raise Task152DockerError("owned-container cleanup inspection is malformed") from exc
        labels = row.get("Config", {}).get("Labels", {})
        if (labels.get(f"org.rlsd.{self.owner_namespace}") != "engineering-canary"
                or labels.get(f"org.rlsd.{self.owner_namespace}.run_id") != self.run_id
                or row.get("Name", "").lstrip("/") != self.container_name):
            raise Task152DockerError("refusing to manage a container without exact task ownership")
        return row

    def reset(self) -> str:
        if self.active or self.closed:
            raise Task152DockerError("Task152 Docker adapter is single-use")
        if self.task_id != TASK_ID or self.image_id != IMAGE_ID:
            raise Task152DockerError("task or Docker image identity differs from Task132 Canary")
        if source_tree_sha256(self.task_source) != FROZEN_TREE_SHA256:
            raise Task152DockerError("frozen task source tree identity mismatch")
        if sha256_file(self.tests_path / "test_final_state.py") != FROZEN_TEST_SHA256:
            raise Task152DockerError("frozen Verifier testcase SHA mismatch")
        required_runtime = {
            "task132_verifier_adapter.py": FROZEN_ADAPTER_SHA256,
            "task132_verifier_contract.py": FROZEN_CONTRACT_SHA256,
            "task132_snapshot_initial_state.py": FROZEN_SNAPSHOT_SHA256,
        }
        runtime_names = {item.name for item in self.runtime_path.iterdir()}
        if runtime_names != set(required_runtime):
            raise Task152DockerError("Task152 runtime staging must contain only the three non-Reference files")
        for name, expected_sha in required_runtime.items():
            path = self.runtime_path / name
            if path.is_symlink() or not path.is_file() or sha256_file(path) != expected_sha:
                raise Task152DockerError(f"frozen runtime identity mismatch: {name}")
        if (self.tests_path / "test.sh").is_symlink() or not (self.tests_path / "test.sh").is_file():
            raise Task152DockerError("frozen test wrapper is absent or symlinked")
        if sha256_file(self.tests_path / "test.sh") != FROZEN_VERIFIER_SHA256:
            raise Task152DockerError("frozen Verifier wrapper SHA mismatch")
        self._check_space(before=True)
        self._image_identity()
        absent = self._run([self.docker_cli, "container", "inspect", self.container_name], timeout=10.0)
        if absent.returncode == 0:
            raise Task152DockerError("Task152-owned container name already exists")

        argv = [
            self.docker_cli, "run", "--rm", "--detach", "--pull=never",
            "--name", self.container_name,
            "--label", f"org.rlsd.{self.owner_namespace}=engineering-canary",
            "--label", f"org.rlsd.{self.owner_namespace}.run_id={self.run_id}",
            "--cpus=1", "--memory=2g", "--pids-limit=256", "--network", "none",
            "--cap-drop=ALL", "--cap-add=DAC_OVERRIDE",
            "--security-opt=no-new-privileges",
            *[argument for value in FROZEN_VERIFIER_CONTAINER_ENV for argument in ("--env", value)],
            "--mount", f"type=bind,src={self.runtime_path.resolve()},dst=/task132,readonly",
            "--mount", f"type=bind,src={self.dependencies_path.resolve()},dst=/task132-deps,readonly",
            "--mount", f"type=bind,src={self.evidence_path.resolve()},dst=/evidence",
            "--mount", f"type=bind,src={self.logs_path.resolve()},dst=/logs",
            "--workdir", "/home/user", "--entrypoint", "/bin/bash", self.image_id,
            "-lc", "while :; do sleep 3600; done",
        ]
        start = self._require_ok(argv, timeout=45.0)
        if not start.stdout.strip():
            raise Task152DockerError("Docker did not return the owned container ID")
        self.active = True
        self.container_facts = self._inspect_container()
        runtime_probe = self._require_ok([
            self.docker_cli, "exec", self.container_name, "python3", "-c",
            "import json,os; print(json.dumps({'uid':os.getuid(),'gid':os.getgid(),'cuda':os.environ.get('CUDA_VISIBLE_DEVICES'),'cap_eff':next(x.split()[1] for x in open('/proc/self/status') if x.startswith('CapEff:'))}))",
        ], timeout=15.0)
        try:
            process_identity = json.loads(runtime_probe.stdout.strip().splitlines()[-1])
        except (json.JSONDecodeError, IndexError) as exc:
            raise Task152DockerError("container UID/capability probe response is malformed") from exc
        if (process_identity.get("uid") != 0 or process_identity.get("gid") != 0
                or process_identity.get("cuda") != ""
                or int(str(process_identity.get("cap_eff", "0")), 16) != 2):
            raise Task152DockerError("actual container UID/GID/CapEff/CUDA visibility mismatch")
        self.container_facts["process_identity"] = process_identity
        hidden_test_probe = self._require_ok([
            self.docker_cli, "exec", self.container_name, "/bin/bash", "-lc",
            "test ! -e /tests/test_final_state.py && test ! -e /tests/test.sh",
        ], timeout=10.0)
        del hidden_test_probe
        if self.require_pytest_environment:
            probe_code = (
                "import importlib.metadata as m, json, pathlib, pytest, sys; "
                "names=('pytest','pluggy','iniconfig','packaging','pygments'); "
                "ds={n:m.distribution(n) for n in names}; "
                "meta=lambda d:next((str(pathlib.Path(d.locate_file(p)).resolve()) "
                "for p in (d.files or ()) if str(p).endswith('.dist-info/METADATA')),None); "
                "paths={n:meta(d) for n,d in ds.items()}; "
                "versions={n:d.version for n,d in ds.items()}; "
                "print(json.dumps({'python':sys.version.split()[0],'sys_path':sys.path,"
                "'distributions':versions,'metadata_paths':paths,"
                "'pytest_module':str(pathlib.Path(pytest.__file__).resolve())},sort_keys=True))"
            )
            metadata_probe = self._require_ok([
                self.docker_cli, "exec", self.container_name,
                "python3", "-S", "-c", probe_code,
            ], timeout=20.0)
            try:
                probe_value = json.loads(metadata_probe.stdout.strip().splitlines()[-1])
            except (json.JSONDecodeError, IndexError) as exc:
                raise Task152DockerError("pytest metadata probe response is malformed") from exc
            self.container_facts["pytest_environment"] = validate_pytest_environment_probe(probe_value)
        snapshot = self._require_ok([
            self.docker_cli, "exec", self.container_name,
            "python3", "/task132/task132_snapshot_initial_state.py",
        ], timeout=60.0)
        snapshot_value = json.loads(snapshot.stdout)
        snapshot_bytes = json.dumps(snapshot_value, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
        snapshot_path = self.evidence_path / "task152_initial_snapshot.json"
        with snapshot_path.open("xb") as stream:
            stream.write(snapshot_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        self.snapshot_sha256 = hashlib.sha256(snapshot_bytes).hexdigest()
        self.docker_root_free_after_bytes = self._check_space()
        return self.episode_id

    def step(self, command: str, timeout_s: float | None = None) -> StepResult:
        if not self.active or self._verified or self._step_count != 0:
            raise Task152DockerError("Task152 accepts exactly one pre-verifier tool action")
        if command != self.fixed_action:
            raise Task152DockerError("non-canary or task-solving command is rejected")
        timeout_value = self.agent_timeout_s if timeout_s is None else float(timeout_s)
        if timeout_value <= 0:
            raise ValueError("agent timeout must be positive")
        started = time.time()
        try:
            process = self._run([
                self.docker_cli, "exec", "--workdir", "/home/user", self.container_name,
                "/bin/bash", "-lc", command,
            ], timeout=timeout_value)
            timed_out = False
            stdout, stderr, returncode = process.stdout, process.stderr, process.returncode
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            stdout = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode(errors="replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
            returncode = 124
        finished = time.time()
        self._step_count = 1
        self.docker_root_free_after_bytes = self._check_space()
        observation_parts = [stdout.rstrip("\n")] if stdout else []
        if stderr:
            observation_parts.append("[stderr]\n" + stderr.rstrip("\n"))
        observation_parts.append(f"returncode={returncode}; timed_out={str(timed_out).lower()}")
        return StepResult(
            turn_index=0, command=command, stdout=stdout, stderr=stderr,
            returncode=returncode, timed_out=timed_out,
            observation="\n".join(observation_parts), started_at=started,
            finished_at=finished, duration_s=finished - started,
        )

    def verify(self, timeout_s: float | None = None) -> VerifyResult:
        if not self.active or self._verified or self._step_count != 1:
            raise VerifierContractError("Task152 Verifier requires one finished synthetic Docker action")
        started = time.time()
        try:
            self._require_ok([
                self.docker_cli, "exec", self.container_name, "/bin/bash", "-lc",
                "mkdir -p /tests /logs/verifier /evidence && test ! -e /tests/test_final_state.py",
            ], timeout=10.0)
            source = self.tests_path / "test_final_state.py"
            if source.is_symlink() or not source.is_file():
                raise Task152DockerError("frozen Verifier testcase is absent or symlinked")
            self._require_ok([
                self.docker_cli, "cp", str(source),
                f"{self.container_name}:/tests/test_final_state.py",
            ], timeout=20.0)
            timeout_value = self.verifier_timeout_s if timeout_s is None else float(timeout_s)
            process = self._run([
                self.docker_cli, "exec", self.container_name,
                "python3", "-S", "/task132/task132_verifier_adapter.py",
                "--mode", "production", "--phase", "pristine",
                "--test-file", "/tests/test_final_state.py",
                "--evidence-dir", "/evidence",
                "--reward-file", "/logs/verifier/reward.txt",
            ], timeout=timeout_value + 30.0)
        except subprocess.TimeoutExpired as exc:
            self._verified = True
            raise VerifierContractError("Task152 frozen Verifier timed out") from exc
        finished = time.time()
        result_path = self.evidence_path / "verifier_adapter_result.json"
        if process.returncode != 0 or not result_path.is_file():
            self._verified = True
            details = process.stderr[-800:] if process.stderr else "missing adapter result"
            raise VerifierContractError(f"Task152 frozen Verifier adapter rejected evidence: {details}")
        reward_path = self.logs_path / "verifier" / "reward.txt"
        junit_path = self.evidence_path / "verifier.junit.xml"
        stdout_path = self.evidence_path / "verifier.stdout.txt"
        stderr_path = self.evidence_path / "verifier.stderr.txt"
        returncode_path = self.evidence_path / "pytest.returncode.txt"
        evidence_files = (
            result_path, reward_path, junit_path, stdout_path, stderr_path, returncode_path,
        )
        if any(path.is_symlink() or not path.is_file() for path in evidence_files):
            self._verified = True
            raise VerifierContractError("Task152 verifier evidence file is absent or symlinked")
        try:
            adapter_result_raw = result_path.read_bytes()
            adapter_result = json.loads(adapter_result_raw.decode("utf-8"))
            reward_file_raw = reward_path.read_bytes()
            bridge = normalize_adapter_evidence(
                adapter_result_raw=adapter_result_raw,
                reward_file_raw=reward_file_raw,
                junit_raw=junit_path.read_bytes(),
                stdout_raw=stdout_path.read_bytes(),
                stderr_raw=stderr_path.read_bytes(),
                pytest_returncode_raw=returncode_path.read_bytes(),
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, RewardBridgeError) as exc:
            self._verified = True
            raise VerifierContractError("Task152 frozen Verifier evidence failed strict reconciliation") from exc

        bridge_path = self.evidence_path / "verifier_reward_bridge.json"
        if bridge_path.exists() or bridge_path.is_symlink():
            self._verified = True
            raise VerifierContractError("Task152 normalized reward bridge already exists")
        bridge_raw = canonical_bridge_bytes(bridge)
        try:
            with bridge_path.open("xb") as stream:
                stream.write(bridge_raw)
                stream.flush()
                os.fsync(stream.fileno())
        except OSError as exc:
            self._verified = True
            raise VerifierContractError("Task152 normalized reward bridge could not be persisted") from exc
        self._verified = True
        self.verifier_result = adapter_result
        self.verifier_reward_bridge = bridge
        self.docker_root_free_after_bytes = self._check_space()
        return _verify_result_from_reward_bridge(
            bridge,
            command="python3 -S /task132/task132_verifier_adapter.py --mode production --phase pristine",
            stdout=process.stdout, stderr=process.stderr, returncode=process.returncode,
            timed_out=False,
            reward_path=str(reward_path), observation="Task132 frozen Verifier completed.",
            started_at=started, finished_at=finished,
        )

    def close(self) -> None:
        if self.closed:
            return
        state = self._inspect_owned_container_state()
        if state is not None and state.get("State", {}).get("Running") is True:
            self._run([self.docker_cli, "stop", "--time", "3", self.container_name], timeout=15.0)

        # Docker's --rm removal can briefly lag behind a successful `stop`.
        # Wait for that bounded race before explicitly removing the container;
        # any explicit removal is preceded by exact-name and ownership-label
        # verification above.
        deadline = time.monotonic() + 2.0
        while True:
            state = self._inspect_owned_container_state()
            if state is None or time.monotonic() >= deadline:
                break
            time.sleep(0.1)
        if state is not None:
            removed = self._run([self.docker_cli, "rm", "--force", self.container_name], timeout=15.0)
            if removed.returncode != 0 and self._inspect_owned_container_state() is not None:
                raise Task152DockerError("could not remove Task152-owned disposable container")
        if self._inspect_owned_container_state() is not None:
            raise Task152DockerError("Task152-owned container remains after close")
        self.cleanup_status = "OWNED_CONTAINER_ABSENT"
        self.active = False
        self.closed = True
        self.docker_root_free_after_bytes = self._check_space()


__all__ = [
    "EXPECTED_PYTEST_DISTRIBUTIONS", "FROZEN_ACTION", "TASK153_FIXED_ACTION",
    "TASK155_FIXED_ACTION", "Task152DockerAdapter",
    "Task152DockerError", "source_tree_sha256", "validate_pytest_environment_probe",
]
