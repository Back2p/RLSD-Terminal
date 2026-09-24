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
