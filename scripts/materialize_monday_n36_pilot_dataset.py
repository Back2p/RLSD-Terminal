#!/usr/bin/env python3
"""Materialize frozen Monday N=36 or DEV4 prompts for the pinned SkyRL runner.

This is a model-free transform.  The privileged solution guideline is carried
only in ``extra_info``; it is never added to the student prompt.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "docs/evidence/formal_v23/monday_n36_pilot/pre_qwen_freeze"
EXPECTED_TRAIN_CANONICAL = "cb4a0b8d6dea5c7d38a98612df9c82f0cf824a9c228498d2f126d94852d2d3a4"
EXPECTED_SPLIT_CANONICAL = "8418e6dfb7b3408ca3ef3033a349c10c5bf34ef2e7164c287735ab2235afc2dd"
EXPECTED_GUIDELINES_CANONICAL = "cbf1ea4f67ab0dcc03d67cc9a9bb477be6352a48135c9f7489c8afa710974b26"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def canonical_sha(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def phase_a_tree_sha256(root: Path) -> str:
    """Recompute the frozen Phase-A tree summary used by DEV source records."""
    entries: list[tuple[str, int, str, str]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raw = os.readlink(path).encode("utf-8")
            entries.append((relative, len(raw), hashlib.sha256(raw).hexdigest(), "symlink"))
        elif path.is_file():
            entries.append((relative, path.stat().st_size, sha256_file(path), "file"))
    digest = hashlib.sha256()
    for relative, size, file_hash, kind in entries:
        encoded = relative.encode("utf-8")
        digest.update(len(encoded).to_bytes(8, "big"))
        digest.update(encoded)
        digest.update(size.to_bytes(8, "big"))
        digest.update(kind.encode("ascii"))
        digest.update(bytes.fromhex(file_hash))
    return digest.hexdigest()


def require_new(path: Path) -> None:
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing pilot artifact: {path}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=("train36", "dev4"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--runtime-context", type=Path, required=True)
    parser.add_argument("--output-parquet", type=Path, required=True)
    parser.add_argument("--provenance-output", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=FROZEN / "monday_n36_pilot_train_manifest.json")
    parser.add_argument(
        "--train-draft",
        type=Path,
        default=FROZEN / "monday_n36_pilot_train_manifest.draft.json",
    )
    parser.add_argument("--split", type=Path, default=FROZEN / "monday_dev4_dev6_split.json")
    parser.add_argument("--guidelines", type=Path, default=FROZEN / "monday_teacher_guideline_manifest.json")
    args = parser.parse_args()

    for path in (args.output_parquet, args.provenance_output):
        require_new(path)

    manifest = read_json(args.manifest)
    train_draft = read_json(args.train_draft)
    split = read_json(args.split)
    guidelines = read_json(args.guidelines)
    if manifest.get("canonical_manifest_sha256") != EXPECTED_TRAIN_CANONICAL:
        raise RuntimeError("frozen N=36 manifest canonical hash mismatch")
    if split.get("canonical_split_sha256") != EXPECTED_SPLIT_CANONICAL:
        raise RuntimeError("frozen DEV split canonical hash mismatch")
    if guidelines.get("canonical_manifest_sha256") != EXPECTED_GUIDELINES_CANONICAL:
        raise RuntimeError("frozen guideline manifest canonical hash mismatch")
    for label, payload, key in (
        ("N=36 manifest", manifest, "canonical_manifest_sha256"),
        ("DEV split", split, "canonical_split_sha256"),
        ("guideline manifest", guidelines, "canonical_manifest_sha256"),
    ):
        unhashed = dict(payload)
        expected = unhashed.pop(key, None)
        if label == "N=36 manifest":
            draft_body = dict(train_draft)
            draft_canonical = draft_body.pop("canonical_manifest_sha256", None)
            if not isinstance(draft_canonical, str) or canonical_sha(draft_body) != draft_canonical:
                raise RuntimeError("frozen N=36 source draft canonical JSON hash does not recompute")
            if manifest.get("source_provenance", {}).get("train_draft_sha256") != sha256_file(args.train_draft):
                raise RuntimeError("frozen N=36 manifest does not bind the exact source draft file")
            # The frozen source builder spread the draft object into the final
            # manifest; its original canonical hash remains part of the final
            # canonical payload and must therefore be restored before hashing.
            unhashed["canonical_manifest_sha256"] = draft_canonical
        if not isinstance(expected, str) or canonical_sha(unhashed) != expected:
            raise RuntimeError(f"{label} canonical JSON hash does not recompute")
    if manifest.get("model_init", {}).get("path") != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B":
        raise RuntimeError("frozen train manifest does not point to the required exact Qwen3-8B")
    if split.get("pilot_train_manifest_sha256") != manifest.get("canonical_manifest_sha256"):
        raise RuntimeError("DEV split is not bound to the frozen N=36 train manifest")
    overlap = split.get("split_overlap")
    if not isinstance(overlap, dict) or set(overlap) != {"blind_dev10", "blind_train", "dev4_dev6", "train_dev4", "train_dev6"} or any(overlap.values()):
        raise RuntimeError("frozen DEV split reports task overlap")
    dev4_ids = [row.get("task_id") for row in split.get("dev4", [])]
    dev6_ids = [row.get("task_id") for row in split.get("dev6_eval", [])]
    train_ids = [row.get("task_id") for row in manifest.get("tasks", [])]
    if len(dev4_ids) != 4 or len(dev6_ids) != 6 or len(train_ids) != 36:
        raise RuntimeError("frozen train/DEV split sizes are invalid")
    if len(set(train_ids + dev4_ids + dev6_ids)) != 46:
        raise RuntimeError("frozen TRAIN36/DEV4/DEV6 task identities overlap or duplicate")
    if manifest.get("status") != "MONDAY_N36_PILOT_TRAIN_FREEZE_SOURCE_PREFLIGHT_PASS":
        raise RuntimeError("N=36 source preflight is not PASS")
    if guidelines.get("status") != "MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL":
        raise RuntimeError("40/40 guideline freeze is not PASS")
    if len(manifest.get("tasks", [])) != 36 or len(guidelines.get("records", [])) != 40:
        raise RuntimeError("frozen N=36 task/guideline coverage mismatch")
    counters = manifest
    for key in ("model_calls", "optimizer_updates", "critic_calls", "teacher_forwards",
                "formal_evaluation_trajectories", "blind_evaluation_trajectories"):
        if int(counters.get(key, 0)) != 0:
            raise RuntimeError(f"frozen source manifest has nonzero {key}")

    context = read_json(args.runtime_context)
    required_context = ("apptainer_path", "source_commit", "dependency_strategy",
                        "dependency_relay", "instance_binds", "instance_environment")
    if any(key not in context for key in required_context):
        raise RuntimeError("runtime-context contract is incomplete")

    train_tasks = manifest["tasks"]
    if args.phase == "train36":
        if args.seed != 17:
            raise ValueError("the Monday primary pilot is frozen to seed 17")
        by_order = {int(row["pilot_task_order"]): row for row in train_tasks}
        if sorted(by_order) != list(range(1, 37)):
            raise RuntimeError("frozen train task order is not exactly 1..36")
        schedule = manifest.get("schedule")
        if not isinstance(schedule, list) or len(schedule) != 9:
            raise RuntimeError("frozen N=36 schedule must have nine updates")
        order: list[int] = []
        for update, entry in enumerate(schedule, 1):
            if int(entry.get("optimizer_update", -1)) != update:
                raise RuntimeError("frozen schedule update index mismatch")
            batch = entry.get("pilot_task_orders")
            if not isinstance(batch, list) or len(batch) != 4 or len(set(batch)) != 4:
                raise RuntimeError(f"update {update} must have four unique tasks")
            if int(entry.get("rollouts_per_task", -1)) != 4:
                raise RuntimeError("frozen schedule rollout count mismatch")
            order.extend(int(item) for item in batch)
        if sorted(order) != list(range(1, 37)):
            raise RuntimeError("frozen schedule must visit every TRAIN36 task exactly once")
        selected = [by_order[number] for number in order]
        role = "TRAIN36"
    else:
        if args.seed != 17:
            raise ValueError("DEV4 gate uses the paired seed 17")
        selected = split.get("dev4")
        if not isinstance(selected, list) or len(selected) != 4:
            raise RuntimeError("frozen DEV4 split must contain exactly four tasks")
        role = "DEV4_METHOD_GATE"

    guide_by_id = {row["task_id"]: row for row in guidelines["records"]}
    if len(guide_by_id) != 40:
        raise RuntimeError("duplicate or incomplete frozen guideline task IDs")

    from datasets import Dataset
    from formal_v22_stage0a_action_format import load_task_timeouts
    from formal_v23_diversity_h8_screen import ENV_ID, SOURCE_COMMIT, tree_sha256
    from terminal_rlsd.alignment import ORACLE_GUIDELINE_PREFIX
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    if context["source_commit"] != SOURCE_COMMIT:
        raise RuntimeError("runtime context does not use the frozen Stage0A source commit")

    rows: list[dict[str, Any]] = []
    provenance: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, task in enumerate(selected):
        task_id = str(task["task_id"])
        if task_id in seen:
            raise RuntimeError(f"duplicate task in selected schedule: {task_id}")
        seen.add(task_id)
        guideline = guide_by_id.get(task_id)
        expected_role = "TRAIN36" if args.phase == "train36" else "DEV4_METHOD_GATE"
        if guideline is None or guideline.get("role") != expected_role:
            raise RuntimeError(f"missing role-matched teacher guideline for {task_id}")
        role = expected_role
        source_path = Path(str(task.get("source_path", guideline["source_path"]))).resolve()
        if source_path != Path(str(guideline.get("source_path", ""))).resolve():
            raise RuntimeError(f"guideline/source path identity mismatch for {task_id}")
        sif_path = Path(str(task.get("sif_path", task.get("sif", {}).get("path", "")))).resolve()
        if not source_path.is_dir() or not sif_path.is_file():
            raise FileNotFoundError(f"frozen source/SIF unavailable for {task_id}")
        instruction_path = source_path / "instruction.md"
        if sha256_file(instruction_path) != task.get("instruction_sha256"):
            raise RuntimeError(f"frozen instruction hash mismatch for {task_id}")
        if sha256_file(sif_path) != task.get("sif_sha256", task.get("sif", {}).get("sha256")):
            raise RuntimeError(f"frozen SIF hash mismatch for {task_id}")
        task_tree_hash = str(
            task.get(
                "task_tree_sha256",
                task.get("recomputed_task_tree_sha256", task.get("recomputed_source_tree_sha256", "")),
            )
        )
        tree_algorithm = guideline.get("frozen_source_tree_hash_algorithm")
        if tree_algorithm == "formal_v23_clean_pool_qualification.tree_sha256":
            computed_tree_hash = tree_sha256(source_path)
        elif tree_algorithm == "formal_v23_r2_forward_only_phase_a.tree_summary.sha256":
            computed_tree_hash = phase_a_tree_sha256(source_path)
        else:
            raise RuntimeError(f"unknown frozen source-tree hash algorithm for {task_id}: {tree_algorithm}")
        if not task_tree_hash or computed_tree_hash != task_tree_hash:
            raise RuntimeError(f"frozen source-tree hash mismatch for {task_id}")
        instruction = instruction_path.read_text(encoding="utf-8", errors="strict").strip()
        solution_bytes = (source_path / "solution" / "solve.sh").read_bytes()
        solution_sha = hashlib.sha256(solution_bytes).hexdigest()
        oracle = solution_bytes.decode("utf-8", errors="strict").strip()
        if solution_sha != guideline.get("solution_raw_sha256"):
            raise RuntimeError(f"frozen raw solution SHA256 mismatch for {task_id}")
        if oracle != guideline.get("oracle_guideline"):
            raise RuntimeError(f"frozen effective guideline differs from solve.sh for {task_id}")
        if hashlib.sha256(oracle.encode("utf-8")).hexdigest() != guideline.get("oracle_guideline_sha256"):
            raise RuntimeError(f"frozen effective guideline SHA256 mismatch for {task_id}")
        teacher_message = ORACLE_GUIDELINE_PREFIX + oracle
        if hashlib.sha256(teacher_message.encode("utf-8")).hexdigest() != guideline.get("teacher_message_sha256"):
            raise RuntimeError(f"frozen teacher-message SHA256 mismatch for {task_id}")
        positive_control = guideline.get("reference_solution_validation", {})
        if (
            positive_control.get("status") != "RUNTIME_QUALIFIED_REFERENCE_SOLUTION_AND_VERIFIER_PASS"
            or positive_control.get("reference_solution_status") != "PASS"
            or positive_control.get("final_verifier_status") != "PASS"
            or positive_control.get("zero_model_and_training_counters") is not True
        ):
            raise RuntimeError(f"model-free positive-control evidence is not PASS for {task_id}")
        if not oracle or oracle != oracle.strip():
            raise RuntimeError(f"invalid frozen effective guideline for {task_id}")
        if oracle in instruction or oracle in ENDLESS_SYSTEM_MESSAGE:
            raise RuntimeError(f"teacher guideline appears in student prompt for {task_id}")
        if not task_tree_hash or task_tree_hash != guideline.get("frozen_source_tree_sha256"):
            raise RuntimeError(f"guideline/source-tree identity mismatch for {task_id}")
        agent_timeout_s, verifier_timeout_s = load_task_timeouts(source_path)
        rank = int(task.get("screen_rank", 0))
        task_order = int(task.get("pilot_task_order", index + 1))
        schedule_update = index // 4 + 1 if args.phase == "train36" else 1
        prompt = [
            {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
            {"role": "user", "content": instruction},
        ]
        extra_info = {
            "task_id": task_id,
            "task_instruction": instruction,
            "task_dir": str(source_path),
            "source_path": str(source_path),
            "sif_path": str(sif_path),
            "tests_path": str(source_path / "tests"),
            "apptainer_path": context["apptainer_path"],
            "source_commit": context["source_commit"],
            "sif_sha256": task.get("sif_sha256", task.get("sif", {}).get("sha256")),
            "task_tree_sha256": task_tree_hash,
            "agent_timeout_sec": int(agent_timeout_s),
            "verifier_timeout_sec": int(verifier_timeout_s),
            "pilot_role": role,
            "pilot_task_order": task_order,
            "pilot_schedule_row": index + 1,
            "schedule_update": schedule_update,
            "generation_budget": 4096,
            "seed": int(args.seed),
            "dependency_strategy": context["dependency_strategy"],
            "dependency_relay": context["dependency_relay"],
            "instance_binds": context["instance_binds"],
            "instance_environment": context["instance_environment"],
            "oracle_guideline": oracle,
        }
        rows.append({
            "data_source": "endless",
            "prompt": prompt,
            "env_class": ENV_ID,
            "reward_spec": {"method": "rule", "ground_truth": str(source_path)},
            "extra_info": extra_info,
        })
        prompt_sha = hashlib.sha256(
            json.dumps(prompt, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        provenance.append({
            "row_index": index,
            "role": role,
            "task_id": task_id,
            "pilot_task_order": task_order,
            "schedule_update": schedule_update,
            "screen_rank": rank,
            "instruction_sha256": task["instruction_sha256"],
            "task_tree_sha256": task_tree_hash,
            "sif_sha256": task.get("sif_sha256", task.get("sif", {}).get("sha256")),
            "guideline_solution_sha256": guideline["solution_raw_sha256"],
            "guideline_effective_sha256": guideline["oracle_guideline_sha256"],
            "teacher_message_sha256": guideline["teacher_message_sha256"],
            "student_prompt_sha256": prompt_sha,
            "oracle_guideline_in_prompt": False,
        })

    if args.phase == "train36" and len(rows) != 36:
        raise RuntimeError(f"expected 36 training prompts, found {len(rows)}")
    if args.phase == "dev4" and len(rows) != 4:
        raise RuntimeError(f"expected 4 DEV4 prompts, found {len(rows)}")
    args.output_parquet.parent.mkdir(parents=True, exist_ok=True)
    Dataset.from_list(rows).to_parquet(str(args.output_parquet))
    args.provenance_output.parent.mkdir(parents=True, exist_ok=True)
    args.provenance_output.write_text(
        "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in provenance),
        encoding="utf-8",
    )
    print(json.dumps({
        "phase": args.phase,
        "seed": args.seed,
        "prompts": len(rows),
        "rollouts_per_prompt": 4,
        "optimizer_updates_expected": 9 if args.phase == "train36" else 1,
        "teacher_guidelines_attached_as_extra_info_only": True,
        "student_prompt_contains_guideline": False,
        "output_parquet": str(args.output_parquet.resolve()),
        "provenance_output": str(args.provenance_output.resolve()),
    }, sort_keys=True))


if __name__ == "__main__":
    main()
