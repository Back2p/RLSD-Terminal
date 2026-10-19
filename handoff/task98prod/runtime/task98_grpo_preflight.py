#!/usr/bin/env python3
"""Task98 production GRPO preflight bound to the frozen Task86 recipe/data.

This module is read-only: it verifies the already frozen TRAIN10 parquet,
DEV40 manifest, model receipts, source/runtime identity and live resources. It
does not create claims, output roots, models, Ray clusters, or model calls.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path("/mnt/data/ywj")
TASK98_ROOT = ROOT / "task98_prod_expanded_sft_grpo_20261020"
ATTEMPTS_ROOT = TASK98_ROOT / "attempts"
ATTEMPT_ROOT = ATTEMPTS_ROOT / os.environ.get("TASK98_ATTEMPT_ID", "attempt-01")
RUN_ROOT = ATTEMPT_ROOT / "grpo"
MODEL_ROOT = ATTEMPT_ROOT / "models/m2_prime"
BUNDLE_ROOT = ROOT / "task98_prod_grpo_bundle_attempt-01"
PRODUCTION_OPERATION_ROOT = ROOT / "task98_prod_grpo_operation_attempt-01"

TASK86_ROOT = ROOT / "task86_sft_grpo_20261018"
TASK98R_SOURCE_ROOT = ROOT / "task98r_production_integration_20261019/source/handoff/task98r"
N20_ROOT = ROOT / "formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927"
TRAIN_ROOT = N20_ROOT
RUNTIME_ROOT = ROOT / "rlsd_terminal_runtime08"
PINNED_PYTHON = RUNTIME_ROOT / "venv/bin/python"
N20_EXEC_ROOT = N20_ROOT / "runtime/n20_exec"
N20_TRAINER = N20_EXEC_ROOT / "turn_credit_pilot_train.py"
N20_TERMIGEN_ADAPTER = N20_EXEC_ROOT / "n20_termigen_adapter.py"
SKYRL_MONOREPO = RUNTIME_ROOT / "tmp/skyrl-upstream"
SKYRL_TRAIN_ROOT = SKYRL_MONOREPO / "skyrl-train"
SKYRL_GYM_ROOT = SKYRL_MONOREPO / "skyrl-gym"
ROW_ALIGNMENT_SKYRL_ROOT = ROOT / "task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train"
TERMINAL_RLSD_OVERLAY = N20_EXEC_ROOT / "terminal_rlsd_diag_overlay_20260928_v1"
EXECUTION_SCRIPTS_ROOT = ROOT / "formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts"
RUNTIME_OVERLAY_SCRIPTS_ROOT = ROOT / "formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts"
MODEL_FREE_RUNTIME_SRC_ROOT = ROOT / "formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src"

TRAIN_PARQUET = TASK86_ROOT / "data/grpo_train10_schedule_seed17_recovery03.parquet"
SCHEDULE_MANIFEST = TASK86_ROOT / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
SPLIT_MANIFEST = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
DEV40_MANIFEST = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
FROZEN_GRPO_BASE = Path(__file__).resolve().parents[1] / "config/task86_frozen_grpo_base.json"
SCIENCE_CONFIG = Path(__file__).resolve().parents[1] / "config/task98_prod_science.json"

M0_ROOT = ROOT / "task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17"
M0_RECEIPT = M0_ROOT.parent / "TASK83_MERGE_RECOVERY_RECEIPT_V2.json"
M0_CONFIG = M0_ROOT / "config.json"
EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
    "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
    "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
    "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
    "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)

EXPECTED = {
    "schedule_file": "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94",
    "schedule_canonical": "43553bc1181a20fc638b754113db4a196b37e01fc054e2a1017e1e8ac374621d",
    "train_parquet": "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c",
    "dev40_manifest": "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4",
    "split_manifest": "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e",
    "n20_trainer": "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915",
    "n20_adapter": "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051",
    "skyrl_commit": "fc591709e31e215c0147db748cb03208bb1c9e8b",
    "python": "3.12.14",
    "python_binary": "f7c6210eb40fadcd3c2889dddd24a15fc2c9f926aec5a03bf9da66e12d581526",
    "python_distribution_fingerprint": "881b318570951348ba43f99f1f13cdc9a32ed439d3af6d06f9bf2edc3d942c35",
    "python_distributions": 176,
}

SKYRL_OVERLAY_FILE_HASHES = {
    "skyrl_train/config/ppo_base_config.yaml": "84b359a0f711ada28331f336e3891551997cdeb02e1667caf51b39d79ddca59d",
    "skyrl_train/dataset/replay_buffer.py": "1439f92c0f9a72dc5c134f54d47f705f674cc4d4a085525823398d2226e9a178",
    "skyrl_train/trainer.py": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
    "skyrl_train/training_batch.py": "46e9ed973b134f94885c16b52806b0daf001f8cf59e0aa892ce1bef7128a5c3d",
    "skyrl_train/workers/worker.py": "5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477",
    "skyrl_train/workers/worker_utils.py": "d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce",
}
SKYRL_SELECTED_HASHES = {
    **SKYRL_OVERLAY_FILE_HASHES,
    "skyrl_train/workers/worker.py": "98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4",
    "skyrl_train/training_batch.py": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "skyrl_train/utils/ppo_utils.py": "81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df",
    "skyrl_train/generators/utils.py": "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
    "skyrl_train/generators/skyrl_gym_generator.py": "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
}

PYTHONPATH_ENV_ROOTS = [
    TERMINAL_RLSD_OVERLAY,
    ROW_ALIGNMENT_SKYRL_ROOT,
    EXECUTION_SCRIPTS_ROOT,
    RUNTIME_OVERLAY_SCRIPTS_ROOT,
    MODEL_FREE_RUNTIME_SRC_ROOT,
    N20_EXEC_ROOT,
    SKYRL_TRAIN_ROOT,
    SKYRL_GYM_ROOT,
]

# Ray adds its bundled ``thirdparty_files`` directory to worker ``sys.path``.
# Those vendored metadata entries are not installed distributions in the
# pinned runtime and must not perturb the frozen environment fingerprint.
# Keep the identity inventory rooted in the venv plus the two intentional
# editable SkyRL source roots, independent of Ray's worker-only path additions.
PINNED_PYTHON_DISTRIBUTION_ROOTS = (
    RUNTIME_ROOT / "venv/lib/python3.12/site-packages",
    SKYRL_TRAIN_ROOT,
    SKYRL_GYM_ROOT,
)

DISK_BASE_RESERVE = 128 * 1024**3
DISK_EVAL_RESERVE = 80 * 1024**3
DISK_GUARD = 64 * 1024**3
EXPECTED_MODEL_BYTES = 16_397_432_912
DISK_REQUIRED_MINIMUM = DISK_BASE_RESERVE + 3 * EXPECTED_MODEL_BYTES + DISK_EVAL_RESERVE + DISK_GUARD

# Populated only after the Task98 M2-prime merge receipt and live tree have been
# independently verified. These values are then sealed into the GRPO plan and
# inherited by Ray children; they are never accepted from a user-supplied CLI.
M2_TREE_SHA256: str | None = None
M2_CONFIG_SHA256: str | None = None
M2_TREE_BYTES: int | None = None


class PreflightError(RuntimeError):
    pass


def configure_attempt_root(attempt_root: Path) -> None:
    """Bind every output to one fresh attempt-01..03 namespace."""
    global ATTEMPT_ROOT, RUN_ROOT, MODEL_ROOT, BUNDLE_ROOT, PRODUCTION_OPERATION_ROOT
    candidate = Path(attempt_root)
    if not candidate.is_absolute() or candidate.is_symlink():
        raise PreflightError("Task98 attempt root must be an absolute non-symlink path")
    if candidate.name not in {f"attempt-{index:02d}" for index in range(1, 4)}:
        raise PreflightError("Task98 attempt must be attempt-01..03")
    if candidate.resolve(strict=False) != (ATTEMPTS_ROOT / candidate.name).resolve(strict=False):
        raise PreflightError("Task98 attempt root escaped the frozen attempts namespace")
    ATTEMPT_ROOT = candidate
    RUN_ROOT = candidate / "grpo"
    MODEL_ROOT = candidate / "models/m2_prime"
    BUNDLE_ROOT = ROOT / f"task98_prod_grpo_bundle_{candidate.name}"
    PRODUCTION_OPERATION_ROOT = ROOT / f"task98_prod_grpo_operation_{candidate.name}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical_sha(value: Any) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _tree_rows(root: Path) -> list[dict[str, Any]]:
    if root.is_symlink() or not root.is_dir():
        raise PreflightError(f"model tree is absent or indirect: {root}")
    rows: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise PreflightError(f"symlink in model tree: {path}")
        if path.is_file():
            rows.append({"path": path.relative_to(root).as_posix(),
                         "size_bytes": path.stat().st_size, "sha256": sha256_file(path)})
    if not rows:
        raise PreflightError(f"empty model tree: {root}")
    return rows


def task98_merged_tree_inventory(root: Path) -> tuple[list[dict[str, Any]], int, str]:
    rows = _tree_rows(root)
    total = sum(int(row["size_bytes"]) for row in rows)
    # Keep the hash contract identical to task98_provenance.artifact_tree_identity,
    # which is the producer used by the SFT merge receipt. A second textual
    # encoding here made every valid M2' receipt fail GRPO preflight.
    return rows, total, _canonical_sha(rows)


def _task98_input_sha256(row: dict[str, Any]) -> str:
    extra = dict(row.get("extra_info") or {})
    extra.pop("schedule_update", None)
    extra.pop("pilot_schedule_row", None)
    payload = {"prompt": row.get("prompt"), "env_class": row.get("env_class"),
               "reward_spec": row.get("reward_spec"), "extra_info": extra}
    return _canonical_sha(payload)


def _read_train_rows() -> list[dict[str, Any]]:
    try:
        import pyarrow.parquet as pq
    except Exception as exc:
        raise PreflightError(f"pinned Python cannot import pyarrow: {exc}") from exc
    return pq.read_table(TRAIN_PARQUET).to_pylist()


def _verify_train_schedule() -> dict[str, Any]:
    if sha256_file(SCHEDULE_MANIFEST) != EXPECTED["schedule_file"]:
        raise PreflightError("frozen Task86 schedule file SHA256 changed")
    if sha256_file(TRAIN_PARQUET) != EXPECTED["train_parquet"]:
        raise PreflightError("frozen Task86 TRAIN parquet SHA256 changed")
    if sha256_file(SPLIT_MANIFEST) != EXPECTED["split_manifest"]:
        raise PreflightError("frozen Task86 split manifest SHA256 changed")
    if sha256_file(DEV40_MANIFEST) != EXPECTED["dev40_manifest"]:
        raise PreflightError("frozen DEV40 manifest SHA256 changed")
    manifest = json.loads(SCHEDULE_MANIFEST.read_text(encoding="utf-8"))
    body = {key: value for key, value in manifest.items() if key != "canonical_sha256"}
    canonical = _canonical_sha(body)
    if manifest.get("canonical_sha256") != EXPECTED["schedule_canonical"] or canonical != EXPECTED["schedule_canonical"]:
        raise PreflightError("frozen Task86 schedule canonical digest changed")
    if len(manifest.get("entries", [])) != 20 or manifest.get("derived_parquet_sha256") != EXPECTED["train_parquet"]:
        raise PreflightError("frozen Task86 schedule no longer describes exactly 20 parquet rows")
    rows = _read_train_rows()
    if len(rows) != 20:
        raise PreflightError("frozen GRPO parquet no longer contains 20 prompt rows")
    entry_ids = [str(item["task_id"]) for item in manifest["entries"]]
    row_ids: list[str] = []
    update_groups: dict[int, list[str]] = {index: [] for index in range(1, 6)}
    sif_bindings: dict[str, str] = {}
    for index, (row, entry) in enumerate(zip(rows, manifest["entries"])):
        extra = row.get("extra_info") or {}
        task_id = str(extra.get("task_id", ""))
        update = int(extra.get("schedule_update", -1))
        sif_path = str(extra.get("sif_path", ""))
        sif_sha = str(extra.get("sif_sha256", ""))
        if task_id != str(entry.get("task_id")) or update != int(entry.get("update", -2)):
            raise PreflightError(f"Task98 TRAIN row order/update differs from schedule at row {index}")
        if int(entry.get("row_index", -1)) != index or int(entry.get("rollouts", -1)) != 4:
            raise PreflightError(f"Task98 TRAIN schedule row contract differs at row {index}")
        if extra.get("pilot_schedule_row") != index or row.get("env_class") != "termigen_formal_v23_h8_screen":
            raise PreflightError(f"Task98 TRAIN row source/environment differs at row {index}")
        if _task98_input_sha256(row) != entry.get("task_input_sha256"):
            raise PreflightError(f"Task98 TRAIN prompt/environment input hash mismatch at row {index}")
        if sif_path != str(entry.get("sif_path")) or sif_sha != str(entry.get("sif_sha256")):
            raise PreflightError(f"Task98 TRAIN SIF binding mismatch at row {index}")
        if not sif_path or len(sif_sha) != 64:
            raise PreflightError(f"Task98 TRAIN SIF binding malformed at row {index}")
        row_ids.append(task_id)
        update_groups[update].append(task_id)
        previous = sif_bindings.setdefault(sif_path, sif_sha)
        if previous != sif_sha:
            raise PreflightError("one frozen TRAIN SIF path has multiple hashes")
    if row_ids != entry_ids or len(set(row_ids)) != 10:
        raise PreflightError("Task98 frozen GRPO task order/10-task coverage mismatch")
    if set(update_groups) != set(range(1, 6)) or any(len(update_groups[index]) != 4 for index in range(1, 6)):
        raise PreflightError("Task98 frozen GRPO schedule must have four tasks for each of five updates")
    if any(len(set(update_groups[index])) != 4 for index in range(1, 6)):
        raise PreflightError("Task98 GRPO update contains repeated task IDs")
    split = json.loads(SPLIT_MANIFEST.read_text(encoding="utf-8"))
    heldout = set(map(str, split.get("heldout_eval_task_ids", [])))
    if len(heldout) != 10 or set(row_ids) & heldout:
        raise PreflightError("Task98 TRAIN10 and frozen DEV10 are not disjoint")
    missing = [path for path in sif_bindings if not Path(path).is_file() or Path(path).is_symlink()]
    if missing:
        raise PreflightError(f"frozen Task98 TRAIN environment SIF is missing/indirect: {missing}")
    bad = [path for path, digest in sif_bindings.items() if sha256_file(Path(path)) != digest]
    if bad:
        raise PreflightError(f"frozen Task98 TRAIN environment SIF SHA mismatch: {bad}")
    return {"schedule_file_sha256": EXPECTED["schedule_file"],
            "schedule_canonical_sha256": canonical,
            "train_parquet_sha256": EXPECTED["train_parquet"],
            "row_count": len(rows), "task_ids_in_order": row_ids,
            "task_count": len(set(row_ids)), "updates": 5,
            "rollouts_per_task": 4, "rollouts": 80,
            "train_dev_disjoint": True,
            "dev40_manifest_sha256": EXPECTED["dev40_manifest"],
            "dev_split_manifest_sha256": EXPECTED["split_manifest"],
            "dev_task_count": len(heldout),
            "sif_count": len(sif_bindings), "sif_sha256_verified": True}


def _python_environment() -> dict[str, Any]:
    executable = Path(sys.executable).resolve(strict=True)
    rows = []
    for dist in importlib.metadata.distributions(
            path=[str(root) for root in PINNED_PYTHON_DISTRIBUTION_ROOTS]):
        name = dist.metadata.get("Name", "")
        if not name:
            continue
        metadata = dist.read_text("METADATA") or ""
        record = dist.read_text("RECORD") or ""
        rows.append({"name": name.lower().replace("_", "-"), "version": dist.version,
                     "metadata_sha256": hashlib.sha256(metadata.encode()).hexdigest(),
                     "record_sha256": hashlib.sha256(record.encode()).hexdigest() if record else None})
    rows.sort(key=lambda item: (item["name"], item["version"], item["metadata_sha256"]))
    return {"python_version": platform.python_version(), "sys_executable": sys.executable,
            "executable_sha256": sha256_file(executable),
            "distribution_count": len(rows),
            "distribution_fingerprint_sha256": _canonical_sha(rows),
            "versions": {name: importlib.metadata.version(name) for name in
                         ("torch", "transformers", "ray", "vllm", "peft", "pyarrow")}}


def verify_sources() -> dict[str, Any]:
    if sys.executable != str(PINNED_PYTHON) or not PINNED_PYTHON.is_file():
        raise PreflightError(f"Task98 requires pinned Python: expected={PINNED_PYTHON}, actual={sys.executable}")
    python = _python_environment()
    if (python["python_version"], python["executable_sha256"], python["distribution_count"],
            python["distribution_fingerprint_sha256"]) != (
            EXPECTED["python"], EXPECTED["python_binary"], EXPECTED["python_distributions"],
            EXPECTED["python_distribution_fingerprint"]):
        raise PreflightError("Task98 pinned Python 3.12.14 runtime identity changed")
    trainer_sha = sha256_file(N20_TRAINER)
    adapter_sha = sha256_file(N20_TERMIGEN_ADAPTER)
    if (trainer_sha, adapter_sha) != (EXPECTED["n20_trainer"], EXPECTED["n20_adapter"]):
        raise PreflightError("frozen Task83 trainer/TermiGen adapter source SHA changed")
    head = subprocess.check_output(["git", "-C", str(SKYRL_MONOREPO), "rev-parse", "HEAD"], text=True).strip()
    if head != EXPECTED["skyrl_commit"]:
        raise PreflightError("frozen SkyRL base commit changed")
    imported = {name: sha256_file(ROW_ALIGNMENT_SKYRL_ROOT / name) for name in SKYRL_SELECTED_HASHES}
    if imported != SKYRL_SELECTED_HASHES:
        raise PreflightError("actual first-selected SkyRL sources differ from frozen N20 runtime")
    overlay = {name: sha256_file(SKYRL_TRAIN_ROOT / name) for name in SKYRL_OVERLAY_FILE_HASHES}
    if overlay != SKYRL_OVERLAY_FILE_HASHES:
        raise PreflightError("SkyRL operational overlay source bytes changed")
    modified_raw = subprocess.check_output(["git", "-C", str(SKYRL_MONOREPO), "status", "--porcelain", "--untracked-files=no"], text=True)
    changed = {line[3:]: line[:2] for line in modified_raw.splitlines() if len(line) >= 4}
    expected_changed = {f"skyrl-train/{name}": " M" for name in SKYRL_OVERLAY_FILE_HASHES}
    if changed != expected_changed:
        raise PreflightError("SkyRL working-tree patch set differs from frozen overlay inventory")
    patch = subprocess.check_output([
        "bash", "-lc", "git -C " + str(SKYRL_MONOREPO) +
        " diff --binary -- skyrl-train/skyrl_train/config/ppo_base_config.yaml "
        "skyrl-train/skyrl_train/dataset/replay_buffer.py skyrl-train/skyrl_train/trainer.py "
        "skyrl-train/skyrl_train/training_batch.py skyrl-train/skyrl_train/workers/worker.py "
        "skyrl-train/skyrl_train/workers/worker_utils.py | sha256sum"], text=True).split()[0]
    expected_patch = "3c5fcf428c672e4f87fb4680a6ba62b7ba2c202f188884cba5df18a86208c31e"
    if patch != expected_patch:
        raise PreflightError("frozen SkyRL overlay patch hash changed")
    missing = [str(path) for path in PYTHONPATH_ENV_ROOTS if not path.is_dir()]
    if missing:
        raise PreflightError(f"frozen runtime import roots are absent: {missing}")
    return {"n20_trainer_sha256": trainer_sha,
            "n20_adapter_sha256": adapter_sha,
            "skyrl_commit": head,
            "skyrl_overlay_patch_sha256": patch,
            "skyrl_runtime_overlay_file_hashes": overlay,
            "skyrl_import_selected_file_hashes": imported,
            "python_environment": python,
            "pythonpath_environment_order": [str(path) for path in PYTHONPATH_ENV_ROOTS],
            "import_precedence_order": [str(N20_EXEC_ROOT), *[str(path) for path in PYTHONPATH_ENV_ROOTS]],
            "source_tree_sha256": {
                "task83_trainer": trainer_sha,
                "task83_termigen_adapter": adapter_sha,
                "skyrl_import_selected": _canonical_sha(imported),
                "skyrl_overlay": _canonical_sha(overlay)},
            "reference_model_initialization": "Task83 Trainer initializes policy and reference from resolved trainer.policy.model.path; Task98 config binds that to verified M2-prime."}


def _verify_m2_prime() -> dict[str, Any]:
    global M2_TREE_SHA256, M2_CONFIG_SHA256, M2_TREE_BYTES
    if MODEL_ROOT.is_symlink() or not MODEL_ROOT.is_dir():
        raise PreflightError("Task98 M2-prime model tree is missing or indirect")
    receipt_path = ATTEMPT_ROOT / "TASK98_M2_PRIME_MERGE_RECEIPT.json"
    if receipt_path.is_symlink() or not receipt_path.is_file():
        raise PreflightError("Task98 M2-prime merge receipt is missing")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    if receipt.get("status") != "TASK98_M2_PRIME_MERGE_COMPLETE":
        raise PreflightError("Task98 M2-prime merge receipt is not complete")
    if receipt.get("base_model_tree_sha256") != "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db":
        raise PreflightError("Task98 M2-prime receipt is not rooted in frozen M0")
    rows, total, tree_sha = task98_merged_tree_inventory(MODEL_ROOT)
    if (tree_sha, total, len(rows)) != (receipt.get("m2prime_tree_sha256"),
                                        int(receipt.get("m2prime_bytes", -1)),
                                        len(receipt.get("m2prime_files", []))):
        raise PreflightError("Task98 M2-prime live tree differs from sealed merge receipt")
    if receipt.get("m2prime_model_root") != str(MODEL_ROOT.resolve(strict=True)):
        raise PreflightError("Task98 M2-prime receipt model path mismatch")
    config_path = MODEL_ROOT / "config.json"
    config_sha = sha256_file(config_path)
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3" or config_sha != receipt.get("m2prime_config_sha256"):
        raise PreflightError("Task98 M2-prime config identity/model_type mismatch")
    sft_receipt_path = ATTEMPT_ROOT / "sft/TASK98_SFT_RECEIPT.json"
    if sft_receipt_path.is_symlink() or not sft_receipt_path.is_file():
        raise PreflightError("Task98 M2-prime receipt references an absent SFT completion receipt")
    sft_receipt = json.loads(sft_receipt_path.read_text(encoding="utf-8"))
    if _canonical_sha(sft_receipt) != receipt.get("sft_receipt_sha256"):
        raise PreflightError("Task98 M2-prime receipt does not bind the actual SFT completion receipt")
    if sft_receipt.get("status") != "TASK98_SFT_COMPLETE":
        raise PreflightError("Task98 M2-prime input is not a completed Task98 SFT artifact")
    M2_TREE_SHA256, M2_CONFIG_SHA256, M2_TREE_BYTES = tree_sha, config_sha, total
    return {"model_root": str(MODEL_ROOT.resolve()), "model_tree_sha256": tree_sha,
            "model_tree_bytes": total, "model_file_count": len(rows),
            "model_config_sha256": config_sha,
            "merge_receipt_path": str(receipt_path.resolve()),
            "merge_receipt_sha256": sha256_file(receipt_path),
            "sft_adapter_inventory_sha256": receipt.get("adapter_tree_sha256"),
            "files": rows, "receipt": receipt}


def verify_frozen_inputs() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    schedule = _verify_train_schedule()
    src = verify_sources()
    model = _verify_m2_prime()
    from task98_grpo_config import BASE_CONFIG, BASE_CONFIG_SHA256, resolve_config
    if sha256_file(BASE_CONFIG) != BASE_CONFIG_SHA256:
        raise PreflightError("frozen Task86 GRPO base configuration SHA mismatch")
    base = json.loads(BASE_CONFIG.read_text(encoding="utf-8"))
    resolved, config_identity = resolve_config(model_root=MODEL_ROOT, run_root=RUN_ROOT,
                                               train_data=TRAIN_PARQUET,
                                               export_root=MODEL_ROOT.parent / "grpo_final")
    frozen = {"hashes": {"task98_grpo_schedule": EXPECTED["schedule_file"],
                         "task98_grpo_parquet": EXPECTED["train_parquet"],
                         "task97_dataset": "12ea28f6d52280ed9fe670ac2a8a985f05b9026fce9898e3ea23ffde5a62c3e6",
                         "task97_manifest": "f7906b76010db3ef39a328ea36092a79b76e9a204a9ac5fb0751127cb320bcd8",
                         "task98_science_config": sha256_file(SCIENCE_CONFIG),
                         "task98_grpo_base_config": BASE_CONFIG_SHA256,
                         "dev40_manifest": EXPECTED["dev40_manifest"],
                         "split_manifest": EXPECTED["split_manifest"],
                         "m2prime_tree": model["model_tree_sha256"],
                         "m2prime_merge_receipt": model["merge_receipt_sha256"]},
              "canonical_sha256": EXPECTED["schedule_canonical"],
              "schedule": schedule}
    execution = {"n20_task_ids": [row["task_id"] for row in json.loads(SCHEDULE_MANIFEST.read_text())["entries"]],
                 "n20_task_count": 20, "task98_train_task_count": 10,
                 "updates": 5, "rollouts": 80,
                 "model_root": str(MODEL_ROOT),
                 "m2prime": model}
    # Keep the resolved config in a private field consumed by the Task98 runner;
    # it is not written until the isolated prepared bundle is sealed.
    base["_task98_resolved_config"] = resolved
    base["_task98_config_identity"] = config_identity
    return frozen, execution, base


def bind_verified_m2_tree_from_environment() -> None:
    """Ray children may import this module only after the parent has sealed M2′."""
    global M2_TREE_SHA256, M2_CONFIG_SHA256, M2_TREE_BYTES
    tree_sha = os.environ.get("TASK98_RAY_CHILD_M2_TREE_SHA256")
    config_sha = os.environ.get("TASK98_RAY_CHILD_M2_CONFIG_SHA256")
    bytes_value = os.environ.get("TASK98_RAY_CHILD_M2_TREE_BYTES")
    if not tree_sha or not config_sha or not bytes_value:
        raise PreflightError("Ray child lacks the parent-sealed Task98 M2-prime identity")
    if len(tree_sha) != 64 or len(config_sha) != 64 or not bytes_value.isdigit():
        raise PreflightError("Ray child Task98 M2-prime identity is malformed")
    M2_TREE_SHA256, M2_CONFIG_SHA256, M2_TREE_BYTES = tree_sha, config_sha, int(bytes_value)


def operational_overlay(base: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    resolved = base.get("_task98_resolved_config")
    identity = base.get("_task98_config_identity")
    if not isinstance(resolved, dict) or not isinstance(identity, dict):
        raise PreflightError("Task98 resolved GRPO config is absent from frozen input verification")
    return resolved, identity.get("changes", [])


def validate_scientific_fields(config: dict[str, Any], execution: dict[str, Any]) -> None:
    from task98_grpo_config import validate_scientific_config
    validate_scientific_config(config)
    if execution.get("updates") != 5 or execution.get("rollouts") != 80 or execution.get("task98_train_task_count") != 10:
        raise PreflightError("Task98 GRPO execution budget/task split changed")


def _process_ancestor_pids(pid: int, parent_lookup: Any) -> set[int]:
    """Return only this invocation's process chain, including itself."""
    result: set[int] = set()
    current = int(pid)
    for _ in range(128):
        if current <= 0 or current in result:
            break
        result.add(current)
        parent = int(parent_lookup(current))
        if parent <= 0 or parent == current:
            break
        current = parent
    else:
        raise PreflightError("process ancestry exceeds the bounded 128-PID walk")
    return result


def _current_process_ancestor_pids() -> set[int]:
    def parent_lookup(pid: int) -> int:
        try:
            raw = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
            fields_after_command = raw.rsplit(")", 1)[1].split()
            # /proc/<pid>/stat fields after comm begin with state, ppid.
            return int(fields_after_command[1])
        except (OSError, IndexError, ValueError) as exc:
            raise PreflightError(f"cannot establish current process ancestry at PID {pid}: {exc}") from exc
    return _process_ancestor_pids(os.getpid(), parent_lookup)


def resource_snapshot() -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise PreflightError("Task98 live resource gate ran on the wrong host")
    def command(argv: list[str], timeout: int = 15) -> str:
        return subprocess.check_output(argv, text=True, stderr=subprocess.STDOUT, timeout=timeout).strip()
    gpu_lines = command(["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"]).splitlines()
    gpus = []
    for line in gpu_lines:
        parts = [item.strip() for item in line.split(",")]
        if len(parts) != 4:
            raise PreflightError(f"malformed nvidia-smi GPU row: {line}")
        gpus.append({"index": int(parts[0]), "uuid": parts[1],
                     "memory_used_mib": int(parts[2].split()[0]),
                     "utilization_percent": int(parts[3].split()[0])})
    if len(gpus) != 8 or tuple(row["uuid"] for row in gpus) != EXPECTED_GPU_UUIDS:
        raise PreflightError("Task98 live GPU UUID set/order differs from frozen eight-card host")
    compute = command(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"])
    compute_rows = [line.strip() for line in compute.splitlines() if line.strip() and "No running" not in line]
    if compute_rows or any(row["memory_used_mib"] != 0 for row in gpus):
        raise PreflightError("Task98 GPU resource gate found active compute/memory; no launch")
    free = shutil.disk_usage(ROOT).free
    ram = int(next(line.split()[1] for line in command(["free", "-b"]).splitlines() if line.startswith("Mem:")))
    available_ram = int(next(line.split()[6] for line in command(["free", "-b"]).splitlines() if line.startswith("Mem:")))
    if free < DISK_REQUIRED_MINIMUM:
        raise PreflightError(f"Task98 target disk is below frozen reserve: {free} < {DISK_REQUIRED_MINIMUM}")
    if available_ram < 128 * 1024**3:
        raise PreflightError(f"Task98 available RAM is below 128 GiB: {available_ram}")
    ps_text = command(["ps", "-eo", "pid=,args="])
    # SSH/nohup invocation shells contain the runner argv in their command
    # text. Exclude only our exact ancestry (self plus its launch wrappers),
    # never any sibling/unrelated Task98 or torchrun process.
    invocation_ancestry = _current_process_ancestor_pids()
    task98_processes = []
    for line in ps_text.splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            continue
        try:
            pid = int(fields[0])
        except ValueError:
            continue
        command_line = fields[1]
        if pid not in invocation_ancestry and any(token in command_line for token in (
            "task98_prod_runner.py", "task98_grpo_runner.py",
            "task98_sft_executor.py", "torchrun",
        )):
            task98_processes.append({"pid": pid, "command": command_line})
    if task98_processes:
        raise PreflightError(f"Task98 conflicting process already exists: {task98_processes}")
    return {"host": socket.gethostname(), "gpus": gpus,
            "compute_processes": compute_rows, "ram_total_bytes": ram,
            "ram_available_bytes": available_ram,
            "disk_path": str(ROOT), "disk_device": os.stat(ROOT).st_dev,
            "disk_free_bytes": free, "disk_required_minimum_bytes": DISK_REQUIRED_MINIMUM,
            "disk_base_reserve_bytes": DISK_BASE_RESERVE,
            "disk_three_model_tree_allowance_bytes": 3 * EXPECTED_MODEL_BYTES,
            "disk_eval_reserve_bytes": DISK_EVAL_RESERVE,
            "disk_guard_bytes": DISK_GUARD,
            "task98_processes": task98_processes}


def validate_reserved_root_state(*, prepared_bundle_root: Path | None = None) -> dict[str, bool]:
    if RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise PreflightError("Task98 GRPO output root already exists; no resume/retry")
    if prepared_bundle_root is None:
        if BUNDLE_ROOT.exists() or BUNDLE_ROOT.is_symlink():
            raise PreflightError("Task98 GRPO bundle already exists; do not overwrite")
        return {"run_root_absent": True, "bundle_root_absent": True}
    candidate = Path(prepared_bundle_root)
    if candidate.resolve(strict=True) != BUNDLE_ROOT.resolve(strict=False) or candidate.is_symlink():
        raise PreflightError("prepared Task98 GRPO bundle path mismatch")
    return {"run_root_absent": True, "bundle_root_absent": False}


def run_remote_preflight(*, prepared_bundle_root: Path | None = None) -> dict[str, Any]:
    if sys.executable != str(PINNED_PYTHON) or socket.gethostname() != "lh4090-node031":
        raise PreflightError("wrong Task98 production host or Python environment")
    roots_before = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    frozen, execution, base = verify_frozen_inputs()
    config, changes = operational_overlay(base)
    validate_scientific_fields(config, execution)
    resources = resource_snapshot()
    roots_after = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    if roots_before != roots_after:
        raise PreflightError("Task98 run/bundle roots changed during read-only preflight")
    source_commit = os.environ.get("TASK98_SOURCE_COMMIT", "")
    if len(source_commit) != 40 or any(char not in "0123456789abcdef" for char in source_commit):
        raise PreflightError("Task98 source commit must be a verified full 40-character lowercase SHA")
    return {"status": "TASK98_GRPO_PREFLIGHT_PASS_PENDING_TRAIN_CHAIN_CLAIM",
            "host": socket.gethostname(), "frozen_inputs": frozen,
            "task98_source_commit_sha": source_commit,
            "execution": execution, "source_environment": verify_sources(),
            "m2prime_initialization": execution["m2prime"],
            "resolved_config": config,
            "resolved_config_canonical_sha256": _canonical_sha(config),
            "resolved_config_file_sha256": hashlib.sha256(
                (json.dumps(config, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()).hexdigest(),
            "operational_config_diff": changes, "resource_snapshot": resources,
            "run_root_absent": roots_after["run_root_absent"],
            "claim_created": False, "model_loads": 0, "forward_calls": 0,
            "generation_requests": 0, "optimizer_updates": 0,
            "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0}


if __name__ == "__main__":
    try:
        report = run_remote_preflight()
    except Exception as exc:
        print(json.dumps({"status": "TASK98_GRPO_PREFLIGHT_BLOCKED",
                          "error_type": type(exc).__name__, "error": str(exc),
                          "model_loads": 0, "generation_requests": 0,
                          "optimizer_updates": 0}, sort_keys=True), file=sys.stderr)
        raise
    print(json.dumps(report, sort_keys=True, indent=2, ensure_ascii=False))
