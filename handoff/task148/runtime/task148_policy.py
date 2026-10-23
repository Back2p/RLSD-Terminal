"""Load and re-audit Task144's frozen index138/index139 semantic contracts."""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping

try:  # Production bundle is mounted flat at /task137.
    from task148_contract import TASKS, Task148ContractError, build_case_map
except ModuleNotFoundError:  # Repository-side CPU tests.
    from handoff.task148.runtime.task148_contract import TASKS, Task148ContractError, build_case_map


class Task148PolicyError(ValueError):
    pass


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_frozen_policy(repo_root: Path, index: int, source_root: Path) -> dict[str, Any]:
    if index not in TASKS:
        raise Task148PolicyError("only frozen Task122 PRIMARY indexes 138 and 139 are in scope")
    try:
        from handoff.task144.runtime import task144_static_contract as static
        static.validate_bundle(repo_root)
        readiness = json.loads((repo_root / "handoff/task144/TASK144_PRIMARY_READINESS.json").read_text())
        row = next(item for item in readiness["tasks"] if item["ordered_index"] == index)
        policy_path = repo_root / row["policy_path"]
        evidence_path = repo_root / row["evidence_path"]
        policy = json.loads(policy_path.read_text(encoding="utf-8"))
        evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
        source_audit = static.audit_frozen_source_tree(policy, evidence, source_root)
    except (OSError, KeyError, StopIteration, json.JSONDecodeError, static.Task144ContractError) as exc:
        raise Task148PolicyError("Task144 frozen source and policy audit failed") from exc

    expected_id = TASKS[index]
    if (row.get("task_id") != expected_id or policy.get("task_id") != expected_id
            or evidence.get("task_id") != expected_id
            or policy.get("ordered_index") != index or evidence.get("ordered_index") != index
            or policy.get("original_role") != "PRIMARY"
            or policy.get("source_tree_sha256") != row.get("source_tree_sha256")
            or evidence.get("source_tree_sha256") != row.get("source_tree_sha256")
            or row.get("static_semantics_status") != "STATIC_SEMANTICS_QUALIFIED"
            or row.get("policy_sha256") != sha256_file(policy_path)
            or row.get("evidence_sha256") != sha256_file(evidence_path)):
        raise Task148PolicyError("frozen Task144 candidate/policy identity mismatch")
    cases = policy.get("verifier", {}).get("cases")
    if not isinstance(cases, list) or len(cases) != policy["verifier"].get("expanded_case_count"):
        raise Task148PolicyError("expanded testcase inventory is incomplete")
    case_map = build_case_map(policy)
    source_values = static._module_paths(ast.parse(
        (source_root / "tests/test_final_state.py").read_text(encoding="utf-8"),
        filename="tests/test_final_state.py"))
    needed = set(evidence.get("reference", {}).get("output_path_sha256", []))
    needed.update(evidence.get("path_roles", {}).get("preexisting_inputs", []))
    needed.update(evidence.get("path_roles", {}).get("preexisting_input_file", []))
    needed.update(evidence.get("path_roles", {}).get("preexisting_input_directory", []))
    path_bindings: dict[str, str] = {}
    for raw in source_values.values():
        if not isinstance(raw, str):
            continue
        normalized = static._normalize_path(raw)
        digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()
        if digest in needed:
            path_bindings[digest] = normalized
    unresolved = needed - set(path_bindings)
    if unresolved:
        raise Task148PolicyError("a policy path cannot be independently bound to frozen source")
    return {
        "index": index,
        "task_id": expected_id,
        "source_tree_sha256": policy["source_tree_sha256"],
        "policy": policy,
        "evidence": evidence,
        "policy_sha256": sha256_file(policy_path),
        "evidence_sha256": sha256_file(evidence_path),
        "case_map": case_map,
        "path_bindings": path_bindings,
        "source_audit": source_audit,
        "verifier_path": source_root / "tests/test_final_state.py",
        "initial_state_path": source_root / "environment/test_initial_state.py",
        "reference_path": source_root / "solution/solve.sh",
        "dockerfile_path": source_root / "environment/Dockerfile",
    }


def validate_runtime_config(config: dict[str, Any], runtime_root: Path | None = None) -> None:
    """Validate the frozen Task144 payload in host or mounted container config."""
    index = config.get("ordered_index")
    if index not in TASKS or config.get("schema") != "TASK148_TASK_ENV_CONFIG_V1":
        raise Task148PolicyError("Task148 runtime config identity/schema mismatch")
    task_namespace = "TASK148" if index == 138 else "TASK149"
    if (config.get("execution_namespace") != task_namespace
            or config.get("task_id") != TASKS[index]
            or config.get("task_role") != "PRIMARY_CANDIDATE"):
        raise Task148PolicyError("Task148 config is not bound to its frozen PRIMARY namespace")
    semantic = config.get("semantic_audit")
    if not isinstance(semantic, dict):
        raise Task148PolicyError("Task148 semantic policy payload is absent")
    policy, evidence = semantic.get("policy"), semantic.get("evidence")
    if not isinstance(policy, dict) or not isinstance(evidence, dict):
        raise Task148PolicyError("Task144 policy/evidence payload is malformed")
    if (policy.get("task_id") != TASKS[index]
            or policy.get("ordered_index") != index
            or evidence.get("task_id") != TASKS[index]
            or evidence.get("ordered_index") != index
            or policy.get("source_tree_sha256") != config.get("source", {}).get("tree_sha256")
            or evidence.get("source_tree_sha256") != config.get("source", {}).get("tree_sha256")):
        raise Task148PolicyError("Task144 policy/evidence identity differs from runtime config")
    if (semantic.get("policy_sha256") != semantic.get("policy_file_sha256")
            or semantic.get("evidence_sha256") != semantic.get("evidence_file_sha256")
            or not isinstance(semantic.get("policy_file_sha256"), str)
            or not isinstance(semantic.get("evidence_file_sha256"), str)
            or len(semantic["policy_file_sha256"]) != 64
            or len(semantic["evidence_file_sha256"]) != 64):
        raise Task148PolicyError("Task144 policy/evidence file identities are absent or inconsistent")
    if (config.get("verifier", {}).get("sha256") != policy.get("verifier", {}).get("source_sha256")
            or config.get("initial_state", {}).get("sha256")
            != policy.get("initial_state", {}).get("source_sha256")):
        raise Task148PolicyError("runtime test source identity differs from frozen Task144 policy")
    reference_source = evidence.get("reference")
    reference_config = config.get("reference")
    if (not isinstance(reference_source, Mapping)
            or not isinstance(reference_config, Mapping)
            or reference_config.get("sha256") != reference_source.get("source_sha256")):
        raise Task148PolicyError("runtime Reference identity differs from frozen Task144 evidence")
    cases = policy.get("verifier", {}).get("cases")
    if not isinstance(cases, list) or len(cases) != policy["verifier"].get("expanded_case_count"):
        raise Task148PolicyError("Task144 expanded verifier inventory is incomplete")
    case_map = build_case_map(policy)
    verifier = config.get("verifier", {})
    if (verifier.get("expected_case_count") != len(cases)
            or set(verifier.get("expected_case_id_sha256", [])) != set(case_map.values())
            or len(verifier.get("expected_case_id_sha256", [])) != len(case_map)):
        raise Task148PolicyError("runtime pytest identities differ from frozen Task144 policy")
    initial_ids = config.get("initial_state", {}).get("expected_case_id_sha256", [])
    if (len(initial_ids) != config.get("initial_state", {}).get("expected_case_count")
            or len(initial_ids) != len(set(initial_ids))):
        raise Task148PolicyError("Task144 initial-state pytest identity inventory is incomplete")
    if config.get("runtime_path_bindings") != semantic.get("path_bindings"):
        raise Task148PolicyError("Task148 path bindings differ from the audited policy")
    identity = config.get("container_identity")
    expected_capabilities = {
        "CapEff": "0x0", "CapPrm": "0x0", "CapInh": "0x0", "CapBnd": "0x0",
    }
    if (not isinstance(identity, dict) or type(identity.get("uid")) is not int
            or identity["uid"] < 0 or type(identity.get("gid")) is not int
            or identity["gid"] < 0 or identity.get("home") != "/home/user"
            or identity.get("capabilities") != []
            or identity.get("capability_masks") != expected_capabilities
            or identity.get("privilege_mode") != "container-default-no-capabilities"):
        raise Task148PolicyError("runtime identity must be image-derived and capability-free")
    if runtime_root is not None:
        policy_path = runtime_root / f"TASK144_INDEX{index}_SEMANTIC_POLICY_V1.json"
        evidence_path = runtime_root / f"TASK144_INDEX{index}_STATIC_COVERAGE_EVIDENCE_V1.json"
        if (not policy_path.is_file() or policy_path.is_symlink()
                or not evidence_path.is_file() or evidence_path.is_symlink()
                or sha256_file(policy_path) != semantic.get("policy_file_sha256")
                or sha256_file(evidence_path) != semantic.get("evidence_file_sha256")
                or json.loads(policy_path.read_text(encoding="utf-8")) != policy
                or json.loads(evidence_path.read_text(encoding="utf-8")) != evidence):
            raise Task148PolicyError("mounted Task144 policy/evidence bytes differ from bound config")


def runtime_path_bundle(config: dict[str, Any]) -> dict[str, Any]:
    """Project the frozen runtime config into the small path-observer contract."""
    semantic = config.get("semantic_audit")
    if not isinstance(semantic, dict):
        raise Task148PolicyError("Task144 semantic payload is absent")
    return {
        "index": config.get("ordered_index"),
        "policy": semantic.get("policy"),
        "evidence": semantic.get("evidence"),
        "path_bindings": config.get("runtime_path_bindings"),
    }


def validate_runtime_sources(config: dict[str, Any], verifier_path: Path, *, phase: str,
                             reference_path: Path | None) -> dict[str, Any]:
    """Check only sources visible to a phase; the Reference never enters Pristine."""
    validate_runtime_config(config, verifier_path.parents[1] / "task137")
    if phase not in {"pristine", "reference"}:
        raise Task148PolicyError("unsupported runtime source-check phase")
    if (verifier_path.is_symlink() or not verifier_path.is_file()
            or sha256_file(verifier_path) != config["verifier"]["sha256"]):
        raise Task148PolicyError("mounted frozen Verifier identity mismatch")
    initial_path = verifier_path.parents[1] / "task137" / "test_initial_state.py"
    if (initial_path.is_symlink() or not initial_path.is_file()
            or sha256_file(initial_path) != config["initial_state"]["sha256"]):
        raise Task148PolicyError("mounted frozen initial-state test identity mismatch")
    reference_read = False
    reference_root = Path("/task137-reference")
    if phase == "pristine":
        if reference_path is not None or os.path.lexists(reference_root):
            raise Task148PolicyError("Pristine must not expose or read the Reference mount")
    else:
        if (reference_path is None or reference_path != reference_root / "solve.sh"
                or reference_path.is_symlink() or not reference_path.is_file()
                or not os.access(reference_path, os.R_OK)
                or sha256_file(reference_path) != config["reference"]["sha256"]):
            raise Task148PolicyError("Reference source is absent, unreadable, or mismatched")
        reference_read = True
    return {"status": "PASS", "phase": phase, "verifier_source_read": True,
            "initial_state_source_read": True, "reference_source_read": reference_read}


def observe_output_state(bundle: dict[str, Any]) -> dict[str, Any]:
    """Read only paths declared by the frozen policy; expose no raw path names."""
    if bundle.get("schema") == "TASK148_TASK_ENV_CONFIG_V1":
        bundle = runtime_path_bundle(bundle)
    policy, evidence = bundle["policy"], bundle["evidence"]
    bindings = bundle["path_bindings"]
    initial = policy.get("initial_state", {})
    outputs = set(initial.get("required_absent_task_output_path_sha256", []))
    if not outputs:
        raise Task148PolicyError("frozen Pristine output inventory is absent")
    declared_reference_outputs = set(evidence.get("reference", {}).get("output_path_sha256", []))
    if not outputs.issubset(declared_reference_outputs):
        raise Task148PolicyError("Pristine absence inventory is not a subset of frozen Reference outputs")
    output_states = {}
    for digest in outputs:
        if digest not in bindings:
            raise Task148PolicyError("frozen Pristine output has no source-bound path")
        path = Path(bindings[digest])
        if path.is_symlink():
            return {"status": "INVALID", "reason": "declared output is a symlink"}
        output_states[digest] = "PRESENT" if path.exists() else "ABSENT"
    if any(value != "ABSENT" for value in output_states.values()):
        return {"status": "INVALID", "reason": "declared task output exists before phase"}

    required = set(initial.get("required_preexisting_path_sha256", []))
    role_inputs = set(evidence.get("path_roles", {}).get("preexisting_inputs", []))
    role_inputs.update(evidence.get("path_roles", {}).get("preexisting_input_file", []))
    role_inputs.update(evidence.get("path_roles", {}).get("preexisting_input_directory", []))
    if required != role_inputs:
        raise Task148PolicyError("preexisting-input inventory differs from frozen path roles")
    if not required or not required.issubset(bindings):
        raise Task148PolicyError("frozen preexisting input inventory is absent or unbound")
    preexisting = {}
    for digest in required:
        path = Path(bindings[digest])
        preexisting[digest] = (
            "PRESENT" if path.exists() and not path.is_symlink() else "INVALID"
        )
    if any(state != "PRESENT" for state in preexisting.values()):
        return {"status": "INVALID", "reason": "frozen preexisting input is absent or symlinked"}

    if bundle["index"] == 139:
        input_files = evidence["path_roles"].get("preexisting_input_file", [])
        input_dirs = evidence["path_roles"].get("preexisting_input_directory", [])
        if len(input_files) != 1 or len(input_dirs) != 1:
            raise Task148PolicyError("index139 conditional inventory is ambiguous")
        input_path = Path(bindings[input_files[0]])
        directory = Path(bindings[input_dirs[0]])
        if input_path.is_symlink() or not input_path.is_file() or directory.is_symlink() or not directory.is_dir():
            return {"status": "INVALID", "reason": "frozen initial input file or directory is invalid"}
        output_paths = {Path(bindings[digest]) for digest in outputs}
        unexpected_csv = any(
            entry.suffix.casefold() == ".csv" and entry not in output_paths and entry != input_path
            for entry in directory.iterdir()
        )
        return {
            "status": "PASS" if not unexpected_csv else "INVALID",
            "directory_state": "PRESENT_WITHOUT_REFERENCE_ARTIFACTS",
            "output_states": output_states,
            "preexisting_states": preexisting,
            "source_input_present": True,
            "declared_output_absent": True,
            "unexpected_csv_present": unexpected_csv,
        }
    return {"status": "PASS", "directory_state": "NOT_CONDITIONAL",
            "output_states": output_states, "preexisting_states": preexisting}
