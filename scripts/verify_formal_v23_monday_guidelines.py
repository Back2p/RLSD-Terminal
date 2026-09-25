#!/usr/bin/env python3
"""Verify frozen Monday teacher guidelines and prompt/token isolation.

This is a model-free preflight: it loads only the local tokenizer and never
instantiates a model, opens a vLLM engine, or performs a forward/generation.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from attach_oracle_guidelines import attach_guideline, load_guidelines


SCHEMA = "formal_v23_monday_teacher_guideline_manifest_v1"
STATUS = "MONDAY_TEACHER_GUIDELINES_40_OF_40_FROZEN_BEFORE_MODEL_CALL"
TRAIN_TREE_ALGORITHM = "formal_v23_clean_pool_qualification.tree_sha256"
DEV_TREE_ALGORITHM = "formal_v23_r2_forward_only_phase_a.tree_summary.sha256"
ZERO_COUNTERS = (
    "model_calls",
    "target_model_reward_rollouts",
    "optimizer_updates",
    "critic_calls",
    "teacher_forwards",
    "formal_evaluation_trajectories",
    "blind_evaluation_trajectories",
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_bytes(raw)


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected JSON object: {path}")
    return value


def tree_clean_sha256(root: Path) -> str:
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


def tree_phase_a_sha256(root: Path) -> str:
    entries: list[tuple[str, int, str, str]] = []
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if path.is_symlink():
            raw = os.readlink(path).encode("utf-8")
            entries.append((relative, len(raw), sha256_bytes(raw), "symlink"))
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


def get_prefix(alignment: Path) -> str:
    module = ast.parse(alignment.read_text(encoding="utf-8"), filename=str(alignment))
    found = []
    for node in ast.walk(module):
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "ORACLE_GUIDELINE_PREFIX"
            for target in node.targets
        ):
            found.append(ast.literal_eval(node.value))
    if len(found) != 1 or found[0] != "Privileged terminal solution guideline:\n":
        raise ValueError("alignment.py does not contain the exact frozen literal prefix")
    return found[0]


def verify_evidence(record: dict[str, Any], frozen_source: Path) -> None:
    provenance = record["reference_solution_validation"]
    evidence_file = Path(provenance["evidence_file"])
    if sha256_file(evidence_file) != provenance["evidence_file_sha256"]:
        raise ValueError(f"reference evidence file hash mismatch: {record['task_id']}")
    lines = evidence_file.read_bytes().splitlines()
    index = int(provenance["evidence_line_number"]) - 1
    if not 0 <= index < len(lines):
        raise ValueError(f"reference evidence line missing: {record['task_id']}")
    raw_line = lines[index]
    evidence_row = json.loads(raw_line.decode("utf-8", errors="strict"))
    if sha256_bytes(raw_line) != provenance["evidence_row_sha256"]:
        raise ValueError(f"reference evidence row hash mismatch: {record['task_id']}")
    if (
        evidence_row.get("task_id") != record["task_id"]
        or evidence_row.get("status") != "RUNTIME_QUALIFIED"
        or evidence_row.get("reference_solution", {}).get("status") != "PASS"
        or evidence_row.get("final_verifier", {}).get("status") != "PASS"
    ):
        raise ValueError(f"reference evidence status mismatch: {record['task_id']}")
    if provenance.get("reference_solution_status") != "PASS" or provenance.get("final_verifier_status") != "PASS":
        raise ValueError(f"frozen positive-control provenance not PASS: {record['task_id']}")
    evidence_tree = provenance["reference_evidence_tree_sha256"]
    recomputed_tree_hashes = record.get("recomputed_source_tree_sha256_by_algorithm", {})
    if evidence_tree not in recomputed_tree_hashes.values():
        raise ValueError(f"reference evidence tree does not match the frozen source: {record['task_id']}")
    matching_algorithms = {
        algorithm for algorithm, digest in recomputed_tree_hashes.items() if digest == evidence_tree
    }
    if not matching_algorithms.intersection(provenance.get("reference_evidence_tree_hash_algorithms", [])):
        raise ValueError(f"reference evidence tree hash algorithm is not bound: {record['task_id']}")
    evidence_source = Path(provenance["reference_evidence_source_path"]).resolve(strict=True)
    algorithms = provenance.get("reference_evidence_tree_hash_algorithms", [])
    evidence_actual_hashes = {
        TRAIN_TREE_ALGORITHM: tree_clean_sha256(evidence_source),
        DEV_TREE_ALGORITHM: tree_phase_a_sha256(evidence_source),
    }
    if evidence_tree in evidence_actual_hashes.values():
        identity = {"identity_mode": "DIRECT_EVIDENCE_SOURCE_TREE_MATCH", "file_level_crosswalk_verified": True}
    else:
        staging_path = evidence_source / "staging_provenance.json"
        staging = read_json(staging_path)
        if staging.get("task_id") != record["task_id"]:
            raise ValueError(f"staging provenance task mismatch: {record['task_id']}")
        if Path(str(staging.get("source_task", ""))).resolve(strict=True) != frozen_source:
            raise ValueError(f"staging provenance source mismatch: {record['task_id']}")
        if Path(str(staging.get("output_task", ""))).resolve(strict=True) != evidence_source:
            raise ValueError(f"staging provenance destination mismatch: {record['task_id']}")
        if not isinstance(staging.get("base_sif_sha256"), str):
            raise ValueError(f"staging provenance base-SIF identity missing: {record['task_id']}")
        file_map = staging.get("files")
        required = {"solution/solve.sh", "instruction.md", "tests/test_final_state.py"}
        if not isinstance(file_map, dict) or not required.issubset(file_map):
            raise ValueError(f"staging provenance required-file coverage mismatch: {record['task_id']}")
        for relative, entry in file_map.items():
            source = Path(entry["source"]).resolve(strict=True)
            destination = (evidence_source / relative).resolve(strict=True)
            source.relative_to(frozen_source)
            destination.relative_to(evidence_source)
            expected = entry.get("sha256")
            if not isinstance(expected, str) or sha256_file(source) != expected or sha256_file(destination) != expected:
                raise ValueError(f"staging provenance file hash mismatch: {record['task_id']}:{relative}")
        identity = {
            "identity_mode": "STAGING_PROVENANCE_FILE_LEVEL_SOURCE_CROSSWALK",
            "staging_provenance_path": str(staging_path),
            "staging_provenance_sha256": sha256_file(staging_path),
            "staging_provenance_file_count": len(file_map),
            "staging_provenance_source_path": str(frozen_source),
            "staging_provenance_output_path": str(evidence_source),
            "staging_provenance_base_sif_sha256": staging["base_sif_sha256"],
            "reference_evidence_sif_sha256": provenance["reference_evidence_sif_sha256"],
            "file_level_crosswalk_verified": True,
        }
    if identity != provenance.get("reference_evidence_source_identity"):
        raise ValueError(f"reference evidence source identity crosswalk mismatch: {record['task_id']}")
    if not algorithms or not set(algorithms).issubset({TRAIN_TREE_ALGORITHM, DEV_TREE_ALGORITHM}):
        raise ValueError(f"unsupported reference evidence tree algorithm: {record['task_id']}")
    solution = (evidence_source / "solution" / "solve.sh").resolve(strict=True)
    solution.relative_to(evidence_source)
    if sha256_file(solution) != record["solution_raw_sha256"]:
        raise ValueError(f"positive-control solution bytes mismatch: {record['task_id']}")
    sif_hash = None
    for key in ("sif", "expected_sif"):
        value = evidence_row.get(key)
        if isinstance(value, dict) and isinstance(value.get("sha256"), str):
            sif_hash = value["sha256"]
            break
    if sif_hash != provenance["reference_evidence_sif_sha256"]:
        raise ValueError(f"positive-control SIF identity mismatch: {record['task_id']}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--guideline-manifest", type=Path, required=True)
    parser.add_argument("--train-draft", type=Path, required=True)
    parser.add_argument("--train-manifest", type=Path, required=True)
    parser.add_argument("--dev-split", type=Path, required=True)
    parser.add_argument("--alignment", type=Path, required=True)
    parser.add_argument("--policy-file", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    manifest = read_json(args.guideline_manifest)
    if manifest.get("schema_version") != SCHEMA or manifest.get("status") != STATUS:
        raise ValueError("unexpected or not-yet-frozen guideline manifest")
    expected_canonical = manifest.get("canonical_manifest_sha256")
    manifest_body = dict(manifest)
    manifest_body.pop("canonical_manifest_sha256", None)
    actual_canonical = canonical_sha(manifest_body)
    if actual_canonical != expected_canonical:
        raise ValueError("guideline manifest canonical SHA256 mismatch")

    train = read_json(args.train_manifest)
    train_draft = read_json(args.train_draft)
    split = read_json(args.dev_split)
    input_meta = manifest["input_manifests"]
    if sha256_file(args.train_manifest) != input_meta["train_manifest_file_sha256"]:
        raise ValueError("frozen TRAIN36 manifest file SHA256 mismatch")
    if sha256_file(args.train_draft) != train.get("source_provenance", {}).get("train_draft_sha256"):
        raise ValueError("TRAIN36 frozen manifest does not bind this exact pre-freeze draft")
    draft_body = dict(train_draft)
    draft_canonical = draft_body.pop("canonical_manifest_sha256", None)
    if canonical_sha(draft_body) != draft_canonical:
        raise ValueError("TRAIN36 pre-freeze draft canonical SHA256 mismatch")
    if sha256_file(args.dev_split) != input_meta["dev_split_file_sha256"]:
        raise ValueError("frozen DEV split file SHA256 mismatch")
    train_body = dict(train)
    train_canonical = train_body.pop("canonical_manifest_sha256", None)
    # The frozen remote builder spreads the draft object before recomputing
    # its final hash, so the draft canonical field remains in that hash input.
    train_body["canonical_manifest_sha256"] = draft_canonical
    if canonical_sha(train_body) != train_canonical or train_canonical != input_meta["train_manifest_canonical_sha256"]:
        raise ValueError("TRAIN36 canonical manifest SHA256 mismatch")
    split_body = dict(split)
    split_canonical = split_body.pop("canonical_split_sha256", None)
    if canonical_sha(split_body) != split_canonical or split_canonical != input_meta["dev_split_canonical_sha256"]:
        raise ValueError("DEV split canonical SHA256 mismatch")
    if train.get("status") != "MONDAY_N36_PILOT_TRAIN_FREEZE_SOURCE_PREFLIGHT_PASS" or len(train.get("tasks", [])) != 36:
        raise ValueError("TRAIN36 frozen manifest status/count mismatch")
    if split.get("status") != "MONDAY_DEV4_DEV6_SPLIT_FROZEN_SOURCE_PREFLIGHT_PASS" or len(split.get("dev4", [])) != 4:
        raise ValueError("DEV4/DEV6 split status/count mismatch")
    if split.get("pilot_train_manifest_sha256") != train_canonical:
        raise ValueError("DEV split is not bound to the frozen TRAIN36 manifest")
    if any(int(value) != 0 for value in split.get("split_overlap", {}).values()):
        raise ValueError("nonzero train/DEV/blind overlap")
    for source in (manifest, train, split):
        for name in ZERO_COUNTERS:
            value = source.get("counters_before_freeze", {}).get(name) if source is manifest else source.get(name)
            if source is split:
                value = source.get("counters", {}).get(name)
            if value not in (None, 0, False):
                raise ValueError(f"nonzero pre-freeze counter {name}={value}")

    records = manifest.get("records")
    if not isinstance(records, list) or len(records) != 40 or len({r.get("task_id") for r in records}) != 40:
        raise ValueError("guideline manifest must have exactly 40 unique records")
    train_by_id = {row["task_id"]: row for row in train["tasks"]}
    dev_by_id = {row["task_id"]: row for row in split["dev4"]}
    expected_roles = {**{key: "TRAIN36" for key in train_by_id}, **{key: "DEV4_METHOD_GATE" for key in dev_by_id}}
    if len(expected_roles) != 40:
        raise ValueError("TRAIN36 and DEV4 contain overlap or wrong coverage")
    role_counts = {"TRAIN36": 0, "DEV4_METHOD_GATE": 0}
    by_task = {}
    for row in records:
        task_id = row["task_id"]
        if expected_roles.get(task_id) != row.get("role"):
            raise ValueError(f"task role/set mismatch: {task_id}")
        role_counts[row["role"]] += 1
        by_task[task_id] = row
    if role_counts != {"TRAIN36": 36, "DEV4_METHOD_GATE": 4}:
        raise ValueError(f"guideline role coverage mismatch: {role_counts}")
    if manifest.get("coverage") != {"train36": 36, "DEV4": 4, "total": 40} or manifest.get("duplicate_task_count") != 0:
        raise ValueError("guideline coverage/duplicate count mismatch")

    prefix = get_prefix(args.alignment)
    if sha256_file(args.alignment) != manifest["alignment"]["sha256"]:
        raise ValueError("alignment.py source hash mismatch")
    if manifest["alignment"].get("oracle_guideline_prefix") != prefix:
        raise ValueError("frozen prefix literal mismatch")
    if sha256_bytes(prefix.encode("utf-8")) != manifest["alignment"].get("oracle_guideline_prefix_sha256"):
        raise ValueError("frozen prefix SHA256 mismatch")
    if manifest["derivation_policy"].get("commit") != "66ac5151ebbc183f0b085c394eee4a146410f169":
        raise ValueError("unexpected guideline derivation policy commit")
    if sha256_file(args.policy_file) != manifest["derivation_policy"].get("sha256"):
        raise ValueError("guideline derivation policy file SHA256 mismatch")
    if manifest.get("alignment", {}).get("repository_commit") != manifest.get("repository_commit"):
        raise ValueError("alignment source commit does not match guideline manifest source commit")
    for evidence_path, expected_hash in manifest.get("reference_evidence_files", {}).items():
        if sha256_file(Path(evidence_path)) != expected_hash:
            raise ValueError(f"top-level reference evidence file SHA256 mismatch: {evidence_path}")

    # Recompute all row source/guideline hashes and existing positive-control bindings.
    input_by_id = {**train_by_id, **dev_by_id}
    per_task: list[dict[str, Any]] = []
    tree_cache: dict[tuple[str, str], str] = {}
    for record in records:
        task_id = record["task_id"]
        source = Path(record["source_path"]).resolve(strict=True)
        if not source.is_dir() or record.get("solution_relative_path") != "solution/solve.sh":
            raise ValueError(f"frozen solution source identity invalid: {task_id}")
        solution = (source / "solution" / "solve.sh").resolve(strict=True)
        solution.relative_to(source)
        raw = solution.read_bytes()
        text = raw.decode("utf-8", errors="strict")
        guideline = text.strip()
        if not guideline:
            raise ValueError(f"empty guideline after frozen decode/strip: {task_id}")
        checks = {
            "solution_byte_count": len(raw),
            "solution_raw_sha256": sha256_bytes(raw),
            "oracle_guideline_sha256": sha256_bytes(guideline.encode("utf-8")),
            "teacher_message_sha256": sha256_bytes((prefix + guideline).encode("utf-8")),
        }
        if record.get("oracle_guideline") != guideline:
            raise ValueError(f"frozen guideline differs from solve.sh: {task_id}")
        for key, expected in checks.items():
            if record.get(key) != expected:
                raise ValueError(f"{key} mismatch for {task_id}")
        if record.get("teacher_only") is not True or record.get("student_prompt_inclusion") is not False:
            raise ValueError(f"teacher/student flags invalid for {task_id}")
        task_input = input_by_id[task_id]
        algorithm = TRAIN_TREE_ALGORITHM if record["role"] == "TRAIN36" else DEV_TREE_ALGORITHM
        tree_key = (str(source), algorithm)
        if tree_key not in tree_cache:
            tree_cache[tree_key] = tree_clean_sha256(source) if algorithm == TRAIN_TREE_ALGORITHM else tree_phase_a_sha256(source)
        if tree_cache[tree_key] != record.get("frozen_source_tree_sha256"):
            raise ValueError(f"frozen source-tree SHA256 mismatch for {task_id}")
        if record.get("frozen_source_tree_hash_algorithm") != algorithm:
            raise ValueError(f"source-tree algorithm mismatch for {task_id}")
        if record.get("source_path") != str(source):
            raise ValueError(f"non-canonical source path for {task_id}")

        sif_record = task_input.get("sif") if record["role"] == "DEV4_METHOD_GATE" else None
        sif_path = Path(str(sif_record.get("path") if sif_record else task_input["sif_path"])).resolve(strict=True)
        expected_sif = str(sif_record.get("sha256") if sif_record else task_input["sif_sha256"])
        if sha256_file(sif_path) != expected_sif or expected_sif != record["reference_solution_validation"]["reference_evidence_sif_sha256"]:
            raise ValueError(f"frozen SIF/reference-positive-control identity mismatch for {task_id}")
        if record.get("reference_solution_validation", {}).get("zero_model_and_training_counters") is not True:
            raise ValueError(f"reference validation counters are not explicitly zero: {task_id}")
        verify_evidence(record, source)

        instruction_path = source / "instruction.md"
        instruction_bytes = instruction_path.read_bytes()
        if sha256_bytes(instruction_bytes) != task_input["instruction_sha256"]:
            raise ValueError(f"frozen instruction SHA256 mismatch for {task_id}")
        instruction = instruction_bytes.decode("utf-8", errors="strict").strip()
        per_task.append({"task_id": task_id, "source": source, "instruction": instruction, "guideline": guideline})

    model = args.model.resolve(strict=True)
    if not model.is_dir() or str(model) != train.get("model_init", {}).get("path"):
        raise ValueError("tokenizer path is not the exact frozen Qwen3-8B model path")
    if train.get("model_init", {}).get("model_family") != "Qwen3-8B" or train.get("model_init", {}).get("context_limit") != 40960:
        raise ValueError("unexpected frozen Qwen3-8B identity/context limit")

    from transformers import AutoTokenizer
    from terminal_rlsd.termigen_skyrl_env import ENDLESS_SYSTEM_MESSAGE

    tokenizer = AutoTokenizer.from_pretrained(str(model), local_files_only=True, trust_remote_code=True, use_fast=True)
    guidelines = load_guidelines(args.guideline_manifest)
    if set(guidelines) != set(by_task):
        raise ValueError("sidecar loader returned the wrong guideline task set")
    rows_out = []
    context_limit = int(train["model_init"]["context_limit"])
    for item in per_task:
        prompt = [
            {"role": "system", "content": ENDLESS_SYSTEM_MESSAGE},
            {"role": "user", "content": item["instruction"]},
        ]
        row = {"task_id": item["task_id"], "prompt": copy.deepcopy(prompt), "extra_info": {"task_id": item["task_id"]}}
        attached = attach_guideline(row, guidelines)
        if attached["extra_info"].get("oracle_guideline") != item["guideline"]:
            raise ValueError(f"guideline not attached exclusively through sidecar for {item['task_id']}")
        serialized_before = json.dumps(prompt, ensure_ascii=False, separators=(",", ":"))
        serialized_after = json.dumps(attached["prompt"], ensure_ascii=False, separators=(",", ":"))
        if serialized_before != serialized_after:
            raise ValueError(f"serialized student prompt changed after sidecar attachment: {item['task_id']}")
        ids_before = tokenizer.apply_chat_template(prompt, tokenize=True, add_generation_prompt=True)
        ids_after = tokenizer.apply_chat_template(attached["prompt"], tokenize=True, add_generation_prompt=True)
        ids_before = [int(value) for value in ids_before]
        ids_after = [int(value) for value in ids_after]
        if ids_before != ids_after:
            raise ValueError(f"student prompt token IDs changed after sidecar attachment: {item['task_id']}")
        teacher_prompt = copy.deepcopy(prompt)
        teacher_prompt.append({"role": "user", "content": prefix + item["guideline"]})
        teacher_prefix_ids = tokenizer.apply_chat_template(teacher_prompt, tokenize=True, add_generation_prompt=False)
        teacher_prefix_length = len(teacher_prefix_ids)
        if len(ids_before) > context_limit or teacher_prefix_length > context_limit:
            raise ValueError(f"frozen prompt/guideline prefix exceeds Qwen context for {item['task_id']}")
        rows_out.append({
            "task_id": item["task_id"],
            "role": by_task[item["task_id"]]["role"],
            "student_prompt_token_count": len(ids_before),
            "student_prompt_token_ids_sha256": sha256_bytes(json.dumps(ids_before, separators=(",", ":")).encode("ascii")),
            "student_prompt_serialized_sha256": sha256_bytes(serialized_before.encode("utf-8")),
            "student_prompt_token_ids_identical_without_with_sidecar": True,
            "teacher_prefix_token_count": teacher_prefix_length,
            "teacher_prefix_fits_frozen_context_limit": True,
        })

    report = {
        "schema_version": "formal_v23_monday_guideline_integrity_and_prompt_isolation_v1",
        "status": "MONDAY_GUIDELINE_INTEGRITY_AND_STUDENT_TOKEN_ISOLATION_PASS",
        "guideline_manifest_file_sha256": sha256_file(args.guideline_manifest),
        "guideline_manifest_canonical_sha256": actual_canonical,
        "train_manifest_file_sha256": sha256_file(args.train_manifest),
        "dev_split_file_sha256": sha256_file(args.dev_split),
        "alignment_sha256": sha256_file(args.alignment),
        "policy_sha256": sha256_file(args.policy_file),
        "model_path": str(model),
        "tokenizer_class": tokenizer.__class__.__name__,
        "tokenizer_vocab_size": len(tokenizer),
        "tokenizer_json_sha256": sha256_file(model / "tokenizer.json"),
        "qwen_context_limit": context_limit,
        "coverage": {"TRAIN36": 36, "DEV4_METHOD_GATE": 4, "unique": len(rows_out)},
        "student_prompt_serialization_and_token_ids_equal_with_without_sidecar": all(
            row["student_prompt_token_ids_identical_without_with_sidecar"] for row in rows_out
        ),
        "model_calls": 0,
        "target_model_reward_rollouts": 0,
        "teacher_forwards": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "DEV_evaluation_trajectories": 0,
        "formal_evaluation_trajectories": 0,
        "blind_evaluation_trajectories": 0,
        "per_task": rows_out,
    }
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "per_task"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
