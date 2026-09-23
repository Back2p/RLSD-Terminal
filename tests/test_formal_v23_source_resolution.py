from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


PREFLIGHT = load_module(
    ROOT / "scripts" / "formal_v23_source_resolution_preflight.py",
    "formal_v23_source_resolution_preflight_test",
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_task(root: Path, task_id: str) -> Path:
    task = root / task_id
    for relative, content in {
        "environment/container.def": "Bootstrap: scratch\n",
        "environment/task.json": "{}\n",
        "environment/test_initial_state.py": "print('ok')\n",
        "instruction.md": "Do the task.\n",
        "task.toml": "[verifier]\ntimeout_sec = 300\n",
        "solution/solve.sh": "#!/bin/sh\n",
        "tests/test.sh": "#!/bin/sh\n",
        "tests/test_final_state.py": "print('ok')\n",
    }.items():
        path = task / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return task


def test_preflight_builds_96_task_source_manifest(tmp_path: Path, monkeypatch):
    source_root = tmp_path / "staged"
    sif_root = tmp_path / "sif"
    screen_path = tmp_path / "screen.json"
    phase_path = tmp_path / "phase.json"
    output_manifest = tmp_path / "source_resolution.json"
    output_ledger = tmp_path / "source_resolution.jsonl"
    output_summary = tmp_path / "summary.json"

    tasks = []
    phase_records = []
    for rank in range(1, 97):
        task_id = f"task_{rank:08d}"
        task_root = make_task(source_root, task_id)
        sif = sif_root / f"{task_id}.sif"
        sif.parent.mkdir(parents=True, exist_ok=True)
        sif.write_bytes(f"sif-{rank}".encode("ascii"))
        task_tree = PREFLIGHT.tree_sha256(task_root)
        sif_hash = file_sha256(sif)
        tasks.append(
            {
                "screen_rank": rank,
                "ordered_index": 156 + rank,
                "qualified_rank": rank,
                "task_id": task_id,
                "primary_family": "TEST",
                "source_relative_task_path": task_id,
                "task_tree_sha256": task_tree,
                "type_record_sha256": f"type-{rank}",
                "sif": {"path": str(sif), "bytes": sif.stat().st_size, "sha256": sif_hash},
            }
        )
        phase_records.append(
            {
                "rank": rank,
                "ordered_index": 156 + rank,
                "task_id": task_id,
                "source_relative_path": task_id,
                "canonical_source_path": str(task_root),
                "task_tree_sha256": task_tree,
                "qualification_row_sha256": f"row-{rank}",
                "sif": {"path": str(sif), "bytes": sif.stat().st_size, "sha256": sif_hash},
            }
        )

    screen_path.write_text(json.dumps({"canonical_manifest_sha256": "frozen", "screening_tasks": tasks}), encoding="utf-8")
    phase_path.write_text(json.dumps({"records": phase_records}), encoding="utf-8")
    argv = [
        "preflight",
        "--screen-manifest", str(screen_path),
        "--phase-training-manifest", str(phase_path),
        "--source-root", str(source_root),
        "--output-manifest", str(output_manifest),
        "--output-ledger", str(output_ledger),
        "--output-summary", str(output_summary),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    assert PREFLIGHT.main() == 0

    result = json.loads(output_manifest.read_text(encoding="utf-8"))
    assert result["status"] == PREFLIGHT.STATUS
    assert len(result["records"]) == 96
    assert result["records"][34]["task_id"] == "task_00000035"
    assert result["records"][34]["task_tree_sha256"] == tasks[34]["task_tree_sha256"]
    assert result["records"][34]["frozen_task_tree_sha256"] == tasks[34]["task_tree_sha256"]
    assert result["model_calls"] == 0


def test_tree_hash_changes_when_frozen_source_bytes_change(tmp_path: Path):
    root = make_task(tmp_path, "task")
    original = PREFLIGHT.tree_sha256(root)
    (root / "instruction.md").write_text("changed\n", encoding="utf-8")
    assert PREFLIGHT.tree_sha256(root) != original
