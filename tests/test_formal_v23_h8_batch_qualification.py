from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))
QUAL = importlib.import_module("formal_v23_h8_batch_qualification")
POOL = importlib.import_module("formal_v23_clean_pool_qualification")
STAGING = importlib.import_module("stage_endless_task_pool")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_source(root: Path, task_id: str, instruction: str = "Archive a file with tar.") -> Path:
    task = root / task_id
    files = {
        "environment/container.def": "Bootstrap: scratch\n",
        "environment/task.json": "{}\n",
        "environment/test_initial_state.py": "print('ok')\n",
        "environment/Dockerfile": "FROM scratch\n",
        "instruction.md": instruction + "\n",
        "task.toml": "[verifier]\ntimeout_sec = 300\n",
        "solution/solve.sh": "#!/bin/sh\nexit 0\n",
        "tests/test.sh": "#!/bin/sh\nexit 0\n",
        "tests/test_final_state.py": "print('ok')\n",
    }
    for relative, content in files.items():
        path = task / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return task


def test_candidate_stream_is_ordered_and_respects_frozen_exclusions() -> None:
    universe = {
        "status": "FROZEN_MODEL_FREE_ORDER",
        "dataset_revision": QUAL.DATASET_REVISION,
        "remaining_task_count": 258,
        "tasks": [
            {"ordered_index": i, "task_id": f"task-{i}", "source_relative_path": f"task-{i}", "task_tree_sha256": f"tree-{i}"}
            for i in range(1, 259)
        ],
    }
    ledger = {
        "schema_version": "formal_v22_clean_pool_provenance_contamination_ledger_v1",
        "status": "MODEL_FREE_PROVISIONAL_LEDGER_SUPERVISOR_REVIEW_REQUIRED",
        "tasks": [
            {
                "task_id": f"task-{i}",
                "source": {"ordered_index": i, "source_relative_path": f"task-{i}", "task_tree_sha256": f"tree-{i}"},
                "eligibility": {"eligible_for_new_train": i == 257, "reasons": [] if i == 257 else ["historical_exposure"]},
                "exposure_flags": {"historical_dev_exposure": i == 258},
            }
            for i in range(1, 259)
        ],
    }
    payload = QUAL.candidate_stream_payload(universe, ledger, "universe-sha", "ledger-sha")
    QUAL.validate_candidate_stream(payload)
    assert [row["ordered_index"] for row in payload["tasks"]] == [257, 258]
    assert [row["task_id"] for row in payload["tasks"] if row["eligible_for_batch1_qualification"]] == ["task-257"]
    assert payload["eligible_candidate_count"] == 1
    assert payload["model_calls"] == 0


def test_candidate_stream_rejects_universe_ledger_identity_mismatch() -> None:
    universe = {
        "status": "FROZEN_MODEL_FREE_ORDER", "dataset_revision": QUAL.DATASET_REVISION,
        "remaining_task_count": 1,
        "tasks": [{"ordered_index": 1, "task_id": "task-a", "source_relative_path": "task-a", "task_tree_sha256": "tree-a"}],
    }
    ledger = {
        "schema_version": "formal_v22_clean_pool_provenance_contamination_ledger_v1",
        "status": "MODEL_FREE_PROVISIONAL_LEDGER_SUPERVISOR_REVIEW_REQUIRED",
        "tasks": [{
            "task_id": "task-b", "source": {"ordered_index": 1, "source_relative_path": "task-b", "task_tree_sha256": "tree-b"},
            "eligibility": {"eligible_for_new_train": True, "reasons": []}, "exposure_flags": {},
        }],
    }
    try:
        QUAL.candidate_stream_payload(universe, ledger, "u", "c")
    except RuntimeError as exc:
        assert "identity mismatch" in str(exc)
    else:
        raise AssertionError("identity mismatch was not rejected")


def test_freeze_emits_exact_global_ranks_seeds_and_hash_links(tmp_path: Path) -> None:
    for batch_number, start_after, first_rank in ((1, 256, 97), (2, 290, 129)):
        batch_root = tmp_path / f"batch{batch_number}"
        source_root = batch_root / "source"
        staged_root = batch_root / "staged"
        rows = []
        ordered = {}
        staged = {}
        sources = {}
        base_sif = batch_root / "base.sif"
        base_sif.parent.mkdir(parents=True, exist_ok=True)
        base_sif.write_bytes(b"frozen base image for unit test")
        base_hash = sha(base_sif)
        for offset in range(QUAL.QUALIFIED_COUNT):
            idx = start_after + 1 + offset
            task_id = f"task_{idx:08d}"
            source = make_source(source_root, task_id)
            tree = POOL.tree_sha256(source)
            sif = batch_root / "sif" / f"{task_id}.sif"
            sif.parent.mkdir(parents=True, exist_ok=True)
            sif.write_bytes(f"sif-{idx}".encode())
            ordered[idx] = {
                "ordered_index": idx, "task_id": task_id,
                "source_relative_path": task_id, "task_tree_sha256": tree,
            }
            sources[idx] = source
            stage_path = staged_root / task_id
            QUAL.stage_verified_source(ordered[idx], source, stage_path, base_sif, base_hash)
            staged[idx] = stage_path
            rows.append({
                "ordered_index": idx, "task_id": task_id, "status": "RUNTIME_QUALIFIED",
                "gate_pass": True, "attempt_count": 1, "source_task_tree_sha256": tree,
                "canonical_source_path": str(source), "runtime_version": "runtime-r2",
                "runtime_manifest_sha256": QUAL.EXPECTED_RUNTIME_SHA256,
                "relay_version": "relay-r2", "relay_manifest_sha256": QUAL.EXPECTED_RELAY_SHA256,
                "timeout_contract": {"declared_verifier_timeout_sec": 300, "effective_verifier_timeout_sec": 300},
                "pristine_verifier": {"reward": 0.0}, "reference_solution": {"status": "PASS"},
                "final_verifier": {"reward": 1.0}, "r2_runtime_output_scan": {"status": "PASS"},
                "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0,
                "critic_calls": 0, "teacher_forwards": 0, "formal_evaluation_trajectories": 0,
                "sif": {"path": str(sif), "bytes": sif.stat().st_size, "sha256": sha(sif)},
            })
        code_identity = {"canonical_sha256": f"test-implementation-{batch_number}"}
        summary = QUAL.seal_batch_manifests(
            batch_root, rows, ordered, staged, sources, base_sif, "stream-sha", code_identity,
            expected_base_sif_sha256=base_hash, batch_number=batch_number,
            start_after_index=start_after, first_screen_rank=first_rank,
        )
        manifests = batch_root / "evidence" / "manifests"
        qualification = json.loads((manifests / f"formal_v23_h8_batch{batch_number}_qualification_manifest.json").read_text())
        typed = json.loads((manifests / f"formal_v23_h8_batch{batch_number}_candidate_type_manifest.json").read_text())
        source_resolution = json.loads((manifests / f"formal_v23_h8_batch{batch_number}_source_resolution_manifest.json").read_text())
        screen = json.loads((manifests / f"formal_v23_h8_batch{batch_number}_screen_execution_manifest.json").read_text())
        expected_ranks = list(range(first_rank, first_rank + QUAL.QUALIFIED_COUNT))
        assert len(qualification["records"]) == 32
        assert [row["screen_rank"] for row in screen["screening_tasks"]] == expected_ranks
        assert len(screen["rollout_keys"]) == 256
        assert screen["rollout_keys"][0]["effective_seed"] == QUAL.effective_seed(first_rank, 1)
        assert screen["rollout_keys"][-1]["effective_seed"] == QUAL.effective_seed(expected_ranks[-1], 8)
        assert all(row["screen_rank"] in expected_ranks for row in source_resolution["records"])
        assert all(row["outcome_independent"] for row in typed["records"])
        assert screen["model_calls"] == 0
        assert screen["optimizer_updates"] == 0
        assert screen["critic_calls"] == 0
        assert screen["batch_number"] == batch_number
        assert summary["screen_rank_range"] == [expected_ranks[0], expected_ranks[-1]]
        assert summary["seed_range"] == [
            QUAL.effective_seed(first_rank, 1), QUAL.effective_seed(expected_ranks[-1], 8)
        ]


def test_batch2_candidate_filter_skips_all_indices_through_290() -> None:
    rows = [
        {"ordered_index": index, "eligible_for_batch1_qualification": True}
        for index in (289, 290, 291, 292)
    ]
    assert [row["ordered_index"] for row in QUAL.eligible_candidates_after(rows, 290)] == [291, 292]
    QUAL.validate_batch_parameters(batch_number=2, start_after_index=290, first_screen_rank=129)


def test_staging_projection_preserves_mapped_bytes_and_provenance(tmp_path: Path) -> None:
    source = make_source(tmp_path / "source", "task_fixture")
    item = {
        "task_id": "task_fixture",
        "task_tree_sha256": POOL.tree_sha256(source),
    }
    base_sif = tmp_path / "base.sif"
    base_sif.write_bytes(b"fixture base image")
    destination = tmp_path / "staged" / "task_fixture"

    provenance = QUAL.stage_verified_source(
        item, source, destination, base_sif, sha(base_sif)
    )

    assert (destination / "container.def").read_bytes() == (
        source / "environment/container.def"
    ).read_bytes()
    assert (destination / "task.json").read_bytes() == (
        source / "environment/task.json"
    ).read_bytes()
    assert (destination / "test_initial_state.py").read_bytes() == (
        source / "environment/test_initial_state.py"
    ).read_bytes()
    assert (destination / "test_final_state.py").read_bytes() == (
        source / "tests/test_final_state.py"
    ).read_bytes()
    assert provenance["verifier_bytes_unchanged"] is True
    assert (destination / "ubuntu_22.04.sif").resolve() == base_sif.resolve()


def test_staging_projection_fails_closed_on_mutated_verifier(tmp_path: Path) -> None:
    source = make_source(tmp_path / "source", "task_fixture")
    item = {"task_id": "task_fixture", "task_tree_sha256": POOL.tree_sha256(source)}
    base_sif = tmp_path / "base.sif"
    base_sif.write_bytes(b"fixture base image")
    destination = tmp_path / "staged" / "task_fixture"
    QUAL.stage_verified_source(item, source, destination, base_sif, sha(base_sif))
    (destination / "tests/test_final_state.py").write_text("tampered\n", encoding="utf-8")

    try:
        QUAL.verify_staged_projection(item, source, destination, base_sif, sha(base_sif))
    except RuntimeError as exc:
        assert "staged bytes differ" in str(exc)
    else:
        raise AssertionError("mutated verifier was not rejected")


def test_build_failures_are_classified_conservatively() -> None:
    assert QUAL.classify_build_failure_text(
        "apt-get: Temporary failure resolving 'archive.ubuntu.com'"
    ) == "EXTERNAL_INFRASTRUCTURE_FAILURE"
    assert QUAL.classify_build_failure_text(
        "FATAL: unable to open file container.def: No such file or directory"
    ) == "RUNNER_STAGING_CONTRACT_FAILURE"
    assert QUAL.classify_build_failure_text(
        "Apptainer: Invalid definition file while parsing definition file"
    ) == "TASK_SPECIFIC_CONTAINER_DEFINITION_FAILURE"
    assert QUAL.classify_build_failure_text(
        "unexpected runtime failure without a recognized signature"
    ) == "UNCLASSIFIED_BUILD_FAILURE"
