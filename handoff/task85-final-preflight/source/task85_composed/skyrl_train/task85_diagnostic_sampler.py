"""Fixed two-batch task sampler for the opt-in Task85 diagnostic only.

This module is intentionally independent of model, Ray, and GPU runtime code.
It indexes the existing PromptDataset by the frozen task IDs and yields those
four records twice, in the same order. It never creates or reuses rollouts.
"""

from __future__ import annotations

import hashlib
import json
import os
import uuid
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
        self._manifest_slots = {
            version: [
                {
                    **slot,
                    "task_id": task["task_id"],
                    "task_order": int(task["task_order"]),
                }
                for task in batches[batch_name]["tasks"]
                for slot in task["slots"]
            ]
            for version, batch_name in ((0, "B0"), (1, "B1"))
        }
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
        self._prepared_runtime_roots: dict[int, dict[str, str]] = {}
        self._runtime_rollout_uuids: dict[int, list[str]] = {}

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

    def prepare_generator_runtime_roots(
        self,
        generator_input: dict[str, Any],
        policy_version: int,
        diagnostics_dir: str | Path,
    ) -> dict[str, Any]:
        """Bind fresh per-batch runtime directories without changing sampling seeds.

        ``extra_info.runtime_root`` is an operational output location consumed by
        the Task83 pilot generator. B0 and B1 need disjoint paths because the
        frozen prompt rows intentionally repeat. The frozen input hash is
        attested before this operational field is added. No task ID, seed,
        schedule_update, prompt, or sampling parameter is changed.
        """
        version = int(policy_version)
        if version not in (0, 1) or not self._attested_versions or self._attested_versions[-1] != version:
            raise RuntimeError("Task85 runtime roots require the immediately attested B0/B1 input batch")
        if version in self._prepared_runtime_roots:
            raise RuntimeError(f"Task85 runtime roots for policy version {version} were already prepared")
        env_extras = generator_input.get("env_extras")
        if not isinstance(env_extras, Sequence) or isinstance(env_extras, (str, bytes)) or len(env_extras) != 16:
            raise RuntimeError("Task85 runtime-root preparation requires exactly 16 rollout env_extras")

        # _prepare_generator_input initially repeats each source extra by
        # reference. Copy each row before adding run-local paths.
        import copy

        copied_extras = copy.deepcopy(list(env_extras))
        expected_task_rows = [
            slot["task_id"] for slot in self._manifest_slots[version]
        ]
        runtime_root = Path(diagnostics_dir).resolve() / "task85_rollouts" / f"policy_version_{version}"
        roots_by_slot: dict[str, str] = {}
        task_sample_counts: dict[str, int] = defaultdict(int)
        for row_index, (env_extra, expected_task_id, slot) in enumerate(
            zip(copied_extras, expected_task_rows, self._manifest_slots[version])
        ):
            if not isinstance(env_extra, Mapping):
                raise RuntimeError(f"Task85 rollout env_extra {row_index} is not a mapping")
            env_extra = dict(env_extra)
            copied_extras[row_index] = env_extra
            task_id = task_id_from_env_extra(env_extra)
            if task_id != expected_task_id:
                raise RuntimeError("Task85 generator-input task order differs from frozen rollout slots")
            extra_info = env_extra.get("extra_info")
            if not isinstance(extra_info, Mapping):
                raise RuntimeError("Task85 rollout env_extra is missing extra_info")
            extra_info = dict(extra_info)
            env_extra["extra_info"] = extra_info
            sample_index = task_sample_counts.get(task_id, 0)
            task_sample_counts[task_id] = sample_index + 1
            slot_number = int(str(slot["slot_id"]).rsplit("R", 1)[1]) - 1
            if sample_index != slot_number:
                raise RuntimeError("Task85 generator sample order differs from frozen manifest slot order")
            task_root = runtime_root / task_id
            sample_root = task_root / f"sample_{sample_index + 1:02d}"
            if task_root.exists() or sample_root.exists():
                raise FileExistsError(f"Task85 refuses to reuse a B0/B1 runtime path: {sample_root}")
            extra_info["runtime_root"] = str(task_root)
            roots_by_slot[str(slot["rollout_uid"])] = str(sample_root)

        if task_sample_counts != {task_id: 4 for task_id in self.b0_task_ids}:
            raise RuntimeError("Task85 generator inputs must contain four slots for each frozen task")
        generator_input["env_extras"] = copied_extras
        self._prepared_runtime_roots[version] = roots_by_slot
        return {
            "schema": "task85-runtime-root-binding-v1",
            "event": "fresh_rollout_runtime_roots_bound",
            "policy_version": version,
            "manifest_sha256": self.manifest_sha256,
            "roots_by_manifest_slot_uid": roots_by_slot,
            "sampling_seed_inputs_changed": False,
            "prompt_or_task_inputs_changed": False,
        }

    def attest_runtime_rollouts(
        self,
        turn_metadata: Sequence[Mapping[str, Any]],
        policy_version: int,
    ) -> dict[str, Any]:
        """Bind frozen slot labels one-to-one to generator-created UUIDs.

        Manifest ``rollout_uid`` values identify planned slots; they are not
        substituted for the UUIDs generated by the real Task83 rollout code.
        The association is established by verified task order and per-task
        sample_index after ``asyncio.gather`` returns rows in input order.
        """
        version = int(policy_version)
        expected_next_version = len(self._runtime_rollout_uuids)
        if version != expected_next_version or version not in (0, 1):
            raise RuntimeError(
                f"Task85 expected runtime rollout binding for policy version {expected_next_version}, got {version}"
            )
        if version not in self._prepared_runtime_roots:
            raise RuntimeError("Task85 runtime rollout UUIDs cannot be bound before fresh roots are prepared")
        if not isinstance(turn_metadata, Sequence) or len(turn_metadata) != 16:
            raise RuntimeError("Task85 requires exactly 16 completed generator rows for each B0/B1 batch")
        slots = self._manifest_slots[version]
        if len(slots) != 16:
            raise RuntimeError("Task85 manifest batch does not contain 16 frozen rollout slots")

        previous_uuids = {
            rollout_uuid for values in self._runtime_rollout_uuids.values() for rollout_uuid in values
        }
        batch_uuids: list[str] = []
        mapping_rows: list[dict[str, Any]] = []
        sample_counts: dict[str, int] = defaultdict(int)
        for row_index, (row, slot) in enumerate(zip(turn_metadata, slots)):
            if not isinstance(row, Mapping):
                raise RuntimeError(f"Task85 completed generator row {row_index} is not a mapping")
            task_id = str(row.get("task_id") or "")
            expected_task_id = str(slot["task_id"])
            if task_id != expected_task_id:
                raise RuntimeError("Task85 generated rollout task/order differs from frozen manifest slots")
            sample_index = sample_counts.get(task_id, 0)
            sample_counts[task_id] = sample_index + 1
            expected_sample_index = int(str(slot["slot_id"]).rsplit("R", 1)[1]) - 1
            if int(row.get("sample_index", -1)) != expected_sample_index or sample_index != expected_sample_index:
                raise RuntimeError("Task85 generated rollout sample_index differs from its frozen slot")
            if int(row.get("seed", -1)) != int(slot["seed"]):
                raise RuntimeError("Task85 generated rollout seed differs from its frozen slot")
            raw_uuid = str(row.get("rollout_id") or "")
            try:
                normalized_uuid = uuid.UUID(hex=raw_uuid).hex
            except (ValueError, AttributeError) as exc:
                raise RuntimeError("Task85 generator rollout_id is not a UUID hex value") from exc
            if normalized_uuid != raw_uuid.lower():
                raise RuntimeError("Task85 generator rollout_id is not in the expected canonical UUID-hex form")
            if normalized_uuid in previous_uuids or normalized_uuid in batch_uuids:
                raise RuntimeError("Task85 B0/B1 generated rollout UUIDs must be globally fresh and unique")
            batch_uuids.append(normalized_uuid)
            slot_uid = str(slot["rollout_uid"])
            mapping_rows.append(
                {
                    "slot_id": str(slot["slot_id"]),
                    "manifest_slot_uid": slot_uid,
                    "runtime_rollout_uuid": normalized_uuid,
                    "task_id": task_id,
                    "task_order": int(slot["task_order"]),
                    "slot_order": int(slot["rollout_order"]),
                    "sample_index": expected_sample_index,
                    "seed": int(slot["seed"]),
                    "policy_version": version,
                    "runtime_root": self._prepared_runtime_roots[version][slot_uid],
                }
            )
        if sample_counts != {task_id: 4 for task_id in self.b0_task_ids}:
            raise RuntimeError("Task85 generated batch must contain four fresh UUIDs per frozen task")
        self._runtime_rollout_uuids[version] = batch_uuids
        return {
            "schema": "task85-slot-runtime-uuid-binding-v1",
            "event": "frozen_slot_bound_to_runtime_rollout_uuid",
            "policy_version": version,
            "manifest_sha256": self.manifest_sha256,
            "mapping_count": len(mapping_rows),
            "manifest_slot_uids_are_runtime_uuids": False,
            "rollout_uid_mapping": mapping_rows,
            "runtime_uuid_batch_disjoint_from_prior_batches": True,
        }
