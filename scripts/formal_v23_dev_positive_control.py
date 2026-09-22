#!/usr/bin/env python3
"""Formal v2.3 DEV-only model-free positive-control gate.

This script is deliberately separate from the target-model H8/H16 runner.  It
uses the exact ten permanently-consumed DEV identities from Protocol 106 and
the sealed r2 offline runtime.  It does not import vLLM/Ray or make a model
call.  Every task must pass the canonical lifecycle, including pristine reward
0, official reference reward 1, reset isolation, and teardown.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any


SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from formal_v23_r2_forward_only_phase_a import (  # noqa: E402
    R2_RELAY_VERSION,
    R2_RUNTIME_VERSION,
    SOURCE_COMMIT,
    append_jsonl,
    run_qualification,
    sha256_file,
)
from formal_v23_clean_pool_qualification import tree_sha256  # noqa: E402


DEV_TASKS = (
    "task_000000_015c9641",
    "task_000000_01ee6df4",
    "task_000000_0228cd64",
    "task_000000_02943f57",
    "task_000000_0319faa5",
    "task_000000_0326fa70",
    "task_000000_03444611",
    "task_000000_034899ca",
    "task_000000_036e5aea",
    "task_000000_03886675",
)

EXPECTED_SIFS = {
    "task_000000_015c9641": {
        "bytes": 51056640,
        "sha256": "670163db01af101c6a4b2af7454f89668c7fe55fd087a9c81f6888db60ded74f",
    },
    "task_000000_01ee6df4": {
        "bytes": 49573888,
        "sha256": "441859c578d161ce58b84fe57994a5cafe0ce8f3d1418319ff70cbba6c959c58",
    },
    "task_000000_0228cd64": {
        "bytes": 49569792,
        "sha256": "d7a524cbde6877a40df3f40a806b615a438343e6a6d035d0c271e7518132ce4c",
    },
    "task_000000_02943f57": {
        "bytes": 53411840,
        "sha256": "4624a4833c64117a270d67d98c43ca58d5dbc678787725cd35337033dae38eba",
    },
    "task_000000_0319faa5": {
        "bytes": 104902656,
        "sha256": "60e4cddc00be31c7ced814f2395faa52a50db27aba0823d1d30fc32ea8911606",
    },
    "task_000000_0326fa70": {
        "bytes": 49569792,
        "sha256": "c66ba205e9e569083dcddba1400c5e83db432e8bf6112a886f8e28ba22b010d8",
    },
    "task_000000_03444611": {
        "bytes": 76926976,
        "sha256": "ceb780dc2d478f3df4b4c748c64d6cea0e658bc3ffaebdf610376b755ff4504f",
    },
    "task_000000_034899ca": {
        "bytes": 49569792,
        "sha256": "b55ef25899e40d1fa5f45006a3fc324aa41aa050b389750a5d197cca4773d793",
    },
    "task_000000_036e5aea": {
        "bytes": 104898560,
        "sha256": "63c1208259f650ed4a9ff464145a644ac2fe4fbca267d5dca9369be625c523dd",
    },
    "task_000000_03886675": {
        "bytes": 49565696,
        "sha256": "37cfbf694b55e9f38bbceb4ebab24533d204a8a46cfb227c9976f519d83fac1c",
    },
}

RUNTIME_MANIFEST_SHA256 = "59c2a245379ae86564837c7f64b750e7b7381702826b0efc7cb9c5db25287032"
RELAY_MANIFEST_SHA256 = "b472e6c911859fea4214706c1249da2881ef1ba45766b670e4354d02abb9dab1"
BUNDLE_MANIFEST_SHA256 = "d6bf0cbd4baf0e72c182f356c1629bc92463e11e7f92d98111f35a638933ba08"


def atomic_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def resolve_paths(task_id: str, args: argparse.Namespace) -> tuple[Path, Path, Path]:
    if task_id == "task_000000_015c9641":
        source = args.readiness_root / task_id
        staged = args.readiness_root / "staged" / task_id
        sif = args.readiness_root / "staged" / task_id / "container.sif"
    else:
        source = args.source_root / task_id
        staged = args.staged_root / task_id
        sif = args.sif_root / f"{task_id}.sif"
    return source, staged, sif


def prepare_task_view(
    *, task_id: str, source: Path, staged: Path, output_root: Path
) -> tuple[Path, dict[str, Any]]:
    """Return the existing staged view, repairing only a missing staging file.

    The historical readiness canary was staged with ``test_final_state.py`` at
    the task root, while the canonical ``tests/test.sh`` invokes
    ``/tests/test_final_state.py``.  The source file is copied into a new,
    output-local staging view so the canonical source and verifier remain
    untouched.  All other DEV tasks use their already sealed staged view.
    """

    if task_id != "task_000000_015c9641":
        return staged, {"status": "EXISTING_STAGED_VIEW", "path": str(staged)}
    view = output_root / "staged_views" / task_id
    view.mkdir(parents=True, exist_ok=False)
    for relative in ("task.toml", "instruction.md", "test_initial_state.py"):
        shutil.copy2(staged / relative, view / relative)
    (view / "solution").mkdir()
    shutil.copy2(staged / "solution" / "solve.sh", view / "solution" / "solve.sh")
    (view / "tests").mkdir()
    shutil.copy2(staged / "tests" / "test.sh", view / "tests" / "test.sh")
    shutil.copy2(source / "tests" / "test_final_state.py", view / "tests" / "test_final_state.py")
    return view, {
        "status": "RECONSTRUCTED_MISSING_STAGED_TEST",
        "path": str(view),
        "copied_source_relative": "tests/test_final_state.py",
        "copied_source_sha256": sha256_file(source / "tests" / "test_final_state.py"),
    }


def assert_bundle(bundle: Path, bundle_manifest: Path) -> dict[str, Any]:
    actual_manifest_sha = sha256_file(bundle_manifest)
    if actual_manifest_sha != BUNDLE_MANIFEST_SHA256:
        raise RuntimeError(
            f"bundle manifest hash mismatch: {actual_manifest_sha} != {BUNDLE_MANIFEST_SHA256}"
        )
    payload = json.loads(bundle_manifest.read_text(encoding="utf-8"))
    if payload.get("manifest_sha256") != RUNTIME_MANIFEST_SHA256:
        raise RuntimeError("bundle manifest runtime hash does not match frozen r2 identity")
    if payload.get("runtime_version") != R2_RUNTIME_VERSION:
        raise RuntimeError("unexpected r2 runtime version")
    if payload.get("relay_version") != R2_RELAY_VERSION:
        raise RuntimeError("unexpected r2 relay version")
    required = (
        bundle / "relay" / "root_local_bin" / "apt-get",
        bundle / "relay" / "root_local_bin" / "curl",
        bundle / "relay" / "root_local_bin" / "uv",
        bundle / "relay" / "uv_cache_seed",
        bundle / "managed_python" / "cpython-3.12.14-linux-x86_64-gnu" / "bin" / "python3.12",
    )
    missing = [str(path) for path in required if not path.exists()]
    if missing:
        raise RuntimeError("r2 bundle missing required paths: " + ", ".join(missing))
    return payload


def main() -> int:
    os.umask(0o022)
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--staged-root", type=Path, required=True)
    parser.add_argument("--sif-root", type=Path, required=True)
    parser.add_argument("--readiness-root", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--bundle-manifest", type=Path, required=True)
    parser.add_argument("--apptainer", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args()

    args.output_root.mkdir(parents=True, exist_ok=False)
    bundle_payload = assert_bundle(args.bundle, args.bundle_manifest)
    os.environ.update(
        {
            "APPTAINER_CACHEDIR": str(args.output_root / "apptainer-cache"),
            "APPTAINER_TMPDIR": str(args.output_root / "apptainer-tmp"),
            "TMPDIR": str(args.output_root / "tmp"),
            "APPTAINER_IGNORE_SUBUID": "1",
            "PYTHONUNBUFFERED": "1",
        }
    )
    for key in ("APPTAINER_CACHEDIR", "APPTAINER_TMPDIR", "TMPDIR"):
        Path(os.environ[key]).mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, Any]] = []
    for dev_index, task_id in enumerate(DEV_TASKS):
        source_dir, staged_dir, sif = resolve_paths(task_id, args)
        expected = EXPECTED_SIFS[task_id]
        if not source_dir.is_dir():
            raise RuntimeError(f"missing DEV canonical source: {source_dir}")
        if not staged_dir.is_dir():
            raise RuntimeError(f"missing DEV staged task: {staged_dir}")
        task_dir, staged_view = prepare_task_view(
            task_id=task_id, source=source_dir, staged=staged_dir, output_root=args.output_root
        )
        if not sif.is_file():
            raise RuntimeError(f"missing DEV SIF: {sif}")
        actual_bytes = sif.stat().st_size
        actual_sha = sha256_file(sif)
        if {"bytes": actual_bytes, "sha256": actual_sha} != expected:
            raise RuntimeError(f"SIF identity mismatch for {task_id}: {actual_bytes}, {actual_sha}")
        item = {
            "task_id": task_id,
            "ordered_index": dev_index,
            "source_relative_path": task_id,
            "task_tree_sha256": tree_sha256(source_dir),
            "dev_index": dev_index,
        }
        attempt_label = f"dev_positive_control_{dev_index:02d}_{task_id}"
        row = run_qualification(
            root=args.output_root,
            task=item,
            task_dir=task_dir,
            sif=sif,
            bundle=args.bundle,
            apptainer=args.apptainer,
            runtime_manifest_sha256=RUNTIME_MANIFEST_SHA256,
            relay_manifest_sha256=RELAY_MANIFEST_SHA256,
            attempt_label=attempt_label,
        )
        row.update(
            {
                "dev_index": dev_index,
                "dev_role": "DEV_CANARY" if dev_index == 0 else "DEV_RUNTIME_CALIBRATION",
                "expected_sif": expected,
                "canonical_source_path": str(source_dir),
                "staged_view": staged_view,
                "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
            }
        )
        append_jsonl(args.output_root / "positive_control_rows.jsonl", row)
        rows.append(row)
        print(json.dumps({"dev_index": dev_index, "task_id": task_id, "status": row.get("status")}, sort_keys=True), flush=True)

    statuses = [row.get("status") for row in rows]
    summary = {
        "schema_version": "formal_v23_dev_h8_h16_positive_control_v1",
        "status": "DEV_POSITIVE_CONTROL_PASS" if all(status == "RUNTIME_QUALIFIED" for status in statuses) else "DEV_H8_H16_POSITIVE_CONTROL_FAILED",
        "task_count": len(rows),
        "passed": sum(status == "RUNTIME_QUALIFIED" for status in statuses),
        "failed": sum(status != "RUNTIME_QUALIFIED" for status in statuses),
        "task_order": list(DEV_TASKS),
        "runtime_version": R2_RUNTIME_VERSION,
        "runtime_manifest_sha256": RUNTIME_MANIFEST_SHA256,
        "relay_version": R2_RELAY_VERSION,
        "relay_manifest_sha256": RELAY_MANIFEST_SHA256,
        "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
        "bundle_manifest_payload_sha256": bundle_payload.get("manifest_sha256"),
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "formal_evaluation_trajectories": 0,
        "rows": rows,
    }
    atomic_json(args.output_root / "positive_control_summary.json", summary)
    print(json.dumps({"status": summary["status"], "passed": summary["passed"], "failed": summary["failed"]}, sort_keys=True))
    return 0 if summary["status"] == "DEV_POSITIVE_CONTROL_PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
