"""Protocol171 frozen TASK04 scientific runtime environment contract.

This module is stdlib-only.  It mechanically reads the last validated
Protocol167 LR-LOW launcher without executing it, then compares its trainer
environment with the future Protocol170 V5 launcher's environment.
"""

from __future__ import annotations

import hashlib
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any


TASK04_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task04_grpo_lr_20260929_build01")
TASK03_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task03_grpo_length_20260928_build04")
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
EVIDENCE_REL = Path("docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01")
REFERENCE_RUNNER_REL = EVIDENCE_REL / "runner/launch_task04_lr_low_recovery167.sh"
BOOTSTRAP_REL = EVIDENCE_REL / "runtime/task04_train_bootstrap.py"
TRAINER_REL = Path("runtime/turn_credit_pilot_train.py")
PYTHONPATH_SUFFIX = (
    TASK03_ROOT / "runtime",
    TASK03_ROOT / "runtime/terminal_overlay",
    Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train"),
    Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts"),
    Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts"),
    Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src"),
    Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train"),
    Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym"),
)
EXPECTED_ENV = {
    "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
    "PYTHONUNBUFFERED": "1",
    "TASK04_LR_ARM": "LR-LOW",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _assignment(source: str, name: str, *, exported: bool = False) -> str:
    prefix = "export " if exported else ""
    match = re.search(rf"(?m)^{re.escape(prefix + name)}=([^\n]+)$", source)
    if match is None:
        raise ValueError(f"frozen Protocol167 runner lacks {prefix}{name}= assignment")
    value = match.group(1).strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    return value


def _expand_reference(value: str, substitutions: dict[str, str]) -> str:
    expanded = value
    for token, replacement in substitutions.items():
        expanded = expanded.replace(token, replacement)
    if "$" in expanded:
        raise ValueError(f"unresolved shell variable in frozen runtime contract: {expanded}")
    return expanded


def build_trainer_environment(base_environment: Mapping[str, str], *, bundle_root: Path) -> dict[str, str]:
    """Build the future trainer env with the exact frozen Protocol167 paths."""
    bundle = bundle_root.resolve(strict=True)
    evidence_runtime = bundle / EVIDENCE_REL / "runtime"
    pythonpath = (evidence_runtime, *PYTHONPATH_SUFFIX)
    env = dict(base_environment)
    env.update(EXPECTED_ENV)
    env["TASK03_TRAINER_SOURCE"] = str(TASK03_ROOT / TRAINER_REL)
    env["PYTHONPATH"] = os.pathsep.join(str(path) for path in pythonpath)
    return env


def build_runtime_environment_diff(repo_root: Path, bundle_root: Path) -> dict[str, Any]:
    """Return an exact, machine-readable comparison against Protocol167."""
    repo = repo_root.resolve(strict=True)
    bundle = bundle_root.resolve(strict=True)
    reference_runner = repo / "docs/evidence/formal_v23_weekly_task04_grpo_lr_20260929_build01/runner/launch_task04_lr_low_recovery167.sh"
    source = reference_runner.read_text(encoding="utf-8")

    old_bundle = Path(_assignment(source, "BUNDLE"))
    old_evidence = old_bundle / EVIDENCE_REL
    old_task03 = Path(_assignment(source, "TASK03_ROOT"))
    old_trainer_value = _expand_reference(
        _assignment(source, "TRAINER"), {"$TASK03_ROOT": str(old_task03)}
    )
    old_trainer = Path(old_trainer_value)
    old_root = Path(_assignment(source, "ROOT"))
    old_python = Path(_assignment(source, "PYTHON"))
    substitutions = {
        "$EVIDENCE": str(old_evidence),
        "$TASK03_ROOT": str(old_task03),
        "$TRAINER": str(old_trainer),
        "$ROOT": str(old_root),
    }
    ref_pythonpath_raw = _assignment(source, "PYTHONPATH", exported=True)
    ref_pythonpath = _expand_reference(ref_pythonpath_raw, substitutions).split(":")
    reference = {
        "pinned_python_executable": str(old_python),
        "working_directory": str(old_root),
        "bootstrap_path": str(old_evidence / "runtime/task04_train_bootstrap.py"),
        "trainer_source": str(old_trainer),
        "environment": {
            "PYTHONPATH": ref_pythonpath,
            "PYTORCH_CUDA_ALLOC_CONF": _expand_reference(_assignment(source, "PYTORCH_CUDA_ALLOC_CONF", exported=True), substitutions),
            "PYTHONUNBUFFERED": _expand_reference(_assignment(source, "PYTHONUNBUFFERED", exported=True), substitutions),
            "TASK03_TRAINER_SOURCE": _expand_reference(_assignment(source, "TASK03_TRAINER_SOURCE", exported=True), substitutions),
            "TASK04_LR_ARM": _expand_reference(_assignment(source, "TASK04_LR_ARM", exported=True), substitutions),
        },
        "runner_sha256": _sha256(reference_runner),
        "bootstrap_sha256": _sha256(repo / BOOTSTRAP_REL),
    }

    v5_evidence = bundle / EVIDENCE_REL
    v5_env = {
        "PYTHONPATH": [str(v5_evidence / "runtime"), *(str(path) for path in PYTHONPATH_SUFFIX)],
        **EXPECTED_ENV,
        "TASK03_TRAINER_SOURCE": str(TASK03_ROOT / TRAINER_REL),
    }
    v5 = {
        "pinned_python_executable": str(PYTHON),
        "working_directory": str(TASK04_ROOT),
        "bootstrap_path": str(bundle / BOOTSTRAP_REL),
        "bootstrap_sha256": _sha256(bundle / BOOTSTRAP_REL),
        "trainer_source": str(TASK03_ROOT / TRAINER_REL),
        "environment": v5_env,
        "transport_only_environment": ["TASK04_AUTH_SHA256"],
        "pythonpath_order_preserved": True,
        "framework_or_source_checkout_added": False,
    }

    def normalize_bundle_entry(value: str, root: Path) -> str:
        prefix = str(root / EVIDENCE_REL / "runtime")
        return "<TASK04_BUNDLE>/" + (EVIDENCE_REL / "runtime").as_posix() if value == prefix else value

    normalized_reference_path = [normalize_bundle_entry(item, old_bundle) for item in reference["environment"]["PYTHONPATH"]]
    normalized_v5_path = [normalize_bundle_entry(item, bundle) for item in v5_env["PYTHONPATH"]]
    reference_normalized = {
        "pinned_python_executable": reference["pinned_python_executable"],
        "working_directory": reference["working_directory"],
        "bootstrap_path": "<TASK04_BUNDLE>/" + BOOTSTRAP_REL.as_posix(),
        "bootstrap_sha256": reference["bootstrap_sha256"],
        "trainer_source": reference["trainer_source"],
        "environment": {**reference["environment"], "PYTHONPATH": normalized_reference_path},
    }
    v5_normalized = {
        "pinned_python_executable": v5["pinned_python_executable"],
        "working_directory": v5["working_directory"],
        "bootstrap_path": "<TASK04_BUNDLE>/" + BOOTSTRAP_REL.as_posix(),
        "bootstrap_sha256": v5["bootstrap_sha256"],
        "trainer_source": v5["trainer_source"],
        "environment": {**v5_env, "PYTHONPATH": normalized_v5_path},
    }
    differences = []
    for key in ("pinned_python_executable", "working_directory", "bootstrap_path", "bootstrap_sha256", "trainer_source"):
        if reference_normalized[key] != v5_normalized[key]:
            differences.append({"field": key, "reference": reference_normalized[key], "v5": v5_normalized[key]})
    for key in sorted(reference_normalized["environment"]):
        left = reference_normalized["environment"][key]
        right = v5_normalized["environment"][key]
        if left != right:
            differences.append({"field": f"environment.{key}", "reference": left, "v5": right})

    return {
        "status": "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_PARITY_PASS" if not differences else "TASK04_RECOVERY171_RUNTIME_ENVIRONMENT_PARITY_BLOCKED",
        "reference_protocol": 167,
        "v5_protocol": 171,
        "reference_launcher": REFERENCE_RUNNER_REL.as_posix(),
        "reference_runner_sha256": reference["runner_sha256"],
        "normalized_reference": reference_normalized,
        "normalized_v5": v5_normalized,
        "differences": differences,
        "only_allowed_bundle_root_relocation": not differences,
        "pythonpath_entry_count": len(v5_env["PYTHONPATH"]),
        "pythonpath_order_preserved": normalized_reference_path == normalized_v5_path,
        "transport_only_additions_allowed": ["TASK04_AUTH_SHA256"],
        "trainer_environment_builder": "task04_lr_low_recovery171_runtime_env.build_trainer_environment",
    }
