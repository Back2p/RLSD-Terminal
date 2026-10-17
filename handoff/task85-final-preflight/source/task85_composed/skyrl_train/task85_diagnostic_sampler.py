"""Fixed two-batch task sampler for the opt-in Task85 diagnostic only.

This module is intentionally independent of model, Ray, and GPU runtime code.
It indexes the existing PromptDataset by the frozen task IDs and yields those
four records twice, in the same order. It never creates or reuses rollouts.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from skyrl_train.task84_diagnostics import (
    b0_u1_b1_guard_enabled,
    task_id_from_env_extra,
)


TASK85_FIXED_SAMPLER_ENV = "TASK85_FIXED_B0_B1_SAMPLER"
TASK85_MANIFEST_PATH_ENV = "TASK85_B0_B1_MANIFEST_PATH"
TASK85_MANIFEST_SHA256_ENV = "TASK85_B0_B1_MANIFEST_SHA256"
ROWS_PER_BATCH = 4
DIAGNOSTIC_BATCHES = 2


def task85_fixed_sampler_enabled() -> bool:
    """Enable only through an explicit Task85 flag plus the existing guard."""
    value = os.environ.get(TASK85_FIXED_SAMPLER_ENV)
    if value in (None, "", "0"):
        return False
    if value != "1":
        raise RuntimeError(f"{TASK85_FIXED_SAMPLER_ENV} must be unset, '0', or '1'")
    if not b0_u1_b1_guard_enabled():
        raise RuntimeError(
            "Task85 fixed sampler requires the existing Task84 B0/U1/B1 diagnostic guard"
        )
    manifest_binding_from_env()
    return True


def manifest_binding_from_env() -> tuple[Path, str]:
    """Return and verify the exact frozen Task85 manifest binding."""
    raw_path = os.environ.get(TASK85_MANIFEST_PATH_ENV)
    expected_sha256 = os.environ.get(TASK85_MANIFEST_SHA256_ENV)
    if not raw_path or not expected_sha256:
        raise RuntimeError(
            f"Task85 requires {TASK85_MANIFEST_PATH_ENV} and {TASK85_MANIFEST_SHA256_ENV}"
        )
    path = Path(raw_path)
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise RuntimeError(f"Task85 frozen manifest is not readable: {path}") from exc
    if digest != expected_sha256:
        raise RuntimeError("Task85 frozen B0/B1 manifest SHA256 mismatch")
    return path, digest


def canonical_task_input_sha256(prompt: Any, env_class: Any, env_extras: Any) -> str:
    """Hash the exact prompt/environment input triple using canonical JSON."""
    if not isinstance(env_extras, Mapping):
        raise RuntimeError("Task85 env_extras must be a mapping")
    try:
        payload = json.dumps(
            {"prompt": prompt, "env_class": env_class, "env_extras": env_extras},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Task85 prompt/environment input is not canonical JSON") from exc
    return hashlib.sha256(payload).hexdigest()


class Task85FixedTwoBatchSampler:
    """Yield exactly two copies of four uniquely indexed frozen task rows."""

    def __init__(
        self,
        dataset: Any,
        b0_task_ids: Sequence[str],
        b1_task_ids: Sequence[str],
        manifest_path: str | Path,
        manifest_sha256: str,
    ) -> None:
        self.dataset = dataset
        self.b0_task_ids = self._validate_task_ids("B0", b0_task_ids)
        self.b1_task_ids = self._validate_task_ids("B1", b1_task_ids)
        if self.b0_task_ids != self.b1_task_ids:
            raise RuntimeError("Task85 B0/B1 frozen task IDs and order must be identical")
        self.manifest_path = Path(manifest_path)
        self.manifest_sha256 = str(manifest_sha256)
        actual_manifest_sha256 = hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        if actual_manifest_sha256 != self.manifest_sha256:
            raise RuntimeError("Task85 frozen B0/B1 manifest SHA256 mismatch")
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError("Task85 frozen B0/B1 manifest is unreadable or invalid JSON") from exc
        if manifest.get("schema") != "task85-b0-u1-b1-review-manifest-v1":
            raise RuntimeError("Task85 manifest schema is not the frozen B0/B1 review manifest")
        if manifest.get("status") != "FROZEN_FOR_REVIEW_NOT_AUTHORIZED":
            raise RuntimeError("Task85 sampler only accepts the currently frozen review manifest")
        batches = {item.get("batch"): item for item in manifest.get("batches", [])}
        try:
            manifest_b0 = tuple(task["task_id"] for task in batches["B0"]["tasks"])
            manifest_b1 = tuple(task["task_id"] for task in batches["B1"]["tasks"])
        except (KeyError, TypeError) as exc:
            raise RuntimeError("Task85 frozen manifest lacks its B0/B1 task lists") from exc
        self._validate_task_ids("manifest B0", manifest_b0)
        self._validate_task_ids("manifest B1", manifest_b1)
        if manifest_b0 != self.b0_task_ids or manifest_b1 != self.b1_task_ids:
            raise RuntimeError("Task85 sampler task IDs/order differ from the frozen manifest")
        for batch_name in ("B0", "B1"):
            tasks = batches[batch_name]["tasks"]
            if any(len(task.get("slots", [])) != 4 for task in tasks):
                raise RuntimeError(f"Task85 manifest {batch_name} must freeze four slots per task")
        all_slots = [
            slot["rollout_uid"]
            for batch_name in ("B0", "B1")
            for task in batches[batch_name]["tasks"]
            for slot in task["slots"]
        ]
        if len(all_slots) != 32 or len(set(all_slots)) != 32:
            raise RuntimeError("Task85 manifest must contain 32 globally unique rollout UIDs")

        indices_by_task: dict[str, list[int]] = defaultdict(list)
        hashes_by_task: dict[str, list[str]] = defaultdict(list)
        for index in range(len(dataset)):
            try:
                prompt, env_class, env_extras = dataset[index]
                task_id = task_id_from_env_extra(env_extras)
                input_hash = canonical_task_input_sha256(prompt, env_class, env_extras)
            except Exception as exc:
                raise RuntimeError(
                    f"Task85 cannot establish task/input identity for dataset row {index}: {exc}"
                ) from exc
            if task_id in self.b0_task_ids:
                indices_by_task[task_id].append(index)
                hashes_by_task[task_id].append(input_hash)

        missing = [task_id for task_id in self.b0_task_ids if not indices_by_task.get(task_id)]
        duplicates = [task_id for task_id in self.b0_task_ids if len(indices_by_task.get(task_id, ())) > 1]
        if missing:
            raise RuntimeError(f"Task85 frozen task IDs missing from training dataset: {missing}")
        if duplicates:
            raise RuntimeError(f"Task85 frozen task IDs are not unique in training dataset: {duplicates}")

        self.indices = tuple(indices_by_task[task_id][0] for task_id in self.b0_task_ids)
        self.task_input_sha256 = {
            task_id: hashes_by_task[task_id][0] for task_id in self.b0_task_ids
        }
        self._attested_versions: list[int] = []

    @staticmethod
    def _validate_task_ids(batch_name: str, task_ids: Sequence[str]) -> tuple[str, ...]:
        ids = tuple(task_ids)
        if (
            len(ids) != ROWS_PER_BATCH
            or any(not isinstance(task_id, str) or not task_id for task_id in ids)
            or len(set(ids)) != ROWS_PER_BATCH
        ):
            raise RuntimeError(
                f"Task85 {batch_name} manifest must contain exactly four distinct non-empty task IDs"
            )
        return ids

    def __iter__(self) -> Iterator[int]:
        # A finite index sampler: batch_size=4 yields exactly B0 then B1.
        yield from self.indices
        yield from self.indices

    def __len__(self) -> int:
        return ROWS_PER_BATCH * DIAGNOSTIC_BATCHES

    def attest_batch(self, rows: Sequence[Mapping[str, Any]], policy_version: int) -> dict[str, Any]:
        """Verify the actual PromptDataset batch against frozen IDs and inputs."""
        version = int(policy_version)
        expected_version = len(self._attested_versions)
        if version != expected_version or version not in (0, 1):
            raise RuntimeError(
                f"Task85 expected next policy version {expected_version}, got {version}"
            )
        if len(rows) != ROWS_PER_BATCH:
            raise RuntimeError(f"Task85 batch must contain exactly four prompt rows, got {len(rows)}")

        task_ids: list[str] = []
        input_hashes: dict[str, str] = {}
        for row in rows:
            if not isinstance(row, Mapping):
                raise RuntimeError("Task85 PromptDataset collated rows must be mappings")
            task_id = task_id_from_env_extra(row.get("env_extras") or {})
            task_ids.append(task_id)
            input_hashes[task_id] = canonical_task_input_sha256(
                row.get("prompt"), row.get("env_class"), row.get("env_extras")
            )

        actual_task_ids = tuple(task_ids)
        if actual_task_ids != self.b0_task_ids:
            raise RuntimeError("Task85 actual batch task IDs/order differ from the frozen B0/B1 manifest")
        if len(input_hashes) != ROWS_PER_BATCH:
            raise RuntimeError("Task85 actual batch contains a duplicate task ID")
        for task_id in self.b0_task_ids:
            if input_hashes[task_id] != self.task_input_sha256[task_id]:
                raise RuntimeError(f"Task85 task input changed from frozen dataset row: {task_id}")

        if version == 1:
            previous = getattr(self, "_b0_attested_hashes", None)
            if previous is None or input_hashes != previous:
                raise RuntimeError("Task85 B1 prompt/environment inputs differ from B0")
        else:
            self._b0_attested_hashes = dict(input_hashes)

        self._attested_versions.append(version)
        return {
            "schema": "task85-fixed-batch-input-attestation-v1",
            "event": "fixed_batch_inputs_verified",
            "policy_version": version,
            "manifest_sha256": self.manifest_sha256,
            "task_ids": list(actual_task_ids),
            "task_input_sha256": input_hashes,
            "all_task_inputs_match_source_dataset": True,
            "b0_b1_inputs_identical": version == 1,
        }
