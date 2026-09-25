from __future__ import annotations

import copy
import importlib
import json
from pathlib import Path
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
RUNNER = importlib.import_module("formal_v23_diversity_h8_screen")
B0_MANIFEST = ROOT / "docs/evidence/formal_v23/screening/batch_000_initial_96/formal_v23_h8_screen_execution_manifest.json"
B1_MANIFEST_DIR = ROOT / "docs/evidence/formal_v23/screening/batch_001_expansion/batch_001_pre_qwen/evidence/manifests"
B1_MANIFEST = B1_MANIFEST_DIR / "formal_v23_h8_batch1_screen_execution_manifest.json"


def test_batch0_frozen_manifest_remains_byte_and_semantically_unchanged() -> None:
    before = RUNNER.file_sha256(B0_MANIFEST)
    manifest = json.loads(B0_MANIFEST.read_text(encoding="utf-8"))
    normalized, audit = RUNNER.normalize_and_validate_frozen_manifest(manifest)
    assert audit["profile"] == "batch_000"
    assert audit["screen_rank_range"] == [1, 96]
    assert audit["rollout_key_count"] == 768
    assert len(normalized["training_screen_tasks"]) == 96
    assert RUNNER.file_sha256(B0_MANIFEST) == before


def test_batch1_frozen_manifest_accepts_only_its_exact_global_rank_key_lattice() -> None:
    before = RUNNER.file_sha256(B1_MANIFEST)
    manifest = json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    normalized, audit = RUNNER.normalize_and_validate_frozen_manifest(manifest)
    assert audit["profile"] == "batch_001"
    assert audit["screen_rank_range"] == [97, 128]
    assert audit["rollout_key_count"] == 256
    assert audit["seed_range"] == [70768, 71023]
    assert [task["screen_rank"] for task in normalized["training_screen_tasks"]] == list(range(97, 129))
    assert RUNNER.effective_seed(97, 1) == 70768
    assert RUNNER.effective_seed(128, 8) == 71023
    assert RUNNER.file_sha256(B1_MANIFEST) == before


def test_batch1_rejects_tampered_status_or_key_without_resampling() -> None:
    original = json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    for mutate in (
        lambda value: value.__setitem__("status", "FORMAL_V23_H8_SCREEN_FROZEN_MODEL_FREE_768_KEYS"),
        lambda value: value["rollout_keys"][0].__setitem__("effective_seed", 70000),
        lambda value: value["screening_tasks"].pop(),
    ):
        candidate = copy.deepcopy(original)
        mutate(candidate)
        with pytest.raises(RuntimeError):
            RUNNER.normalize_and_validate_frozen_manifest(candidate)


def test_batch2_frozen_manifest_requires_external_hash_and_exact_rank_seed_lattice() -> None:
    manifest = json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    manifest["status"] = RUNNER.BATCH2_MANIFEST_STATUS
    manifest["batch_number"] = 2
    manifest["screening_tasks"] = copy.deepcopy(manifest["screening_tasks"])
    for offset, task in enumerate(manifest["screening_tasks"]):
        task["screen_rank"] = 129 + offset
        task["ordered_index"] = 291 + offset
        task["qualified_rank"] = 1 + offset
    manifest["rollout_keys"] = []
    for task in manifest["screening_tasks"]:
        rank = task["screen_rank"]
        for slot in range(1, 9):
            manifest["rollout_keys"].append({
                "canonical_key": f"screen_rank_{rank:03d}_slot_{slot:02d}",
                "screen_rank": rank,
                "rollout_slot": slot,
                "task_id": task["task_id"],
                "ordered_index": task["ordered_index"],
                "qualified_rank": task["qualified_rank"],
                "task_tree_sha256": task["task_tree_sha256"],
                "sif_sha256": task["sif"]["sha256"],
                "sif_bytes": task["sif"]["bytes"],
                "sif_server_path": task["sif"]["path"],
                "effective_seed": RUNNER.effective_seed(rank, slot),
            })
    manifest.pop("canonical_manifest_sha256", None)
    expected_sha = RUNNER.canonical_sha(manifest)
    manifest["canonical_manifest_sha256"] = expected_sha

    with pytest.raises(RuntimeError, match="independently committed"):
        RUNNER.normalize_and_validate_frozen_manifest(manifest)
    normalized, audit = RUNNER.normalize_and_validate_frozen_manifest(manifest, expected_sha)
    assert audit["profile"] == "batch_002"
    assert audit["screen_rank_range"] == [129, 160]
    assert audit["seed_range"] == [71024, 71279]
    assert audit["rollout_key_count"] == 256
    assert len(normalized["training_screen_tasks"]) == 32

    invalid = copy.deepcopy(manifest)
    invalid["screening_tasks"][0]["ordered_index"] = 290
    invalid_body = dict(invalid)
    invalid_body.pop("canonical_manifest_sha256")
    invalid["canonical_manifest_sha256"] = RUNNER.canonical_sha(invalid_body)
    with pytest.raises(RuntimeError, match="after index 290"):
        RUNNER.normalize_and_validate_frozen_manifest(invalid, invalid["canonical_manifest_sha256"])


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")), encoding="utf-8")


def _make_batch2_source_preflight_fixture(tmp_path: Path):
    tasks = []
    source_records = []
    type_records = []
    qualification_records = []
    runtime = {
        "runtime_version": "runtime-r2-test",
        "runtime_manifest_sha256": "a" * 64,
        "relay_version": "relay-r2-test",
        "relay_manifest_sha256": "b" * 64,
    }
    implementation_sha = "c" * 64
    candidate_sha = RUNNER.BATCH1_CANDIDATE_STREAM_SHA256
    for offset in range(32):
        rank = 129 + offset
        ordered_index = 291 + offset
        task_id = f"task_batch2_{offset:02d}"
        task_root = tmp_path / "sources" / task_id
        files = {
            "environment/container.def": "Bootstrap: local\n",
            "environment/task.json": json.dumps({"task": offset}),
            "environment/test_initial_state.py": "pass\n",
            "instruction.md": f"Instruction {offset}\n",
            "task.toml": f"[verifier]\ntimeout_sec = 300\n",
            "solution/solve.sh": "#!/bin/sh\ntrue\n",
            "tests/test.sh": "#!/bin/sh\ntrue\n",
            "tests/test_final_state.py": "assert True\n",
        }
        for relative, content in files.items():
            target = task_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
        metadata = {
            "instruction.md": RUNNER.file_sha256(task_root / "instruction.md"),
            "task.json": RUNNER.file_sha256(task_root / "environment/task.json"),
            "task.toml": RUNNER.file_sha256(task_root / "task.toml"),
        }
        sif_path = tmp_path / "sifs" / f"{task_id}.sif"
        sif_path.parent.mkdir(parents=True, exist_ok=True)
        sif_path.write_bytes(f"synthetic-sif-{offset}".encode())
        sif = {"path": str(sif_path), "bytes": sif_path.stat().st_size,
               "sha256": RUNNER.file_sha256(sif_path)}
        tree_sha = RUNNER.tree_sha256(task_root)
        family = "DATA_PROCESSING"
        type_record = {
            "screen_rank": rank,
            "ordered_index": ordered_index,
            "task_id": task_id,
            "source_relative_path": task_id,
            "task_tree_sha256": tree_sha,
            "primary_family": family,
            "matched_features": ["data"],
            "metadata_sha256": metadata["instruction.md"],
            "metadata_file_sha256": metadata,
            "outcome_independent": True,
        }
        type_hash = RUNNER.canonical_sha(type_record)
        qualification_row_sha = f"{offset + 1:064x}"
        tasks.append({
            "screen_rank": rank,
            "boundary_role": "training_screen",
            "target_model_screening_allowed": True,
            "ordered_index": ordered_index,
            "qualified_rank": offset + 1,
            "task_id": task_id,
            "source_relative_task_path": task_id,
            "task_tree_sha256": tree_sha,
            "primary_family": family,
            "type_record_sha256": type_hash,
            "sif": sif,
        })
        type_records.append(type_record)
        source_records.append({
            "screen_rank": rank,
            "qualified_rank": offset + 1,
            "ordered_index": ordered_index,
            "task_id": task_id,
            "source_relative_path": task_id,
            "canonical_source_path": str(task_root),
            "staged_source_path": str(task_root),
            "task_tree_sha256": tree_sha,
            "metadata_file_sha256": metadata,
            "sif": sif,
            "qualification_status": "RUNTIME_QUALIFIED",
            "qualification_row_sha256": qualification_row_sha,
            "runtime_version": runtime["runtime_version"],
            "runtime_manifest_sha256": runtime["runtime_manifest_sha256"],
            "relay_version": runtime["relay_version"],
            "relay_manifest_sha256": runtime["relay_manifest_sha256"],
            "timeout_contract": {"declared_verifier_timeout_sec": 300.0},
        })
        qualification_records.append({
            "qualified_rank": offset + 1,
            "screen_rank": rank,
            "ordered_index": ordered_index,
            "task_id": task_id,
            "task_tree_sha256": tree_sha,
            "qualification_row_sha256": qualification_row_sha,
            "qualification_status": "RUNTIME_QUALIFIED",
            "attempt_count": 2 if offset == 0 else 1,
            "sif": sif,
        })

    zero_counters = {
        "model_calls": 0, "target_model_reward_rollouts": 0,
        "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0, "blind_evaluation_trajectories": 0,
    }
    qualification = {
        "schema_version": RUNNER.BATCH2_QUALIFICATION_MANIFEST_SCHEMA,
        "status": RUNNER.BATCH2_QUALIFICATION_MANIFEST_STATUS,
        "candidate_stream_sha256": candidate_sha,
        "implementation_identity_sha256": implementation_sha,
        "runtime_identity": runtime,
        "records": qualification_records,
        "counters": zero_counters,
    }
    typed = {
        "schema_version": RUNNER.BATCH2_TYPE_MANIFEST_SCHEMA,
        "status": RUNNER.BATCH2_TYPE_MANIFEST_STATUS,
        "candidate_stream_sha256": candidate_sha,
        "implementation_identity_sha256": implementation_sha,
        "records": type_records,
        "model_calls_before_freeze": 0,
        "reward_observations_before_freeze": 0,
    }
    typed["canonical_manifest_sha256"] = RUNNER.canonical_sha(typed)
    qualification_path = tmp_path / "qualification.json"
    type_path = tmp_path / "types.json"
    source_path = tmp_path / "sources.json"
    _write_json(qualification_path, qualification)
    _write_json(type_path, typed)
    source_payload = {
        "schema_version": RUNNER.BATCH2_SOURCE_RESOLUTION_SCHEMA,
        "status": RUNNER.BATCH2_SOURCE_RESOLUTION_STATUS,
        "candidate_stream_sha256": candidate_sha,
        "implementation_identity_sha256": implementation_sha,
        "runtime_identity": runtime,
        "type_manifest_sha256": RUNNER.file_sha256(type_path),
        "records": source_records,
        "counters": zero_counters,
    }
    _write_json(source_path, source_payload)
    rollout_keys = []
    for task in tasks:
        for slot in range(1, 9):
            rank = task["screen_rank"]
            rollout_keys.append({
                "canonical_key": f"screen_rank_{rank:03d}_slot_{slot:02d}",
                "screen_rank": rank,
                "rollout_slot": slot,
                "task_id": task["task_id"],
                "ordered_index": task["ordered_index"],
                "qualified_rank": task["qualified_rank"],
                "task_tree_sha256": task["task_tree_sha256"],
                "sif_sha256": task["sif"]["sha256"],
                "sif_bytes": task["sif"]["bytes"],
                "sif_server_path": task["sif"]["path"],
                "effective_seed": RUNNER.effective_seed(rank, slot),
            })
    manifest = {
        "schema_version": RUNNER.FROZEN_MANIFEST_SCHEMA,
        "status": RUNNER.BATCH2_MANIFEST_STATUS,
        "batch_number": 2,
        "formal_horizon": "H8",
        "rollouts_per_task": 8,
        "seed_formula": "70000 + (screen_rank - 1) * 8 + (rollout_slot - 1)",
        "candidate_stream_sha256": candidate_sha,
        "implementation_identity_sha256": implementation_sha,
        "runtime_identity": runtime,
        "type_manifest_sha256": RUNNER.file_sha256(type_path),
        "qualification_manifest_sha256": RUNNER.file_sha256(qualification_path),
        "source_resolution_manifest_sha256": RUNNER.file_sha256(source_path),
        "screening_tasks": tasks,
        "rollout_keys": rollout_keys,
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "blind_evaluation_trajectories": 0,
    }
    manifest["canonical_manifest_sha256"] = RUNNER.canonical_sha(manifest)
    return manifest, source_path, type_path, qualification_path


def test_batch2_source_preflight_cross_checks_all_frozen_inputs(tmp_path: Path) -> None:
    manifest, source_path, type_path, qualification_path = _make_batch2_source_preflight_fixture(tmp_path)
    normalized, _ = RUNNER.normalize_and_validate_frozen_manifest(
        manifest, manifest["canonical_manifest_sha256"]
    )
    resolved = RUNNER.load_source_resolution_manifest(
        source_path, normalized, type_path, qualification_path
    )
    assert set(resolved) == set(range(129, 161))
    assert resolved[129]["task_id"] == "task_batch2_00"

    payload = json.loads(source_path.read_text(encoding="utf-8"))
    payload["records"][0]["ordered_index"] += 1
    _write_json(source_path, payload)
    with pytest.raises(RuntimeError, match="raw SHA256"):
        RUNNER.load_source_resolution_manifest(source_path, normalized, type_path, qualification_path)


def test_batch1_source_preflight_requires_frozen_type_and_qualification_manifests(tmp_path: Path) -> None:
    manifest, _ = RUNNER.normalize_and_validate_frozen_manifest(
        json.loads(B1_MANIFEST.read_text(encoding="utf-8"))
    )
    source_path = B1_MANIFEST_DIR / "formal_v23_h8_batch1_source_resolution_manifest.json"
    with pytest.raises(RuntimeError, match="candidate-type manifest"):
        RUNNER.load_source_resolution_manifest(source_path, manifest)


def test_seed_formula_preserves_batch0_and_global_batch1_ranges() -> None:
    assert RUNNER.effective_seed(1, 1) == 70000
    assert RUNNER.effective_seed(96, 8) == 70767
    assert RUNNER.effective_seed(97, 1) == 70768
    assert RUNNER.effective_seed(128, 8) == 71023
    assert RUNNER.effective_seed(256, 8) == 72047
    with pytest.raises(ValueError):
        RUNNER.effective_seed(257, 1)


def test_failed_noncanonical_key_requires_one_exact_retry_authorization() -> None:
    key = (99, 1)
    task = {"task_id": "task_000000_f624c286"}
    failure = {
        "event": "screening_request_or_lifecycle_failure",
        "status": "BLOCKED_ENDLESS_INTEGRITY",
        "screen_rank": 99,
        "rollout_slot": 1,
        "effective_seed": 70784,
        "task_id": task["task_id"],
    }
    rows: dict[tuple[int, int], dict] = {}
    with pytest.raises(RuntimeError, match="no unique explicit retry authorization"):
        RUNNER.retry_authorization_for_failed_key(
            key=key,
            task=task,
            events=[failure],
            canonical_rows=rows,
        )

    authorization = {
        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR",
        "status": "AUTHORIZED",
        "screen_rank": 99,
        "rollout_slot": 1,
        "task_id": task["task_id"],
        "effective_seed": 70784,
        "original_failure_event_sha256": RUNNER.canonical_sha(failure),
        "repair_commit": "0123456789abcdef",
        "repaired_adapter_sha256": "a" * 64,
        "prior_valid_canonical_outcome_exists": False,
        "retry_count": 1,
        "adaptive_resampling": False,
    }
    events = [failure, authorization]
    assert RUNNER.retry_authorization_for_failed_key(
        key=key,
        task=task,
        events=events,
        canonical_rows=rows,
    ) == authorization

    retry_started = {
        "event": "EXACT_INFRA_RETRY_ATTEMPT_STARTED",
        "screen_rank": 99,
        "rollout_slot": 1,
    }
    with pytest.raises(RuntimeError, match="already started"):
        RUNNER.retry_authorization_for_failed_key(
            key=key,
            task=task,
            events=[*events, retry_started],
            canonical_rows=rows,
        )

    assert RUNNER.retry_authorization_for_failed_key(
        key=key,
        task=task,
        events=[*events, retry_started],
        canonical_rows={key: {"valid_outcome": True}},
    ) == authorization


def test_retry_authorization_rejects_wrong_failure_hash_and_retry_replay() -> None:
    key = (99, 1)
    task = {"task_id": "task_000000_f624c286"}
    failure = {
        "event": "screening_request_or_lifecycle_failure",
        "status": "BLOCKED_ENDLESS_INTEGRITY",
        "screen_rank": 99,
        "rollout_slot": 1,
        "effective_seed": 70784,
        "task_id": task["task_id"],
    }
    authorization = {
        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR",
        "status": "AUTHORIZED",
        "screen_rank": 99,
        "rollout_slot": 1,
        "task_id": task["task_id"],
        "effective_seed": 70784,
        "original_failure_event_sha256": "0" * 64,
        "repair_commit": "0123456789abcdef",
        "repaired_adapter_sha256": "a" * 64,
        "prior_valid_canonical_outcome_exists": False,
        "retry_count": 1,
        "adaptive_resampling": False,
    }
    with pytest.raises(RuntimeError, match="malformed lifecycle retry authorization"):
        RUNNER.retry_authorization_for_failed_key(
            key=key,
            task=task,
            events=[failure, authorization],
            canonical_rows={},
        )

    repeated_failure = {**failure, "status": "FORMAL_SCREEN_INFRA_BLOCKED"}
    with pytest.raises(RuntimeError, match="multiple lifecycle failures"):
        RUNNER.retry_authorization_for_failed_key(
            key=key,
            task=task,
            events=[failure, {**authorization, "original_failure_event_sha256": RUNNER.canonical_sha(failure)}, repeated_failure],
            canonical_rows={},
        )


def test_screening_counters_count_retry_once_and_keep_failure_provenance() -> None:
    rows = {(rank, slot): {} for rank in range(1, 3) for slot in range(1, 9)}
    failure = {
        "event": "screening_request_or_lifecycle_failure",
        "status": "BLOCKED_ENDLESS_INTEGRITY",
        "screen_rank": 99,
        "rollout_slot": 1,
    }
    authorization = {
        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR",
        "screen_rank": 99,
        "rollout_slot": 1,
    }
    started = {
        "event": "EXACT_INFRA_RETRY_ATTEMPT_STARTED",
        "screen_rank": 99,
        "rollout_slot": 1,
    }
    base = RUNNER.screening_counters(rows, [failure])
    assert base == {
        "canonical_valid_outcomes": 16,
        "target_model_call_attempts": 17,
        "infrastructure_failed_attempts": 1,
        "infrastructure_retries": 0,
    }
    assert RUNNER.screening_counters(rows, [failure, authorization])["infrastructure_retries"] == 0
    started_counts = RUNNER.screening_counters(rows, [failure, authorization, started])
    assert started_counts["target_model_call_attempts"] == 18
    assert started_counts["infrastructure_retries"] == 1
    recovered_rows = {**rows, (99, 1): {}}
    recovered = RUNNER.screening_counters(recovered_rows, [failure, authorization, started])
    assert recovered["target_model_call_attempts"] == 18
    assert recovered["infrastructure_retries"] == 1


def test_legacy_rank4_authorization_cannot_replay_without_canonical_outcome() -> None:
    task = {"task_id": "task_legacy_rank4"}
    failure = {
        "event": "screening_request_or_lifecycle_failure",
        "status": "BLOCKED_ENDLESS_INTEGRITY",
        "screen_rank": 4,
        "rollout_slot": 1,
        "effective_seed": RUNNER.effective_seed(4, 1),
        "task_id": task["task_id"],
    }
    authorization = {
        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_STDIO_REPAIR",
        "screen_rank": 4,
        "rollout_slot": 1,
        "task_id": task["task_id"],
        "effective_seed": RUNNER.effective_seed(4, 1),
        "retry_count": 1,
        "prior_valid_canonical_outcome_exists": False,
        "adaptive_resampling": False,
        "original_failed_attempt_identity": {
            "screen_rank": 4,
            "rollout_slot": 1,
            "task_id": task["task_id"],
            "effective_seed": RUNNER.effective_seed(4, 1),
        },
    }
    with pytest.raises(RuntimeError, match="no durable attempt-start evidence"):
        RUNNER.retry_authorization_for_failed_key(
            key=(4, 1),
            task=task,
            events=[failure, authorization],
            canonical_rows={},
        )


def test_lifecycle_retry_authorization_must_match_loaded_commit_and_adapter(
    tmp_path, monkeypatch
) -> None:
    repo_root = tmp_path / "verified-runtime"
    adapter = repo_root / "src" / "terminal_rlsd" / "termigen_env.py"
    adapter.parent.mkdir(parents=True)
    adapter.write_text("committed adapter bytes\n", encoding="utf-8")
    commit = "a" * 40
    monkeypatch.setenv("FORMAL_V23_REPAIR_COMMIT", commit)
    authorization = {
        "event": "APPROVED_EXACT_INFRA_RETRY_AFTER_LIFECYCLE_REPAIR",
        "repair_commit": commit,
        "repaired_adapter_sha256": RUNNER.file_sha256(adapter),
    }

    RUNNER.validate_retry_repair_identity(authorization, repo_root=repo_root)

    with pytest.raises(RuntimeError, match="verified repair commit"):
        RUNNER.validate_retry_repair_identity(
            {**authorization, "repair_commit": "b" * 40},
            repo_root=repo_root,
        )

    adapter.write_text("modified adapter bytes\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="loaded code"):
        RUNNER.validate_retry_repair_identity(authorization, repo_root=repo_root)
