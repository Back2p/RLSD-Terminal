#!/usr/bin/env python3
"""Model-free N20 pure-GRPO input/config/runtime preflight.

This module intentionally has no training/launch mode.  Its remote preflight
loads the frozen config, applies only an explicitly allowlisted operational
overlay, then invokes the real N20 entrypoint through validate_cfg and stops
at the initialize_ray boundary. No run root, claim, RUN_STARTED, Ray
initialization, CUDA initialization, model load, evaluator, or optimizer is
created. The pinned Python runtime imports the configuration-validation code,
but does not start a Ray or GPU runtime.
"""

from __future__ import annotations

import argparse
import ast
import copy
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


N20_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927"
)
TRAIN_ROOT = N20_ROOT / "training/seed17_n20_controlled_20260927"
FREEZE_ROOT = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/freeze/output")
RUNTIME_ROOT = Path("/mnt/data/ywj/rlsd_terminal_runtime08")
SKYRL_MONOREPO = RUNTIME_ROOT / "tmp/skyrl-upstream"
SKYRL_TRAIN_ROOT = SKYRL_MONOREPO / "skyrl-train"
SKYRL_GYM_ROOT = SKYRL_MONOREPO / "skyrl-gym"
N20_EXEC_ROOT = TRAIN_ROOT / "runtime/n20_exec"
N20_TRAINER = N20_EXEC_ROOT / "turn_credit_pilot_train.py"
N20_TERMIGEN_ADAPTER = N20_EXEC_ROOT / "n20_termigen_adapter.py"
N20_GATEFIX_SCRIPT_ROOT = N20_EXEC_ROOT / "n20_gatefix_820fc71/scripts"
TERMINAL_RLSD_OVERLAY = N20_EXEC_ROOT / "terminal_rlsd_diag_overlay_20260928_v1"
EXECUTION_SCRIPTS_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/execution_20260926_982f06d/repo/scripts"
)
ROW_ALIGNMENT_SKYRL_ROOT = Path(
    "/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train"
)
RUNTIME_OVERLAY_SCRIPTS_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/runtime_overlay_main9bf2198/scripts"
)
MODEL_FREE_RUNTIME_SRC_ROOT = Path(
    "/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/model_free_runtime_qualification_attempt2/repo/src"
)
TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK95_ROOT = Path("/mnt/data/ywj/task95_hindsight_20261019_v6")
TASK95_SOURCE_ROOT = Path("/mnt/data/ywj/task95_hindsight_20261019_source_v6")
TASK96_ROOT = Path("/mnt/data/ywj/task96_hindsight_20261019_v1")
TASK96_SOURCE_ROOT = Path("/mnt/data/ywj/task96_hindsight_20261019_source_v1")
TASK96_TRAINER = TASK96_SOURCE_ROOT / "task96_h_turn_credit_pilot_train.py"
# Keep the old immutable source path/hash separately.  The active candidate
# is Task96-only and must never be written into the consumed Task95 source.
TASK95_V6_TRAINER = TASK95_SOURCE_ROOT / "task95_h_turn_credit_pilot_train.py"
TASK95_V6_CONFIG = Path("/mnt/data/ywj/task95_hindsight_20261019_bundle_v6/resolved_grpo.json")
TASK95_TRAINER = TASK96_TRAINER  # compatibility name used by the copied runner
TASK16_CRITIC_MODEL_ROOT = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
TASK16_CRITIC_HF_REPO_ID = "Qwen/Qwen3-8B"
TASK16_CRITIC_HF_REVISION = "b968826d9c46dd6066d109eabc6255188de91218"
TASK86_SPLIT_MANIFEST = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
TASK86_SCHEDULE_MANIFEST = TASK86_ROOT / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
TASK86_TRAIN_PARQUET = TASK86_ROOT / "data/grpo_train10_schedule_seed17_recovery03.parquet"
TASK86_SFT_AUTH = TASK86_ROOT / "manifests/TASK86_SFT_RECOVERY03_AUTH.json"
TASK86_SFT_RUN_ROOT = TASK86_ROOT / "runs/sft_terminal_action_lora_seed17_recovery03"
TASK86_SFT_RECEIPT = TASK86_SFT_RUN_ROOT / "TASK86_SFT_RECEIPT.json"
TASK86_SFT_CLAIM = TASK86_ROOT / "status/TASK86_SFT_RECOVERY03_CLAIM.json"
TASK86_MERGE_CLAIM = TASK86_ROOT / "status/TASK86_M2_RECOVERY03_MERGE_CLAIM.json"
TASK86_MERGE_RECEIPT = TASK86_ROOT / "status/TASK86_M2_RECOVERY03_MERGE_RECEIPT.json"
TASK86_ADAPTER_ROOT = TASK86_SFT_RUN_ROOT / "adapter"
MODEL_ROOT = TASK86_ROOT / "models/m2_terminal_sft_recovery03"
TERMIGEN_ENV_ID = "termigen_formal_v23_h8_screen"
M2_RECEIPT_SHA256 = "1d1a28292a736f9fde768de9128af2d6a0cfee236e9aa68033353c7376270e00"
M2_TREE_SHA256 = "2e27af6f7052456061d120b645ce739d69bbc70b14e247fc8cdcae9efd1d11a6"
M2_TREE_BYTES = 16_397_433_728
M2_CONFIG_SHA256 = "434a5e1130330ca50d8f5bf89619f0931895b19039add18aa4f612bc6e596ca4"
TASK95_TRAINER_SHA256 = "3e40b001693e4c1ef0b9461e61d83b3f19ab567368aa51cc3979aaff38f8e943"
TASK95_V6_TRAINER_SHA256 = "63a2526bad646c05a79225be698d9898c4862a44ee6b2cb10ebec43e956056d3"
SFT_STATUS_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status")
SFT_MANIFEST = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/manifests/candidate1_one_row_assistant_eos_v1.jsonl")
SFT_ADAPTER_ROOT = SFT_STATUS_ROOT / "sft_candidate1_lora_r8_seed17"
PINNED_PYTHON = RUNTIME_ROOT / "venv/bin/python"
EXPECTED_GPU_UUIDS = frozenset(
    {
        "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924",
        "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
        "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39",
        "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
        "GPU-c864a3c2-62de-9294-0351-07ac36735d4f",
        "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
        "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7",
        "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
    }
)

# Match the previously successful N20 runtime's PYTHONPATH order. The current
# frozen N20 script path itself is still supplied as argv[0]/sys.path[0]; the
# old gatefix script is not invoked by this preflight.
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

# These are new, non-existing roots.  This script only checks that they remain
# absent; it does not create them.
BUNDLE_ROOT = Path("/mnt/data/ywj/task96_hindsight_20261019_bundle_v1")
RUN_ROOT = TASK96_ROOT

EXPECTED = {
    "execution_manifest": "c5d9770377fd320c9771a415905ae19ed49820a8f8b6d3f07c1c1d37df5bf3c4",
    "n20_manifest": "6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea",
    "n20_canonical": "0124b2a6b58fd874c5e053bd7f45daee86ce999145f4e2ce51904a2c1ae9e53f",
    "train20": "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff",
    "grpo_config": "963de29589326e893326f4119e4dab1c27efcdffb3367d283550b2214fe0b26f",
    "endpoint_manifest": "c533f7fc3df832e96ae40bad1c5e66f7ba5d9c2216cfc4c0edd3d5d1dc0a1864",
    "provenance": "7493f7043eec47d24407279437beea41bfa61c45789dbb65a23f77b2739c6c00",
    "n36_manifest": "74a5f54d9bf1057e05ae67ded3be9cfcfc0edd2a24084f516b772f75a590d822",
    "teacher_manifest": "b090fe919d968fbacfbebc0af7e213318d1a4ac931192a2e88bbc37eefc9d8b1",
    "dev_split": "519cd8958601fe093db5f4abc7296d9beeac559a13f0a46d7167d0b7e96e82f1",
    "n20_trainer": "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915",
    "n20_termigen_adapter": "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051",
    "model_tree": "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db",
    "model_files": 14,
    "model_bytes": 16_397_432_912,
    "sft_manifest": "5f0f0e9d0a6f241557ad44c353069ef32efc0353030d4fe943a0b61cf8239109",
    "sft_source_row": "53462ebc6f08c0e39fa942e8a780ada907ab8b856da52e21f4949bb13bd4b152",
    "sft_auth": "46537f7b80e455863ccfa4b9c1d5ea4ee18d2e2a967858c49b84d216ccf932ee",
    "sft_claim": "0aa7cf04f76f8f8ff4b970bcd60134d1f804b6a6b480b9b44477a1d5c3800249",
    "sft_launch_receipt": "9083e5d6874b9b5fbe264e0e2395dadf1ca18076050da3c31a90e22c06f126a4",
    "sft_training_log": "6faa4339725003f3d0c8dc13dd1a9225ce2f59e0207bf63aa29456795f0c32d3",
    "sft_merge_recovery_receipt": "14760d3e9f004b15f13bd44b1b153ea2652d0df796ba5b288cd9c22a7d601402",
    "sft_merge_recovery_auth": "1a04e205a379b8ca67dc77a4a96df6729542ff1040318455b50f8c81c4caac29",
    "sft_merge_recovery_claim": "90715e3ceaafff73ac10a90539aaa6ad304fb3ab17254b84cc519da997ef1cf6",
    "sft_adapter_model": "b6da5f73143dbbf2bf1c9dfb2eb665982011f2c52ef836715820c06b37331c47",
    "sft_adapter_config": "2de68fa30f2ae5b300fff4afd450afa43ac2bd037466a7c50bb0eb1931958320",
    "sft_adapter_tree": "5650930ad770b8db5078e9a4c7c3e426d69ec4d6ccc5246588d4085c8dcd99a1",
    "skyrl_head": "fc591709e31e215c0147db748cb03208bb1c9e8b",
    "python": "3.12.14",
    "python_binary": "f7c6210eb40fadcd3c2889dddd24a15fc2c9f926aec5a03bf9da66e12d581526",
    "python_distribution_fingerprint": "881b318570951348ba43f99f1f13cdc9a32ed439d3af6d06f9bf2edc3d942c35",
    "python_distributions": 176,
    "row_alignment_skyrl_tree": "05e0a09adfe063a391c1a3af01b6c0fef401f53a3a148c0767e28520c2423319",
    "terminal_rlsd_overlay_tree": "7810637309f655e1494ae0158261f2ac3b5078da28268da43a42ad0b7c8e4383",
    "execution_scripts_tree": "85e02d60d4c7de01f4ce33ada10575ebc2363c73c12ff0f919be8866534196de",
    "runtime_overlay_scripts_tree": "eea90d1eaaebc1a6b4beb74893a346f1606d738ba6cba43c7d5a2c73dd5b5a1c",
    "model_free_runtime_tree": "46cddccc270e618015fe04d3b0f6d49cb2bfff0ffd0e7b3ff769f4cf6b862e07",
    "n20_exec_source_tree": "7c09f9853dd7ea8fbd57ba45702e92d890a02c28697c12a512cf7d229e9c9c34",
    "skyrl_gym_tree": "6012b5e180c035eb1db568d5f2cc249fbf99c40fe29596ef9013762268ab8d21",
    "historical_gatefix_trainer": "b795c2187cc48958e2838466a1b2db48f8a0d98e76569c1d2a5cbf3d6c6578ea",
    "skyrl_overlay_patch": "3c5fcf428c672e4f87fb4680a6ba62b7ba2c202f188884cba5df18a86208c31e",
}

SKYRL_OVERLAY_FILE_HASHES = {
    "skyrl_train/config/ppo_base_config.yaml": "84b359a0f711ada28331f336e3891551997cdeb02e1667caf51b39d79ddca59d",
    "skyrl_train/dataset/replay_buffer.py": "1439f92c0f9a72dc5c134f54d47f705f674cc4d4a085525823398d2226e9a178",
    "skyrl_train/trainer.py": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
    "skyrl_train/training_batch.py": "46e9ed973b134f94885c16b52806b0daf001f8cf59e0aa892ce1bef7128a5c3d",
    "skyrl_train/workers/worker.py": "5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477",
    "skyrl_train/workers/worker_utils.py": "d517b7583439fb366ae5cd48d12e92af447663b1f2572a064926b5da2c0a87ce",
}

# Source actually selected first by the last successful N20 runner. This
# row-alignment copy differs from the runtime08 working tree in training_batch.py.
SKYRL_IMPORTED_SOURCE_FILE_HASHES = {
    **SKYRL_OVERLAY_FILE_HASHES,
    "skyrl_train/workers/worker.py": "98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4",
    "skyrl_train/training_batch.py": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "skyrl_train/utils/ppo_utils.py": "81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df",
    "skyrl_train/generators/utils.py": "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
    "skyrl_train/generators/skyrl_gym_generator.py": "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
}

DISK_GUARD_BYTES = 64 * 1024**3
EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES = 16 * 1024**3
EXPORT_BYTES_OBSERVED = 32_778_989_568
RESERVATION_COMPONENTS = {
    "fixed_training_and_critic_runtime_reserve": 128 * 1024**3,
    "single_final_hf_export": EXPORT_BYTES_OBSERVED,
    "export_overlap_or_staging_allowance": EXPORT_BYTES_OBSERVED,
    "training_cache_tmp_logs_allowance": 32 * 1024**3,
    "endpoint_artifacts_and_logs_allowance": 1 * 1024**3,
    "additional_slack": 16 * 1024**3,
}
DISK_RESERVATION_BYTES = sum(RESERVATION_COMPONENTS.values())

OLD_OUTPUT_PREFIX = str(
    TRAIN_ROOT / "runs/seed17/grpo"
)
ALLOWED_CONFIG_DIFFS = {
    "trainer.policy.model.path",  # only scientific difference: start policy and KL reference from the sealed SFT merge
    "data.train_data[0]",  # frozen Task86 train-only schedule parquet; heldout rows are excluded
    "trainer.ckpt_interval",  # 1 -> 0: no intermediate or resumable checkpoint
    "trainer.ckpt_path",  # unique, unused destination under new run root
    "trainer.export_path",  # unique final HF export destination
    "trainer.project_name",  # output identity only
    "trainer.run_name",  # output identity only
    "trainer.terminal_rlsd.evidence_dir",  # unique evidence destination; RLSD remains off
    "trainer.turn_credit.accounting_path",  # unique output destination
    "trainer.turn_credit.provenance_path",  # unique output destination
    "trainer.turn_credit.condition",  # the single registered Task95 method change: Hindsight turn credit
    "turn_credit.condition",  # actual production selector used by generator and training-input metadata
}


class PreflightError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def tree_inventory(
    root: Path, *, suffix: str | None = None, allow_empty: bool = False
) -> dict[str, dict[str, Any]]:
    if not root.is_dir():
        raise PreflightError(f"missing tree: {root}")
    result: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if relative.parts and relative.parts[0] == ".cache":
            continue
        if suffix is not None and path.suffix != suffix:
            continue
        if path.is_symlink():
            target = path.resolve(strict=True)
            if not target.is_file():
                raise PreflightError(f"non-file model symlink: {path} -> {target}")
            source = target
        elif path.is_file():
            source = path
        else:
            continue
        result[str(relative)] = {
            "bytes": source.stat().st_size,
            "sha256": sha256_file(source),
        }
    if not result and not allow_empty:
        raise PreflightError(f"empty tree: {root}")
    return result


def tree_digest(inventory: dict[str, dict[str, Any]]) -> str:
    raw = json.dumps(inventory, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def receipt_tree_inventory(root: Path) -> tuple[list[dict[str, Any]], int, str]:
    """Use the exact path/size_bytes/sha256 canonical inventory contract in the SFT receipt."""
    if not root.is_dir() or root.is_symlink():
        raise PreflightError(f"model artifact root must be a real directory: {root}")
    rows: list[dict[str, Any]] = []
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        parent = Path(current)
        for name in dirs:
            if (parent / name).is_symlink():
                raise PreflightError(f"symlink directory refused in model artifact: {parent / name}")
        for name in files:
            path = parent / name
            if path.is_symlink() or not path.is_file():
                raise PreflightError(f"non-regular model artifact refused: {path}")
            size = path.stat().st_size
            total += size
            rows.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size_bytes": size,
                    "sha256": sha256_file(path),
                }
            )
    rows.sort(key=lambda row: row["path"])
    raw = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return rows, total, hashlib.sha256(raw).hexdigest()


def task86_merged_tree_inventory(root: Path) -> tuple[list[dict[str, Any]], int, str]:
    """Reproduce the exact newline/path/size/SHA digest used by the M2 merge receipt."""
    rows, total, _receipt_digest = receipt_tree_inventory(root)
    canonical = "\n".join(
        f"{row['path']}\t{row['size_bytes']}\t{row['sha256']}" for row in rows
    ) + "\n"
    return rows, total, hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def task16_critic_payload_inventory(root: Path = TASK16_CRITIC_MODEL_ROOT) -> dict[str, Any]:
    """Hash the frozen Task16 critic payload, excluding only its local .cache directory."""
    if not root.is_dir() or root.is_symlink():
        raise PreflightError(f"Task16 critic model root must be a real directory: {root}")
    rows: list[dict[str, Any]] = []
    total = 0
    for current, dirs, files in os.walk(root, followlinks=False):
        parent = Path(current)
        for name in dirs:
            path = parent / name
            if path.is_symlink():
                raise PreflightError(f"symlink directory refused in Task16 critic model: {path}")
        if parent == root:
            dirs[:] = [name for name in dirs if name != ".cache"]
        for name in files:
            path = parent / name
            if path.is_symlink() or not path.is_file():
                raise PreflightError(f"non-regular Task16 critic model payload refused: {path}")
            size = path.stat().st_size
            total += size
            rows.append(
                {
                    "path": path.relative_to(root).as_posix(),
                    "size_bytes": size,
                    "sha256": sha256_file(path),
                }
            )
    rows.sort(key=lambda row: row["path"])
    if not rows:
        raise PreflightError(f"Task16 critic model payload is empty: {root}")
    config_rows = [row for row in rows if row["path"] == "config.json"]
    if len(config_rows) != 1:
        raise PreflightError("Task16 critic payload must contain exactly one config.json")
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    if config.get("model_type") != "qwen3":
        raise PreflightError("Task16 critic model config is not Qwen3")
    metadata_root = root / ".cache" / "huggingface" / "download"
    cached_revisions: set[str] = set()
    verified_safetensors_etags = 0
    for row in rows:
        metadata_path = metadata_root / f"{row['path']}.metadata"
        try:
            metadata_lines = metadata_path.read_text(encoding="utf-8").splitlines()
        except OSError as exc:
            raise PreflightError(f"Task16 critic Hub download metadata is missing/unreadable: {metadata_path}") from exc
        if len(metadata_lines) < 2:
            raise PreflightError(f"malformed Task16 critic Hub download metadata: {metadata_path}")
        revision, etag = metadata_lines[0].strip(), metadata_lines[1].strip().lower()
        cached_revisions.add(revision)
        if row["path"].endswith(".safetensors"):
            if len(etag) != 64 or any(char not in "0123456789abcdef" for char in etag):
                raise PreflightError(f"safetensors Hub ETag is not a SHA256: {metadata_path}")
            if row["sha256"] != etag:
                raise PreflightError(f"Task16 critic shard bytes differ from cached Hub ETag: {row['path']}")
            verified_safetensors_etags += 1
    if cached_revisions != {TASK16_CRITIC_HF_REVISION}:
        raise PreflightError(
            f"Task16 critic Hub metadata revision mismatch: {sorted(cached_revisions)} != {TASK16_CRITIC_HF_REVISION}"
        )
    if verified_safetensors_etags != 5:
        raise PreflightError(f"expected 5 Hub-verified Qwen3 shards, got {verified_safetensors_etags}")
    canonical = json.dumps(rows, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return {
        "model_path": str(root.resolve(strict=True)),
        "hub_repo_id": TASK16_CRITIC_HF_REPO_ID,
        "hub_revision": TASK16_CRITIC_HF_REVISION,
        "excluded_nonpayload_directories": [".cache"],
        "files": len(rows),
        "bytes": total,
        "verified_safetensors_hub_etags": verified_safetensors_etags,
        "tree_sha256": hashlib.sha256(canonical).hexdigest(),
        "config_sha256": config_rows[0]["sha256"],
        "config_model_type": config["model_type"],
        "historical_task16_tree_sha256": None,
        "historical_hash_status": "NO_PRIOR_BYTE_MANIFEST_FOUND; current payload is newly frozen by Task95",
    }


def code_tree_inventory(root: Path) -> dict[str, dict[str, Any]]:
    inventory: dict[str, dict[str, Any]] = {}
    for suffix in (".py", ".yaml", ".yml"):
        inventory.update(tree_inventory(root, suffix=suffix, allow_empty=True))
    if not inventory:
        raise PreflightError(f"empty source tree: {root}")
    return inventory


def python_environment_fingerprint() -> dict[str, Any]:
    executable = Path(sys.executable).resolve(strict=True)
    distributions = []
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name", "")
        if not name:
            continue
        metadata = dist.read_text("METADATA") or ""
        record = dist.read_text("RECORD") or ""
        distributions.append(
            {
                "name": name.lower().replace("_", "-"),
                "version": dist.version,
                "metadata_sha256": hashlib.sha256(metadata.encode("utf-8")).hexdigest(),
                "record_sha256": hashlib.sha256(record.encode("utf-8")).hexdigest() if record else None,
            }
        )
    distributions.sort(key=lambda row: (row["name"], row["version"], row["metadata_sha256"]))
    canonical = json.dumps(distributions, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "python_version": platform.python_version(),
        "sys_executable": sys.executable,
        "resolved_executable": str(executable),
        "executable_bytes": executable.stat().st_size,
        "executable_sha256": sha256_file(executable),
        "distribution_count": len(distributions),
        "distribution_fingerprint_sha256": hashlib.sha256(canonical).hexdigest(),
        "distributions": distributions,
    }


def apply_runtime_pythonpath() -> list[str]:
    pythonpath = [str(path) for path in PYTHONPATH_ENV_ROOTS]
    os.environ["PYTHONPATH"] = os.pathsep.join(pythonpath)
    ordered_prefix = [str(N20_EXEC_ROOT), *pythonpath]
    remaining_sys_path = [
        path for path in sys.path if path not in set(ordered_prefix) and path not in {"", str(N20_EXEC_ROOT)}
    ]
    sys.path[:] = [*ordered_prefix, *remaining_sys_path]
    return pythonpath


def get_path(payload: dict[str, Any], dotted: str) -> Any:
    value: Any = payload
    for part in dotted.split("."):
        value = value[part]
    return value


def set_path(payload: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    target = payload
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value


def config_diff_paths(before: Any, after: Any, prefix: str = "") -> list[str]:
    if isinstance(before, dict) and isinstance(after, dict):
        result: list[str] = []
        for key in sorted(set(before) | set(after)):
            path = f"{prefix}.{key}" if prefix else key
            if key not in before or key not in after:
                result.append(path)
            else:
                result.extend(config_diff_paths(before[key], after[key], path))
        return result
    if isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            return [prefix]
        result = []
        for index, (left, right) in enumerate(zip(before, after)):
            result.extend(config_diff_paths(left, right, f"{prefix}[{index}]"))
        return result
    return [] if before == after else [prefix]


def operational_overlay(base: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Build an exact operational-only copy; never mutate the frozen base."""
    result = copy.deepcopy(base)
    replacements = {
        "data.train_data": [str(TASK86_TRAIN_PARQUET)],
        "trainer.policy.model.path": str(MODEL_ROOT),
        "trainer.ckpt_interval": 0,
        "trainer.ckpt_path": str(RUN_ROOT / "checkpoints"),
        "trainer.export_path": str(RUN_ROOT / "exports"),
        "trainer.project_name": "task96_m2_hindsight",
        "trainer.run_name": "task96_h_seed17_u5",
        "trainer.terminal_rlsd.evidence_dir": str(RUN_ROOT / "metrics/terminal_rlsd_evidence"),
        "trainer.turn_credit.accounting_path": str(RUN_ROOT / "metrics/accounting.jsonl"),
        "trainer.turn_credit.provenance_path": str(RUN_ROOT / "metrics/provenance.jsonl"),
        "trainer.turn_credit.condition": "hindsight",
        "turn_credit.condition": "hindsight",
    }
    changes: list[dict[str, Any]] = []
    for path, value in replacements.items():
        old = get_path(base, path)
        set_path(result, path, value)
        if old != value:
            changes.append({"path": path, "before": old, "after": value})
    changed_paths = set(config_diff_paths(base, result))
    if changed_paths - ALLOWED_CONFIG_DIFFS:
        raise PreflightError(f"non-allowlisted config changes: {sorted(changed_paths - ALLOWED_CONFIG_DIFFS)}")
    if changed_paths != ALLOWED_CONFIG_DIFFS:
        raise PreflightError(f"unexpected missing operational changes: {sorted(ALLOWED_CONFIG_DIFFS - changed_paths)}")
    return result, changes


def verify_n20_schedule(n20: dict[str, Any], execution: dict[str, Any]) -> dict[str, int]:
    tasks = sorted(n20["tasks"], key=lambda row: int(row["n20_order"]))
    schedule = execution.get("schedule") or n20.get("schedule")
    if len(tasks) != 20 or len(schedule) != 5:
        raise PreflightError(f"unexpected N20 schedule shape: tasks={len(tasks)}, updates={len(schedule)}")
    if execution.get("updates_per_method") != 5 or execution.get("trajectories_per_method") != 80:
        raise PreflightError("execution manifest budget is not frozen 5 updates / 80 trajectories")
    if execution.get("training_seed") != 17 or execution.get("rollouts_per_task") != 4:
        raise PreflightError("execution manifest seed/rollout count differs from frozen N20")
    scheduled_ids: list[str] = []
    for update, item in enumerate(schedule, start=1):
        task_ids = item.get("task_ids") or item.get("tasks")
        if not isinstance(task_ids, list) or len(task_ids) != 4:
            raise PreflightError(f"update {update} does not contain exactly four frozen tasks")
        scheduled_ids.extend(str(task_id) for task_id in task_ids)
    canonical_ids = [str(row["task_id"]) for row in tasks]
    if scheduled_ids != canonical_ids:
        raise PreflightError("five-update schedule is not the exact frozen N20 task order")
    if execution.get("n20_task_ids") and execution["n20_task_ids"] != [row["task_id"] for row in tasks]:
        raise PreflightError("execution task order differs from the canonical N20 order")
    return {
        "tasks": len(tasks),
        "updates": len(schedule),
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "trajectories_per_update": 16,
        "training_trajectories": 80,
    }


def validate_scientific_fields(config: dict[str, Any], execution: dict[str, Any]) -> None:
    trainer = config["trainer"]
    algo = trainer["algorithm"]
    policy = trainer["policy"]
    gen = config["generator"]
    turn = trainer["turn_credit"]
    top_turn = config["turn_credit"]
    checks = {
        "model": policy["model"]["path"] == str(MODEL_ROOT),
        "seed": trainer["seed"] == 17,
        "method": top_turn["condition"] == "hindsight"
        and turn["condition"] == "hindsight"
        and top_turn["condition"] == turn["condition"]
        and algo["advantage_estimator"] == "grpo",
        "no_RLSD": trainer["terminal_rlsd"]["enabled"] is False,
        "no_critic": trainer["critic"]["model"]["path"] is None,
        "Task86_train_rows": execution["n20_task_count"] == 20
        and execution.get("task86_train_task_count") == 10
        and config["data"]["train_data"] == [str(TASK86_TRAIN_PARQUET)],
        "H8": gen["max_turns"] == 8,
        "context": gen["max_input_length"] == 36608 and trainer["max_prompt_length"] == 36608,
        "per_turn_generation_cap": gen["sampling_params"]["max_generate_length"] == 4096,
        "sampling": float(gen["sampling_params"]["temperature"]) == 0.7 and float(gen["sampling_params"]["top_p"]) == 0.95,
        "TP_SP": gen["inference_engine_tensor_parallel_size"] == 4 and policy["sequence_parallel_size"] == 2,
        "LR": float(policy["optimizer_config"]["lr"]) == 1e-6,
        "optimizer": policy["optimizer_config"]["adam_betas"] == [0.9, 0.999]
        and float(policy["optimizer_config"]["weight_decay"]) == 0.01
        and float(policy["optimizer_config"]["max_grad_norm"]) == 1.0,
        "KL": algo["use_kl_loss"] is True
        and float(algo["kl_loss_coef"]) == 0.001
        and algo["use_kl_in_reward"] is False,
        "reduction": algo["loss_reduction"] == "token_mean",
        "optimizer_budget": trainer["epochs"] == 1
        and trainer["train_batch_size"] == 4
        and trainer["policy_mini_batch_size"] == 4
        and trainer["micro_train_batch_size_per_gpu"] == 1
        and trainer["update_epochs_per_batch"] == 1,
        "fresh_only": trainer["resume_mode"] == "none" and trainer.get("resume_path") is None,
        "one_final_export_hook": turn["save_final_export"] is True,
        "final_export_only": trainer["ckpt_interval"] == 0 and trainer["hf_save_interval"] == -1,
        "parent_HF_autosave_off": trainer["hf_save_interval"] == -1,
        "no_periodic_checkpoint": trainer["ckpt_interval"] == 0,
    }
    failed = [key for key, passed in checks.items() if not passed]
    if failed:
        raise PreflightError(f"frozen scientific/config checks failed: {failed}")


def run_command(argv: list[str], *, text: bool = True) -> str:
    return subprocess.check_output(argv, text=text, stderr=subprocess.STDOUT).strip()


def verify_model_and_sifs(n20: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    model_files, model_bytes, model_tree_sha = receipt_tree_inventory(MODEL_ROOT)
    if (model_tree_sha, len(model_files), model_bytes) != (
        EXPECTED["model_tree"], EXPECTED["model_files"], EXPECTED["model_bytes"]
    ):
        raise PreflightError("Qwen3-8B file/tree identity differs from the freshly sealed inventory")
    sif_hashes: dict[str, str] = {}
    for task in sorted(n20["tasks"], key=lambda row: int(row["n20_order"])):
        path = Path(task["sif_path"])
        if not path.is_file():
            raise PreflightError(f"missing frozen SIF for {task['task_id']}: {path}")
        size = path.stat().st_size
        if "sif_bytes" in task and size != int(task["sif_bytes"]):
            raise PreflightError(f"SIF size mismatch for {task['task_id']}")
        digest = sha256_file(path)
        if digest != task["sif_sha256"]:
            raise PreflightError(f"SIF SHA mismatch for {task['task_id']}")
        sif_hashes[task["task_id"]] = digest
    if len(sif_hashes) != 20:
        raise PreflightError(f"expected 20 distinct frozen SIF bindings, got {len(sif_hashes)}")
    return {
        "tree_sha256": model_tree_sha,
        "file_count": len(model_files),
        "total_bytes": model_bytes,
        "files": model_files,
    }, sif_hashes


def verify_sft_initialization_provenance(
    n20: dict[str, Any], endpoint: dict[str, Any]
) -> dict[str, Any]:
    """Bind the SFT source, one-shot training record, merge receipt, and task exclusion.

    Endpoint handling here is metadata-only: read task_id/eval_slot fields from
    the frozen manifest, never gold, expected outputs, or outcome fields.
    """
    evidence_paths = {
        "sft_manifest": SFT_MANIFEST,
        "sft_auth": SFT_STATUS_ROOT / "TASK83_SFT_AUTH.json",
        "sft_claim": SFT_STATUS_ROOT / "TASK83_SFT_CLAIM.json",
        "sft_launch_receipt": SFT_STATUS_ROOT / "TASK83_SFT_LAUNCH_RECEIPT.json",
        "sft_training_log": SFT_STATUS_ROOT / "TASK83_SFT_TRAIN.log",
        "sft_merge_recovery_receipt": SFT_STATUS_ROOT / "TASK83_MERGE_RECOVERY_RECEIPT_V2.json",
        "sft_merge_recovery_auth": SFT_STATUS_ROOT / "TASK83_MERGE_RECOVERY_AUTH_V2.json",
        "sft_merge_recovery_claim": SFT_STATUS_ROOT / "TASK83_MERGE_RECOVERY_CLAIM_V2.json",
        "sft_adapter_model": SFT_ADAPTER_ROOT / "adapter_model.safetensors",
        "sft_adapter_config": SFT_ADAPTER_ROOT / "adapter_config.json",
    }
    hashes = {name: sha256_file(path) for name, path in evidence_paths.items()}
    expected_hashes = {
        "sft_manifest": EXPECTED["sft_manifest"],
        "sft_auth": EXPECTED["sft_auth"],
        "sft_claim": EXPECTED["sft_claim"],
        "sft_launch_receipt": EXPECTED["sft_launch_receipt"],
        "sft_training_log": EXPECTED["sft_training_log"],
        "sft_merge_recovery_receipt": EXPECTED["sft_merge_recovery_receipt"],
        "sft_merge_recovery_auth": EXPECTED["sft_merge_recovery_auth"],
        "sft_merge_recovery_claim": EXPECTED["sft_merge_recovery_claim"],
        "sft_adapter_model": EXPECTED["sft_adapter_model"],
        "sft_adapter_config": EXPECTED["sft_adapter_config"],
    }
    if hashes != expected_hashes:
        raise PreflightError(f"SFT initialization evidence hash mismatch: {hashes}")

    manifest_lines = SFT_MANIFEST.read_text(encoding="utf-8").splitlines()
    if len(manifest_lines) != 1:
        raise PreflightError(f"expected exactly one SFT source manifest row, got {len(manifest_lines)}")
    sft_row = json.loads(manifest_lines[0])
    sft_task_id = str(sft_row.get("task_id", ""))
    if not sft_task_id or sft_task_id != "task_000000_789a0093":
        raise PreflightError(f"unexpected SFT source task identity: {sft_task_id!r}")
    if sft_row.get("task83_source_row_sha256") != EXPECTED["sft_source_row"]:
        raise PreflightError("SFT source row binding differs from its frozen one-row manifest")

    n20_task_ids = [str(row["task_id"]) for row in n20.get("tasks", [])]
    endpoint_task_ids = [str(row["task_id"]) for row in endpoint.get("entries", [])]
    if sft_task_id in n20_task_ids or sft_task_id in endpoint_task_ids:
        raise PreflightError("SFT source task intersects the frozen N20 training or endpoint task IDs")

    sft_auth = json.loads(evidence_paths["sft_auth"].read_text(encoding="utf-8"))
    sft_claim = json.loads(evidence_paths["sft_claim"].read_text(encoding="utf-8"))
    sft_launch = json.loads(evidence_paths["sft_launch_receipt"].read_text(encoding="utf-8"))
    merge = json.loads(evidence_paths["sft_merge_recovery_receipt"].read_text(encoding="utf-8"))
    merge_auth = json.loads(evidence_paths["sft_merge_recovery_auth"].read_text(encoding="utf-8"))
    merge_claim = json.loads(evidence_paths["sft_merge_recovery_claim"].read_text(encoding="utf-8"))
    log_records = [
        json.loads(line)
        for line in evidence_paths["sft_training_log"].read_text(encoding="utf-8").splitlines()
        if line.lstrip().startswith("{") and '"global_step"' in line
    ]
    if len(log_records) != 1:
        raise PreflightError(f"expected one terminal SFT training summary record, got {len(log_records)}")
    training_summary = log_records[0]

    if (
        sft_auth.get("status") != "TASK83_ACTION_ONLY_SFT_TRAINING_AUTHORIZED"
        or sft_auth.get("dataset_manifest_sha256") != EXPECTED["sft_manifest"]
        or sft_auth.get("dataset_row_count") != 1
        or sft_auth.get("source_row_sha256") != EXPECTED["sft_source_row"]
        or sft_auth.get("model_path") != "/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B"
    ):
        raise PreflightError("SFT training authorization does not bind the frozen one-row/base-model provenance")
    if (
        sft_claim.get("status") != "TASK83_SFT_ONE_SHOT_CLAIMED"
        or sft_claim.get("dispatch_count") != 1
        or sft_claim.get("resume_allowed") is not False
        or sft_claim.get("retry_allowed") is not False
        or sft_claim.get("authorization_sha256") != hashes["sft_auth"]
    ):
        raise PreflightError("SFT one-shot claim provenance is inconsistent")
    if (
        sft_launch.get("status") != "TASK83_SFT_DETACHED_LAUNCH_STARTED"
        or sft_launch.get("authorization_sha256") != hashes["sft_auth"]
        or sft_launch.get("claim_sha256") != hashes["sft_claim"]
    ):
        raise PreflightError("SFT launch receipt does not bind its immutable authorization and claim")
    if (
        training_summary.get("status") != "SFT_ADAPTER_ONLY_COMPLETE"
        or training_summary.get("global_step") != 8
        or training_summary.get("output_bytes") != 46_603_297
    ):
        raise PreflightError("SFT training log does not attest the frozen 8-step adapter result")
    if (
        merge.get("status") != "RECOVERED_BY_POSTEXPORT_VALIDATION"
        or merge.get("final_path") != str(MODEL_ROOT)
        or merge.get("final_file_count") != 14
        or merge.get("final_bytes") != EXPECTED["model_bytes"]
        or merge.get("final_tree_inventory_sha256") != EXPECTED["model_tree"]
        or merge.get("recovery_auth_file_sha256") != hashes["sft_merge_recovery_auth"]
        or merge.get("recovery_claim_file_sha256") != hashes["sft_merge_recovery_claim"]
        or merge.get("model_instantiations") != 0
        or merge.get("model_weights_loaded_during_recovery") is not False
        or merge.get("optimizer_updates") != 0
        or merge.get("generation_calls") != 0
        or merge.get("model_forward_calls") != 0
        or merge.get("evaluation_trajectories") != 0
        or merge.get("critic_calls") != 0
        or merge.get("teacher_forwards") != 0
    ):
        raise PreflightError("SFT merge recovery receipt does not match the promoted immutable model or zero-activity boundary")
    if (
        merge_auth.get("status") != "AUTHORIZED_ONCE_FOR_EXISTING_STAGING_PROMOTION_ONLY"
        or merge_claim.get("status") != "CLAIMED_FOR_SINGLE_ATOMIC_PROMOTION"
        or merge_claim.get("recovery_auth_file_sha256") != hashes["sft_merge_recovery_auth"]
    ):
        raise PreflightError("SFT merge recovery authorization/claim chain is inconsistent")

    adapter_files, adapter_bytes, adapter_tree = receipt_tree_inventory(SFT_ADAPTER_ROOT)
    if (len(adapter_files), adapter_bytes, adapter_tree) != (
        11, 46_603_297, EXPECTED["sft_adapter_tree"]
    ):
        raise PreflightError("SFT adapter artifact inventory differs from the sealed training receipt")

    return {
        "sft_task_id": sft_task_id,
        "sft_task_excluded_from_n20": True,
        "sft_task_excluded_from_endpoint_task_ids": True,
        "n20_task_count": len(n20_task_ids),
        "endpoint_unique_task_count": len(set(endpoint_task_ids)),
        "endpoint_entries": len(endpoint_task_ids),
        "sft_training_updates": training_summary["global_step"],
        "sft_training_output_bytes": training_summary["output_bytes"],
        "sft_adapter_inventory_sha256": adapter_tree,
        "sft_merged_model_tree_sha256": EXPECTED["model_tree"],
        "evidence_sha256": hashes,
        "sft_reference_initialization_policy": "pinned SkyRL initializes both policy_model and ref_model from cfg.trainer.policy.model.path; resolved path is the promoted SFT merge",
    }


def verify_sources() -> dict[str, Any]:
    pythonpath = apply_runtime_pythonpath()
    trainer_sha = sha256_file(N20_TRAINER)
    adapter_sha = sha256_file(N20_TERMIGEN_ADAPTER)
    if trainer_sha != EXPECTED["n20_trainer"] or adapter_sha != EXPECTED["n20_termigen_adapter"]:
        raise PreflightError("N20 runtime/adapter source SHA mismatch")
    task95_trainer_sha = sha256_file(TASK95_TRAINER)
    if task95_trainer_sha != TASK95_TRAINER_SHA256:
        raise PreflightError(
            f"Task96 candidate trainer SHA mismatch: {task95_trainer_sha} != {TASK95_TRAINER_SHA256}"
        )
    old_task95_trainer_sha = sha256_file(TASK95_V6_TRAINER)
    if old_task95_trainer_sha != TASK95_V6_TRAINER_SHA256:
        raise PreflightError("consumed Task95 V6 trainer source changed")
    skyrl_head = run_command(["git", "-C", str(SKYRL_MONOREPO), "rev-parse", "HEAD"])
    if skyrl_head != EXPECTED["skyrl_head"]:
        raise PreflightError("pinned SkyRL upstream commit mismatch")

    modified_raw = subprocess.check_output(
        ["git", "-C", str(SKYRL_MONOREPO), "status", "--porcelain", "--untracked-files=no"],
        text=True,
    )
    modified: dict[str, str] = {}
    for line in modified_raw.splitlines():
        if len(line) < 4:
            raise PreflightError(f"malformed SkyRL porcelain status line: {line!r}")
        modified[line[3:]] = line[:2]
    expected_status = {f"skyrl-train/{path}": " M" for path in SKYRL_OVERLAY_FILE_HASHES}
    if modified != expected_status:
        raise PreflightError(f"unexpected SkyRL modified-file status: {modified!r}")
    overlay_hashes = {
        path: sha256_file(SKYRL_TRAIN_ROOT / path)
        for path in SKYRL_OVERLAY_FILE_HASHES
    }
    if overlay_hashes != SKYRL_OVERLAY_FILE_HASHES:
        raise PreflightError("SkyRL runtime overlay file hashes changed")
    patch_sha = run_command(
        [
            "bash",
            "-lc",
            "git -C "
            + str(SKYRL_MONOREPO)
            + " diff --binary -- skyrl-train/skyrl_train/config/ppo_base_config.yaml "
            "skyrl-train/skyrl_train/dataset/replay_buffer.py skyrl-train/skyrl_train/trainer.py "
            "skyrl-train/skyrl_train/training_batch.py skyrl-train/skyrl_train/workers/worker.py "
            "skyrl-train/skyrl_train/workers/worker_utils.py | sha256sum",
        ]
    ).split()[0]
    if patch_sha != EXPECTED["skyrl_overlay_patch"]:
        raise PreflightError("SkyRL overlay diff hash changed")

    imported_hashes = {
        path: sha256_file(ROW_ALIGNMENT_SKYRL_ROOT / path)
        for path in SKYRL_IMPORTED_SOURCE_FILE_HASHES
    }
    if imported_hashes != SKYRL_IMPORTED_SOURCE_FILE_HASHES:
        raise PreflightError("row-alignment SkyRL source files differ from the last successful N20 runtime")

    source_roots = {
        "row_alignment_skyrl": ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train",
        "terminal_rlsd_overlay": TERMINAL_RLSD_OVERLAY,
        "execution_scripts": EXECUTION_SCRIPTS_ROOT,
        "runtime_overlay_scripts": RUNTIME_OVERLAY_SCRIPTS_ROOT,
        "model_free_runtime_src": MODEL_FREE_RUNTIME_SRC_ROOT,
        "n20_exec_source": N20_EXEC_ROOT,
        "skyrl_gym": SKYRL_GYM_ROOT / "skyrl_gym",
    }
    source_tree_shas = {
        name: tree_digest(code_tree_inventory(path))
        for name, path in source_roots.items()
    }
    expected_tree_shas = {
        "row_alignment_skyrl": EXPECTED["row_alignment_skyrl_tree"],
        "terminal_rlsd_overlay": EXPECTED["terminal_rlsd_overlay_tree"],
        "execution_scripts": EXPECTED["execution_scripts_tree"],
        "runtime_overlay_scripts": EXPECTED["runtime_overlay_scripts_tree"],
        "model_free_runtime_src": EXPECTED["model_free_runtime_tree"],
        "n20_exec_source": EXPECTED["n20_exec_source_tree"],
        "skyrl_gym": EXPECTED["skyrl_gym_tree"],
    }
    if source_tree_shas != expected_tree_shas:
        raise PreflightError(f"runtime source tree binding mismatch: {source_tree_shas}")

    python_env = python_environment_fingerprint()
    if sys.executable != str(PINNED_PYTHON):
        raise PreflightError(f"wrong Python executable: {sys.executable}")
    if python_env["python_version"] != EXPECTED["python"]:
        raise PreflightError(f"Python version mismatch: {python_env['python_version']}")
    if python_env["executable_sha256"] != EXPECTED["python_binary"]:
        raise PreflightError("Python interpreter binary SHA mismatch")
    if python_env["distribution_count"] != EXPECTED["python_distributions"]:
        raise PreflightError("Python distribution count mismatch")
    if python_env["distribution_fingerprint_sha256"] != EXPECTED["python_distribution_fingerprint"]:
        raise PreflightError("Python distribution metadata/RECORD fingerprint mismatch")

    missing = [path for path in pythonpath if not Path(path).is_dir()]
    if missing:
        raise PreflightError(f"missing frozen PYTHONPATH roots: {missing}")
    historical_launch = TRAIN_ROOT / "runs/seed17/hindsight/status/launch.sh"
    historical_launch_sha = sha256_file(historical_launch)
    reference_model_initialization = verify_reference_model_initialization_semantics()
    task16_critic_model = task16_critic_payload_inventory()
    return {
        "n20_trainer_sha256": trainer_sha,
        "n20_adapter_sha256": adapter_sha,
        "task96_trainer_path": str(TASK96_TRAINER.resolve(strict=True)),
        "task96_trainer_sha256": task95_trainer_sha,
        "task95_v6_trainer_sha256": old_task95_trainer_sha,
        "skyrl_commit": skyrl_head,
        "skyrl_overlay_patch_sha256": patch_sha,
        "skyrl_runtime_overlay_file_hashes": overlay_hashes,
        "skyrl_import_selected_file_hashes": imported_hashes,
        "source_tree_sha256": source_tree_shas,
        "python_environment": python_env,
        "pythonpath_environment_order": pythonpath,
        "import_precedence_order": [str(N20_EXEC_ROOT), *pythonpath],
        "historical_successful_n20_launch": {
            "launch_script_sha256": historical_launch_sha,
            "python_executable": str(PINNED_PYTHON),
            "historical_trainer_sha256": EXPECTED["historical_gatefix_trainer"],
            "current_frozen_trainer_sha256": trainer_sha,
            "trainer_bytes_identical": trainer_sha == EXPECTED["historical_gatefix_trainer"],
            "note": "Historical launch used the gatefix trainer; current preflight deliberately tests the separately frozen 001068 trainer.",
        },
        "reference_model_initialization": reference_model_initialization,
        "task16_hindsight_critic_model": task16_critic_model,
    }


def _ast_attribute_path(node: ast.AST) -> str | None:
    parts: list[str] = []
    current = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
        return ".".join(reversed(parts))
    return None


def verify_reference_model_initialization_semantics() -> dict[str, Any]:
    """Prove the pinned trainer initializes policy and KL reference from one path."""
    trainer_path = SKYRL_TRAIN_ROOT / "skyrl_train/trainer.py"
    source = trainer_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(trainer_path))
    matches: set[str] = set()
    expected_argument = "cfg.trainer.policy.model.path"
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr != "async_init_model" or not node.args:
            continue
        receiver = _ast_attribute_path(node.func.value)
        argument = _ast_attribute_path(node.args[0])
        if receiver in {"ref_model", "policy_model"} and argument == expected_argument:
            matches.add(receiver)
    if matches != {"ref_model", "policy_model"}:
        raise PreflightError(
            f"pinned trainer no longer initializes both policy and KL reference from {expected_argument}: {sorted(matches)}"
        )
    return {
        "trainer_file_sha256": sha256_file(trainer_path),
        "policy_init_argument": expected_argument,
        "reference_init_argument": expected_argument,
        "both_use_resolved_sft_model_path": True,
    }


def target_task83_process_lines(ps_text: str, *, current_pid: int) -> list[str]:
    """Find other Task83 execution/trainer processes without matching this call.

    ``prepare`` and ``preflight`` receive a bundle-root argument.  On Linux,
    ``ps`` also shows that argument in the current Python process and often in
    its SSH-launched shell ancestor.  Treating every matching argv as an
    existing run makes the launcher's own resource gate fail closed before it
    can prepare its fresh bundle.  Exclude only the current process chain for
    bundle-path matching; a trainer/run-root match remains a blocker even in
    that chain, and a separate action-mode Task83 runner remains a blocker.
    """
    rows: list[tuple[int, int, str]] = []
    for raw in ps_text.splitlines():
        parts = raw.split(maxsplit=5)
        if len(parts) < 6:
            continue
        try:
            pid, ppid = int(parts[1]), int(parts[2])
        except ValueError:
            continue
        rows.append((pid, ppid, raw))

    parent_by_pid = {pid: ppid for pid, ppid, _raw in rows}
    current_chain = {current_pid}
    cursor = current_pid
    for _ in range(len(parent_by_pid) + 1):
        parent = parent_by_pid.get(cursor)
        if parent is None or parent <= 0 or parent in current_chain:
            break
        current_chain.add(parent)
        cursor = parent

    targets: list[str] = []
    for pid, _ppid, raw in rows:
        args = raw.split(maxsplit=5)[-1] if len(raw.split(maxsplit=5)) >= 6 else ""
        if pid == current_pid:
            continue
        if (
            "turn_credit_pilot_train.py" in args
            or "task95_h_turn_credit_pilot_train.py" in args
            or str(RUN_ROOT) in args
            or str(TASK95_ROOT) in args
            or str(TASK95_SOURCE_ROOT) in args
            or str(TASK96_ROOT) in args
            or str(TASK96_SOURCE_ROOT) in args
        ):
            targets.append(raw)
            continue
        if pid in current_chain:
            continue
        if str(BUNDLE_ROOT) in args:
            targets.append(raw)
            continue

        # Detect a distinct action-bearing Python runner, but do not mistake
        # an SSH shell's quoted command string for a Python process.
        tokens = args.split()
        executable = Path(tokens[0]).name if tokens else ""
        is_python = executable in {"python", "python3"} or executable.endswith("/python") or executable.endswith("/python3")
        if is_python and any(
            Path(token).name in {
                "task83_n20_grpo_runner.py",
                "task86_grpo_runner.py",
                "task95_h_runner.py",
            }
            for token in tokens
        ):
            try:
                mode = tokens[tokens.index("--mode") + 1]
            except (ValueError, IndexError):
                mode = ""
            if mode in {"execute", "worker", "worker-spy"}:
                targets.append(raw)
    return targets


def resource_snapshot() -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise PreflightError(f"wrong host: {socket.gethostname()}")
    gpu_text = run_command(
        [
            "nvidia-smi",
            "--query-gpu=index,uuid,memory.used,utilization.gpu",
            "--format=csv,noheader",
        ]
    )
    gpu_rows = [line.strip() for line in gpu_text.splitlines() if line.strip()]
    if len(gpu_rows) != 8:
        raise PreflightError(f"expected 8 GPUs, got {len(gpu_rows)} rows")
    gpu_indices: list[str] = []
    gpu_uuids: list[str] = []
    for row in gpu_rows:
        fields = [field.strip() for field in row.split(",")]
        if len(fields) != 4 or not fields[0].isdigit() or not fields[1].startswith("GPU-"):
            raise PreflightError(f"malformed GPU identity row: {row!r}")
        gpu_indices.append(fields[0])
        gpu_uuids.append(fields[1])
        memory = fields[2].split()[0]
        if not memory.isdigit() or int(memory) != 0:
            raise PreflightError(f"GPU {fields[0]} is not memory-idle: {row!r}")
    if len(set(gpu_indices)) != 8 or len(set(gpu_uuids)) != 8:
        raise PreflightError("8 GPU rows do not identify 8 unique indices and UUIDs")
    compute_text = run_command(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"]
    )
    if compute_text:
        raise PreflightError("GPU compute process present; no launch preflight (process identity intentionally not inspected)")
    ps_text = run_command(["ps", "-eo", "user,pid,ppid,etime,stat,args"])
    target_processes = target_task83_process_lines(ps_text, current_pid=os.getpid())
    if target_processes:
        raise PreflightError(f"N20 trainer or reserved-root process already exists: {target_processes}")
    free = shutil.disk_usage("/mnt/data/ywj").free
    projected = free - DISK_RESERVATION_BYTES - EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES
    if projected < DISK_GUARD_BYTES:
        raise PreflightError(
            f"projected disk {projected} after full-run reservation and extra-writer reserve below immutable guard {DISK_GUARD_BYTES}; no cleanup permitted"
        )
    return {
        "gpu_rows": gpu_rows,
        "compute_processes": [],
        "n20_target_processes": target_processes,
        "free_bytes": free,
        "reservation_components": RESERVATION_COMPONENTS,
        "reservation_bytes": DISK_RESERVATION_BYTES,
        "extra_unaccounted_writer_reserve_bytes": EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES,
        "total_reserved_bytes": DISK_RESERVATION_BYTES + EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES,
        "projected_free_bytes": projected,
        "guard_bytes": DISK_GUARD_BYTES,
        "headroom_above_guard_bytes": projected - DISK_GUARD_BYTES,
    }


def verify_frozen_inputs() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    paths = {
        "execution_manifest": TRAIN_ROOT / "manifests/n20_execution_manifest.json",
        "n20_manifest": N20_ROOT / "n20_common_survivor_manifest.json",
        "train20": TRAIN_ROOT / "data/train20_seed17.parquet",
        "grpo_config": TRAIN_ROOT / "configs/grpo.json",
        "endpoint_manifest": TRAIN_ROOT / "manifests/n20_report_eval_manifest.json",
        "provenance": TRAIN_ROOT / "manifests/train20_seed17_source_only.provenance.jsonl",
        "n36_manifest": FREEZE_ROOT / "monday_n36_pilot_train_manifest.json",
        "teacher_manifest": FREEZE_ROOT / "monday_teacher_guideline_manifest.json",
        "dev_split": FREEZE_ROOT / "monday_dev4_dev6_split.json",
    }
    actual = {name: sha256_file(path) for name, path in paths.items()}
    if actual != {name: EXPECTED[name] for name in paths}:
        raise PreflightError(f"frozen file hash mismatch: {actual}")
    n20 = json.loads(paths["n20_manifest"].read_text(encoding="utf-8"))
    execution = json.loads(paths["execution_manifest"].read_text(encoding="utf-8"))
    endpoint = json.loads(paths["endpoint_manifest"].read_text(encoding="utf-8"))
    canonical_body = {key: value for key, value in n20.items() if key != "canonical_manifest_sha256"}
    canonical = hashlib.sha256(
        json.dumps(canonical_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if canonical != EXPECTED["n20_canonical"] or n20.get("canonical_manifest_sha256") != canonical:
        raise PreflightError("canonical N20 manifest digest mismatch")
    if n20.get("status") != "N20_SELECTION_FROZEN_PENDING_MODEL_FREE_RUNTIME_PREFLIGHT":
        raise PreflightError(f"unexpected N20 status {n20.get('status')!r}")
    if execution.get("status") != "N20_SEED17_PRELAUNCH_ASSETS_STAGED":
        raise PreflightError(f"unexpected execution status {execution.get('status')!r}")
    if execution.get("training_data_sha256") != EXPECTED["train20"]:
        raise PreflightError("execution manifest data binding mismatch")
    if endpoint.get("status") != "FROZEN_BEFORE_FIRST_N20_MODEL_CALL" or len(endpoint.get("entries", [])) != 40:
        raise PreflightError("frozen endpoint manifest is not 40 entries")
    # Read only task IDs and eval slots from the frozen endpoint manifest; do
    # not inspect gold, expected outputs, or any result/outcome data.
    endpoint_keys = [(row["task_id"], row["eval_slot"]) for row in endpoint["entries"]]
    if len(endpoint_keys) != len(set(endpoint_keys)):
        raise PreflightError("duplicate endpoint task/slot key")
    schedule = verify_n20_schedule(n20, execution)
    sft_initialization = verify_sft_initialization_provenance(n20, endpoint)
    config = json.loads(paths["grpo_config"].read_text(encoding="utf-8"))
    return {
        "hashes": actual,
        "canonical_sha256": canonical,
        "schedule": schedule,
        "sft_initialization": sft_initialization,
    }, execution, config


class _InitializeRayBoundaryReached(Exception):
    pass


def verify_task95_config_negative_control() -> dict[str, Any]:
    """Prove the exact consumed Task95 config is rejected by the Task96 guard."""
    if TASK95_V6_CONFIG.is_symlink() or not TASK95_V6_CONFIG.is_file():
        raise PreflightError("consumed Task95 V6 resolved config is missing or unsafe")
    old_config = json.loads(TASK95_V6_CONFIG.read_text(encoding="utf-8"))
    top = old_config.get("turn_credit", {}).get("condition")
    nested = old_config.get("trainer", {}).get("turn_credit", {}).get("condition")
    if (top, nested) != ("grpo", "hindsight"):
        raise PreflightError(f"Task95 negative-control bytes changed unexpectedly: top={top!r}, nested={nested!r}")
    spec = importlib.util.spec_from_file_location("task96_negative_control", TASK96_TRAINER)
    if spec is None or spec.loader is None:
        raise PreflightError("cannot import Task96 method guard for the Task95 negative control")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        module.task96_assert_hindsight_method(old_config)
    except RuntimeError as exc:
        return {
            "status": "PASS_TASK95_CONFIG_REJECTED",
            "task95_config_sha256": sha256_file(TASK95_V6_CONFIG),
            "observed_top_level_condition": top,
            "observed_nested_condition": nested,
            "rejection": str(exc),
            "model_calls": 0,
            "claim_created": False,
        }
    raise PreflightError("Task96 method guard incorrectly accepted the consumed Task95 GRPO config")


def validate_reserved_root_state(*, prepared_bundle_root: Path | None = None) -> dict[str, bool]:
    """Enforce absent roots for prepare, or one exact existing bundle for recheck."""
    if RUN_ROOT.exists() or RUN_ROOT.is_symlink():
        raise PreflightError("reserved run root exists; no new execution may proceed")
    if TASK96_SOURCE_ROOT.is_symlink() or not TASK96_SOURCE_ROOT.is_dir():
        raise PreflightError("Task96 source root must be an existing real directory")
    if TASK96_TRAINER.is_symlink() or not TASK96_TRAINER.is_file():
        raise PreflightError("Task96 trainer must be an existing regular file")
    observed_task95_sha = sha256_file(TASK95_TRAINER)
    if observed_task95_sha != TASK95_TRAINER_SHA256:
        raise PreflightError(
            f"Task96 trainer hash differs from the frozen candidate: {observed_task95_sha}"
        )
    if TASK95_V6_TRAINER.is_symlink() or sha256_file(TASK95_V6_TRAINER) != TASK95_V6_TRAINER_SHA256:
        raise PreflightError("consumed Task95 V6 source evidence is not byte-identical")
    if prepared_bundle_root is None:
        if BUNDLE_ROOT.exists() or BUNDLE_ROOT.is_symlink():
            raise PreflightError("reserved new bundle root is no longer absent; do not overwrite")
        return {"run_root_absent": True, "bundle_root_absent": True, "prepared_bundle_root_matches": False}

    expected = BUNDLE_ROOT.resolve(strict=False)
    candidate = Path(prepared_bundle_root)
    if candidate.is_symlink() or not candidate.is_dir():
        raise PreflightError("prepared bundle root must be an existing real directory")
    if candidate.resolve(strict=True) != expected:
        raise PreflightError("prepared bundle root differs from the exact reserved bundle path")
    if BUNDLE_ROOT.is_symlink() or not BUNDLE_ROOT.is_dir():
        raise PreflightError("reserved prepared bundle root is not a real directory")
    return {"run_root_absent": True, "bundle_root_absent": False, "prepared_bundle_root_matches": True}


def validate_actual_entrypoint(
    overlay: dict[str, Any], *, prepared_bundle_root: Path | None = None
) -> dict[str, Any]:
    """Call the Task96 trainer main() through validate_cfg, blocking Ray init."""
    if sys.executable != str(PINNED_PYTHON):
        raise PreflightError(f"must run with exact pinned interpreter {PINNED_PYTHON}; got {sys.executable}")
    os.environ["CUDA_VISIBLE_DEVICES"] = ""
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
    pythonpath = [str(path) for path in PYTHONPATH_ENV_ROOTS]
    apply_runtime_pythonpath()
    ordered_prefix = [str(N20_EXEC_ROOT), *[str(path) for path in PYTHONPATH_ENV_ROOTS]]

    import ray
    import torch
    import skyrl_train
    import skyrl_gym
    import skyrl_train.utils as skyrl_utils
    from omegaconf import OmegaConf
    import importlib.util

    expected_skyrl_train = (ROW_ALIGNMENT_SKYRL_ROOT / "skyrl_train" / "__init__.py").resolve()
    expected_skyrl_gym = (SKYRL_GYM_ROOT / "skyrl_gym" / "__init__.py").resolve()
    if Path(skyrl_train.__file__).resolve() != expected_skyrl_train:
        raise PreflightError(f"SkyRL train import resolved unexpectedly: {skyrl_train.__file__}")
    if Path(skyrl_gym.__file__).resolve() != expected_skyrl_gym:
        raise PreflightError(f"SkyRL Gym import resolved unexpectedly: {skyrl_gym.__file__}")

    ray_init_calls: list[int] = []

    def forbid_ray_init(*args: Any, **kwargs: Any) -> None:
        ray_init_calls.append(1)
        raise PreflightError("ray.init() was called during preflight")

    ray.init = forbid_ray_init  # type: ignore[assignment]
    validated: dict[str, Any] = {}

    def stop_at_initialize_ray(cfg: Any) -> None:
        validated["config"] = OmegaConf.to_container(cfg, resolve=True)
        raise _InitializeRayBoundaryReached()

    skyrl_utils.initialize_ray = stop_at_initialize_ray  # type: ignore[assignment]
    actual_trainer_sha = sha256_file(TASK96_TRAINER)
    if actual_trainer_sha != TASK95_TRAINER_SHA256:
        raise PreflightError(
            f"Task96 trainer source SHA differs from the frozen candidate: {actual_trainer_sha}"
        )
    spec = importlib.util.spec_from_file_location("task96_hindsight_entrypoint", TASK96_TRAINER)
    if spec is None or spec.loader is None:
        raise PreflightError("cannot load exact N20 runtime entrypoint")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    temp_config_path: str | None = None
    temp_directory: tempfile.TemporaryDirectory[str] | None = None
    if prepared_bundle_root is not None:
        config_path = Path(prepared_bundle_root) / "resolved_grpo.json"
        if config_path.is_symlink() or not config_path.is_file():
            raise PreflightError("sealed Task96 resolved_grpo.json is absent or is a symlink")
        config_bytes = config_path.read_bytes()
        if json.loads(config_bytes.decode("utf-8")) != overlay:
            raise PreflightError("sealed Task96 resolved_grpo.json differs from the frozen operational overlay")
    else:
        temp_directory = tempfile.TemporaryDirectory(prefix="task96_method_preflight_")
        config_path = Path(temp_directory.name) / "resolved_grpo.json"
        config_bytes = (json.dumps(overlay, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        config_path.write_bytes(config_bytes)
        temp_config_path = str(config_path)
    old_argv = sys.argv[:]
    strict_before = os.environ.get("TASK95_HINDSIGHT_STRICT_GATE")
    try:
        sys.argv = [str(TASK96_TRAINER), "--resolved-config", str(config_path)]
        os.environ["TASK95_HINDSIGHT_STRICT_GATE"] = "1"
        try:
            module.main()
        except _InitializeRayBoundaryReached:
            pass
        else:
            raise PreflightError("frozen entrypoint did not stop at initialize_ray boundary")
    finally:
        sys.argv = old_argv
        if strict_before is None:
            os.environ.pop("TASK95_HINDSIGHT_STRICT_GATE", None)
        else:
            os.environ["TASK95_HINDSIGHT_STRICT_GATE"] = strict_before
        if temp_directory is not None:
            temp_directory.cleanup()
    if not validated:
        raise PreflightError("actual entrypoint did not expose the validated config")
    if ray_init_calls:
        raise PreflightError("Ray initialization was attempted")
    if ray.is_initialized():
        raise PreflightError("Ray unexpectedly initialized")
    if torch.cuda.is_initialized():
        raise PreflightError("CUDA unexpectedly initialized")
    if any(name == "vllm" or name.startswith("vllm.") for name in sys.modules):
        raise PreflightError("vLLM was imported during model-free preflight")
    root_state = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    return {
        "actual_entrypoint": str(TASK96_TRAINER),
        "effective_method": {
            "resolved_top_level": validated["config"]["turn_credit"]["condition"],
            "resolved_nested": validated["config"]["trainer"]["turn_credit"]["condition"],
            "strict_gate_environment": "1",
        },
        "actual_entrypoint_sha256": actual_trainer_sha,
        "resolved_skyrl_train_module": str(Path(skyrl_train.__file__).resolve()),
        "resolved_skyrl_gym_module": str(Path(skyrl_gym.__file__).resolve()),
        "effective_sys_path_prefix": sys.path[: len(ordered_prefix)],
        "argv_exercised": [str(TASK96_TRAINER), "--resolved-config", str(config_path)],
        "resolved_config_path": str(config_path),
        "resolved_config_loaded_from_sealed_bundle": prepared_bundle_root is not None,
        "boundary_reached": "validate_cfg PASS, immediately intercepted initialize_ray(cfg)",
        "ray_init_calls": len(ray_init_calls),
        "ray_initialized": ray.is_initialized(),
        "torch_cuda_initialized": torch.cuda.is_initialized(),
        "vllm_imported": any(name == "vllm" or name.startswith("vllm.") for name in sys.modules),
        "resolved_config_file_sha256": hashlib.sha256(config_bytes).hexdigest(),
        "resolved_config_canonical_sha256": hashlib.sha256(
            json.dumps(overlay, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        ).hexdigest(),
        "temporary_config_removed": not Path(temp_config_path).exists() if temp_config_path else True,
        "validated_effective_override_existing_update_group": validated["config"]["generator"]["override_existing_update_group"],
        "reserved_root_state": root_state,
    }


def run_remote_preflight(*, prepared_bundle_root: Path | None = None) -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise PreflightError(f"wrong host: {socket.gethostname()}")
    if sys.executable != str(PINNED_PYTHON):
        raise PreflightError(f"wrong Python executable: {sys.executable}")
    root_state = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    frozen, execution, base = verify_frozen_inputs()
    overlay, config_changes = operational_overlay(base)
    validate_scientific_fields(overlay, execution)
    model, sif_hashes = verify_model_and_sifs(json.loads((N20_ROOT / "n20_common_survivor_manifest.json").read_text()))
    sources = verify_sources()
    resources = resource_snapshot()
    actual_entrypoint = validate_actual_entrypoint(overlay, prepared_bundle_root=prepared_bundle_root)
    root_state_after = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    if root_state_after != root_state:
        raise PreflightError("reserved root state changed during model-free preflight")
    return {
        "status": "TASK96_HINDSIGHT_PREFLIGHT_PASS_NO_CLAIM",
        "host": socket.gethostname(),
        "created_utc": run_command(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]),
        "frozen_inputs": frozen,
        "schedule": frozen["schedule"],
        "sft_initialization": frozen["sft_initialization"],
        "sif_count_and_hashes": sif_hashes,
        "qwen3_8b_inventory": model,
        "source_environment": sources,
        "operational_config_diff": config_changes,
        "config_changed_paths": sorted(config_diff_paths(base, overlay)),
        "resolved_config_canonical_sha256": actual_entrypoint["resolved_config_canonical_sha256"],
        "actual_entrypoint_validation": actual_entrypoint,
        "resource_snapshot": resources,
        **root_state_after,
        "claim_created": False,
        "RUN_STARTED_created": False,
        "model_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "critic_calls": 0,
        "teacher_forwards": 0,
        "endpoint_trajectories": 0,
        "training_authorization_created": False,
        "scientific_result": False,
    }


def compact_attestation(result: dict[str, Any]) -> dict[str, Any]:
    sources = result["source_environment"]
    python_env = sources["python_environment"]
    compact_python = {key: value for key, value in python_env.items() if key != "distributions"}
    return {
        "status": result["status"],
        "host": result["host"],
        "created_utc": result["created_utc"],
        "frozen_inputs": result["frozen_inputs"],
        "schedule": result["schedule"],
        "sft_initialization": result["sft_initialization"],
        "n20_sif_count": len(result["sif_count_and_hashes"]),
        "n20_sif_sha256_by_task": result["sif_count_and_hashes"],
        "qwen3_8b_inventory": result["qwen3_8b_inventory"],
        "source_environment": {
            "n20_trainer_sha256": sources["n20_trainer_sha256"],
            "n20_adapter_sha256": sources["n20_adapter_sha256"],
            "skyrl_commit": sources["skyrl_commit"],
            "skyrl_overlay_patch_sha256": sources["skyrl_overlay_patch_sha256"],
            "skyrl_runtime_overlay_file_hashes": sources["skyrl_runtime_overlay_file_hashes"],
            "skyrl_import_selected_file_hashes": sources["skyrl_import_selected_file_hashes"],
            "source_tree_sha256": sources["source_tree_sha256"],
            "python_environment": compact_python,
            "pythonpath_environment_order": sources["pythonpath_environment_order"],
            "import_precedence_order": sources["import_precedence_order"],
            "historical_successful_n20_launch": sources["historical_successful_n20_launch"],
            "reference_model_initialization": sources["reference_model_initialization"],
        },
        "operational_config_diff": result["operational_config_diff"],
        "config_changed_paths": result["config_changed_paths"],
        "resolved_config_canonical_sha256": result["resolved_config_canonical_sha256"],
        "actual_entrypoint_validation": result["actual_entrypoint_validation"],
        "resource_snapshot": result["resource_snapshot"],
        "run_root_absent": result["run_root_absent"],
        "bundle_root_absent": result["bundle_root_absent"],
        "claim_created": result["claim_created"],
        "RUN_STARTED_created": result["RUN_STARTED_created"],
        "model_calls": result["model_calls"],
        "generation_requests": result["generation_requests"],
        "optimizer_updates": result["optimizer_updates"],
        "critic_calls": result["critic_calls"],
        "teacher_forwards": result["teacher_forwards"],
        "endpoint_trajectories": result["endpoint_trajectories"],
        "training_authorization_created": result["training_authorization_created"],
        "scientific_result": result["scientific_result"],
    }


def verify_frozen_inputs() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Task86 schedule/M2 bindings over the untouched Task83 runtime inputs."""
    paths = {
        "task83_execution_manifest": TRAIN_ROOT / "manifests/n20_execution_manifest.json",
        "task83_n20_manifest": N20_ROOT / "n20_common_survivor_manifest.json",
        "task83_train20": TRAIN_ROOT / "data/train20_seed17.parquet",
        "task83_grpo_config": TRAIN_ROOT / "configs/grpo.json",
        "task86_split": TASK86_SPLIT_MANIFEST,
        "task86_schedule": TASK86_SCHEDULE_MANIFEST,
        "task86_train_parquet": TASK86_TRAIN_PARQUET,
    }
    actual = {name: sha256_file(path) for name, path in paths.items()}
    if actual["task83_execution_manifest"] != EXPECTED["execution_manifest"]:
        raise PreflightError("Task83 frozen N20 execution manifest changed")
    if actual["task83_n20_manifest"] != EXPECTED["n20_manifest"]:
        raise PreflightError("Task83 frozen N20 manifest changed")
    if actual["task83_train20"] != EXPECTED["train20"]:
        raise PreflightError("Task83 frozen source training parquet changed")
    if actual["task83_grpo_config"] != EXPECTED["grpo_config"]:
        raise PreflightError("Task83 frozen GRPO config changed")
    if actual["task86_split"] != "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e":
        raise PreflightError("Task86 frozen split manifest changed")

    n20 = json.loads(paths["task83_n20_manifest"].read_text(encoding="utf-8"))
    task83_execution = json.loads(paths["task83_execution_manifest"].read_text(encoding="utf-8"))
    n20_canonical_body = {key: value for key, value in n20.items() if key != "canonical_manifest_sha256"}
    n20_canonical = hashlib.sha256(
        json.dumps(n20_canonical_body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    if n20_canonical != EXPECTED["n20_canonical"] or n20.get("canonical_manifest_sha256") != n20_canonical:
        raise PreflightError("Task83 frozen N20 common-survivor manifest canonical digest mismatch")
    split = json.loads(paths["task86_split"].read_text(encoding="utf-8"))
    schedule_manifest = json.loads(paths["task86_schedule"].read_text(encoding="utf-8"))
    claimed_schedule_sha = schedule_manifest.pop("canonical_sha256", None)
    observed_schedule_sha = hashlib.sha256(
        json.dumps(schedule_manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    schedule_manifest["canonical_sha256"] = claimed_schedule_sha
    if claimed_schedule_sha != observed_schedule_sha:
        raise PreflightError("Task86 schedule manifest canonical SHA mismatch")
    builder_path = Path(__file__).with_name("build_task86_grpo_schedule.py")
    if schedule_manifest.get("schedule_builder_sha256") != sha256_file(builder_path):
        raise PreflightError("Task86 schedule builder source SHA differs from its frozen manifest")
    if schedule_manifest.get("task86_split_manifest_sha256") != actual["task86_split"]:
        raise PreflightError("Task86 schedule does not bind the frozen split manifest")
    if schedule_manifest.get("source_task83_execution_manifest_sha256") != actual["task83_execution_manifest"]:
        raise PreflightError("Task86 schedule does not bind the frozen Task83 execution manifest")
    if split.get("source", {}).get("n20_manifest_file_sha256") != actual["task83_execution_manifest"]:
        raise PreflightError("Task86 split does not bind the frozen Task83 execution manifest")
    if split.get("source", {}).get("n20_manifest_canonical_sha256") != task83_execution.get("frozen_n20_manifest_canonical_sha256"):
        raise PreflightError("Task86 split source canonical Task83 execution manifest identity differs")
    if task83_execution.get("frozen_n20_manifest_canonical_sha256") != n20_canonical:
        raise PreflightError("Task83 execution manifest does not bind the frozen common-survivor manifest")
    if split.get("source", {}).get("training_parquet_sha256") != actual["task83_train20"]:
        raise PreflightError("Task86 split source parquet identity differs from frozen Task83 training data")
    if schedule_manifest.get("source_task83_parquet_sha256") != actual["task83_train20"]:
        raise PreflightError("Task86 schedule does not bind the frozen Task83 source parquet")
    if schedule_manifest.get("source_task83_parquet") != str(paths["task83_train20"]):
        raise PreflightError("Task86 schedule source parquet path differs from the frozen Task83 input")
    train_ids = list(split.get("train_task_ids", []))
    heldout_ids = list(split.get("heldout_eval_task_ids", []))
    if len(train_ids) != 10 or len(set(train_ids)) != 10 or set(train_ids) & set(heldout_ids):
        raise PreflightError("Task86 train/heldout split is malformed or overlapping")
    if schedule_manifest.get("task86_train_task_ids_in_frozen_order") != train_ids:
        raise PreflightError("Task86 schedule train task order differs from the frozen split")
    if schedule_manifest.get("task86_heldout_task_ids") != heldout_ids:
        raise PreflightError("Task86 schedule heldout task order differs from the frozen split")
    frozen_schedule = split.get("grpo_schedule", {})
    if (
        frozen_schedule.get("seed") != 17
        or frozen_schedule.get("updates") != 5
        or frozen_schedule.get("tasks_per_update") != 4
        or frozen_schedule.get("rollouts_per_task") != 4
        or frozen_schedule.get("total_rollouts") != 80
        or frozen_schedule.get("task_selection") != schedule_manifest.get("schedule_rule")
    ):
        raise PreflightError("Task86 derived schedule does not exactly match the frozen GRPO schedule contract")
    entries = schedule_manifest.get("entries", [])
    if len(entries) != 20 or len(schedule_manifest.get("task86_train_task_ids_in_frozen_order", [])) != 10:
        raise PreflightError("Task86 GRPO schedule must contain 20 rows and 10 unique train IDs")
    flatten = [str(row.get("task_id")) for row in entries]
    schedule: list[dict[str, Any]] = []
    for update in range(1, 6):
        group = [str(row["task_id"]) for row in entries if int(row.get("update", 0)) == update]
        if len(group) != 4 or len(set(group)) != 4:
            raise PreflightError(f"Task86 update {update} does not contain four distinct prompts")
        expected_group = [train_ids[(2 * (update - 1) + j) % 10] for j in range(4)]
        if group != expected_group:
            raise PreflightError(f"Task86 update {update} differs from the reward-independent frozen selection rule")
        schedule.append({"update": update, "task_ids": group, "tasks": group})
    if any(task_id not in train_ids for task_id in flatten) or any(task_id in heldout_ids for task_id in flatten):
        raise PreflightError("Task86 GRPO schedule contains a non-train or heldout task")
    counts = {task_id: flatten.count(task_id) for task_id in train_ids}
    if any(value != 2 for value in counts.values()):
        raise PreflightError("each Task86 training task must occur in exactly two updates")
    if schedule_manifest.get("derived_parquet_sha256") != actual["task86_train_parquet"]:
        raise PreflightError("Task86 derived parquet SHA differs from its schedule manifest")
    if schedule_manifest.get("derived_parquet_rows") != 20:
        raise PreflightError("Task86 derived parquet row count is not 20")
    if (
        schedule_manifest.get("total_fresh_rollouts") != 80
        or schedule_manifest.get("seed") != 17
        or schedule_manifest.get("updates") != 5
        or schedule_manifest.get("tasks_per_update") != 4
        or schedule_manifest.get("rollouts_per_task") != 4
        or schedule_manifest.get("optimizer_update_cap") != 10
        or schedule_manifest.get("rollout_cap") != 160
        or schedule_manifest.get("model_path") != str(MODEL_ROOT)
    ):
        raise PreflightError("Task86 GRPO budget/seed differs from the frozen Issue #1 plan")

    parquet_rows = _read_parquet_identity_rows(TASK86_TRAIN_PARQUET)
    if len(parquet_rows) != len(entries):
        raise PreflightError("Task86 schedule manifest and actual parquet row counts differ")
    for index, (row, entry) in enumerate(zip(parquet_rows, entries)):
        info = row.get("extra_info") or {}
        if (row.get("env_class") != TERMIGEN_ENV_ID
                or info.get("task_id") != entry.get("task_id")
                or int(info.get("schedule_update", -1)) != int(entry.get("update", -2))
                or int(info.get("pilot_schedule_row", -1)) != index):
            raise PreflightError(f"Task86 scheduled parquet row {index} differs from its manifest")
        identity = _task86_input_sha256(row)
        if identity != entry.get("task_input_sha256"):
            raise PreflightError(f"Task86 prompt/environment identity changed at row {index}")
        if entry.get("rollouts") != 4 or entry.get("fresh_environment_and_generation_required") is not True:
            raise PreflightError(f"Task86 row {index} does not require four fresh rollouts")

    sft_auth = json.loads(TASK86_SFT_AUTH.read_text(encoding="utf-8"))
    sft_claim = json.loads(TASK86_SFT_CLAIM.read_text(encoding="utf-8"))
    sft_receipt = json.loads(TASK86_SFT_RECEIPT.read_text(encoding="utf-8"))
    merge_claim = json.loads(TASK86_MERGE_CLAIM.read_text(encoding="utf-8"))
    merge_receipt = json.loads(TASK86_MERGE_RECEIPT.read_text(encoding="utf-8"))
    if sft_receipt.get("status") != "TASK86_SFT_ADAPTER_COMPLETE" or sft_receipt.get("global_step") != 17 or sft_receipt.get("optimizer_updates") != 17:
        raise PreflightError("Task86 Recovery-03 SFT receipt does not prove 17 applied updates")
    if sft_receipt.get("real_sft_action_examples") != 135 or sft_receipt.get("endpoint_evaluations") != 0:
        raise PreflightError("Task86 SFT receipt sample/evaluation boundary is invalid")
    if sft_auth.get("attempt_id") != "RECOVERY03" or sft_auth.get("recovery04") is not False:
        raise PreflightError("Task86 SFT authorization identity is not Recovery-03")
    validate_recovery03_sft_claim(sft_claim)
    if merge_receipt.get("status") != "TASK86_M2_RECOVERY03_MERGE_COMPLETE" or merge_claim.get("status") != "CLAIM_CONSUMED":
        raise PreflightError("Task86 M2 merge receipt/claim is incomplete")
    if merge_receipt.get("merged_model_root") != str(MODEL_ROOT) or merge_receipt.get("merged_tree_inventory_sha256") != M2_TREE_SHA256:
        raise PreflightError("Task86 M2 path or sealed tree identity differs")
    if schedule_manifest.get("m2_model_tree_sha256") != M2_TREE_SHA256:
        raise PreflightError("Task86 schedule does not bind the sealed M2 tree")
    if schedule_manifest.get("m2_merge_receipt_sha256") != sha256_file(TASK86_MERGE_RECEIPT):
        raise PreflightError("Task86 schedule does not bind the M2 merge receipt")
    if merge_receipt.get("sft_receipt_sha256") != sha256_file(TASK86_SFT_RECEIPT):
        raise PreflightError("M2 receipt does not bind the completed Task86 SFT receipt")
    if merge_receipt.get("base_model_tree_sha256") != EXPECTED["model_tree"] or merge_receipt.get("m2_tree_differs_from_m0_bytes") is not True:
        raise PreflightError("M2 does not bind the frozen M0 initialization")
    if any(merge_receipt.get(key) != 0 for key in ("optimizer_updates", "generation", "forward_calls", "endpoint_evaluations")):
        raise PreflightError("CPU merge receipt contains unexpected model activity")

    adapter_rows, adapter_bytes, adapter_inventory_sha = receipt_tree_inventory(TASK86_ADAPTER_ROOT)
    m2_rows, m2_bytes, m2_tree = task86_merged_tree_inventory(MODEL_ROOT)
    if (m2_tree, len(m2_rows), m2_bytes) != (M2_TREE_SHA256, 14, M2_TREE_BYTES):
        raise PreflightError("M2 live file inventory does not match the merge receipt")
    if m2_rows != merge_receipt.get("merged_files"):
        raise PreflightError("M2 live per-file inventory differs from the sealed merge receipt")
    if merge_receipt.get("adapter_sha256") != sft_receipt.get("adapter_sha256"):
        raise PreflightError("M2 merge does not bind the SFT adapter identity")
    evidence_sha = {
        "sft_manifest": str(sft_auth.get("data_manifest_sha256", "")),
        "sft_auth": sha256_file(TASK86_SFT_AUTH),
        "sft_claim": sha256_file(TASK86_SFT_CLAIM),
        "sft_launch_receipt": sha256_file(TASK86_SFT_RECEIPT),
        "sft_training_log": sha256_file(TASK86_SFT_RUN_ROOT / "torchrun.log"),
        "sft_merge_recovery_receipt": sha256_file(TASK86_MERGE_RECEIPT),
        "sft_merge_recovery_auth": sha256_file(TASK86_SFT_AUTH),
        "sft_merge_recovery_claim": sha256_file(TASK86_MERGE_CLAIM),
    }
    if any(len(value) != 64 for value in evidence_sha.values()):
        raise PreflightError("Task86 SFT/M2 evidence hashes are incomplete")
    sft_init = {
        "sft_merged_model_tree_sha256": m2_tree,
        "sft_adapter_inventory_sha256": adapter_inventory_sha,
        "sft_adapter_inventory_files": len(adapter_rows),
        "sft_adapter_inventory_bytes": adapter_bytes,
        "evidence_sha256": evidence_sha,
        "sft_training_updates": 17,
        "task86_m2_merge_receipt_sha256": evidence_sha["sft_merge_recovery_receipt"],
        "reference_model_initialization": "pinned Task83 trainer initializes both policy_model and ref_model from resolved trainer.policy.model.path; resolved path is Task86 M2",
    }
    base = json.loads((TRAIN_ROOT / "configs/grpo.json").read_text(encoding="utf-8"))
    schedule_summary = {
        "tasks": 10,
        "scheduled_prompt_rows": 20,
        "updates": 5,
        "tasks_per_update": 4,
        "rollouts_per_task": 4,
        "trajectories_per_update": 16,
        "training_trajectories": 80,
        "task_counts": counts,
        "schedule_sha256": claimed_schedule_sha,
        "derived_parquet_sha256": actual["task86_train_parquet"],
    }
    execution = {
        "n20_task_count": 20,
        "n20_task_ids": flatten,
        "schedule": schedule,
        "training_seed": 17,
        "rollouts_per_task": 4,
        "updates_per_method": 5,
        "trajectories_per_method": 80,
        "task86_train_task_count": 10,
        "heldout_task_ids": heldout_ids,
    }
    frozen = {"hashes": actual, "canonical_sha256": claimed_schedule_sha, "schedule": schedule_summary, "sft_initialization": sft_init}
    return frozen, execution, base


def _read_parquet_identity_rows(path: Path) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq
    return pq.read_table(path).to_pylist()


def _task86_input_sha256(row: dict[str, Any]) -> str:
    extra = dict(row.get("extra_info") or {})
    extra.pop("schedule_update", None)
    extra.pop("pilot_schedule_row", None)
    payload = {"prompt": row.get("prompt"), "env_class": row.get("env_class"), "reward_spec": row.get("reward_spec"), "extra_info": extra}
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def validate_recovery03_sft_claim(claim: dict[str, Any]) -> None:
    """Fail closed on the exact one-shot fields emitted by the Recovery-03 runner."""
    if (
        claim.get("schema") != "TASK86_SFT_RECOVERY03_ONE_SHOT_CLAIM_V1"
        or claim.get("attempt_id") != "RECOVERY03"
        or claim.get("status") != "CLAIM_CONSUMED"
        or claim.get("retry") is not False
        or claim.get("resume") is not False
    ):
        raise PreflightError("Task86 SFT claim is not a completed no-retry one-shot")


def verify_model_and_sifs(n20: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    rows, total_bytes, tree_sha = task86_merged_tree_inventory(MODEL_ROOT)
    merge_receipt = json.loads(TASK86_MERGE_RECEIPT.read_text(encoding="utf-8"))
    if (tree_sha, len(rows), total_bytes) != (M2_TREE_SHA256, 14, M2_TREE_BYTES):
        raise PreflightError("Task86 M2 live inventory differs from the sealed merge receipt")
    if rows != merge_receipt.get("merged_files"):
        raise PreflightError("Task86 M2 live per-file inventory differs from the merge receipt")
    sif_hashes: dict[str, str] = {}
    for task in n20["tasks"]:
        task_id, path, expected = task["task_id"], Path(task["sif_path"]), task["sif_sha256"]
        if not path.is_file() or sha256_file(path) != expected:
            raise PreflightError(f"Task86 training SIF identity mismatch for {task_id}: {path}")
        sif_hashes[task_id] = expected
    if len(sif_hashes) != 10:
        raise PreflightError("Task86 must bind exactly the ten training-task SIFs")
    return {"tree_sha256": tree_sha, "file_count": len(rows), "total_bytes": total_bytes, "files": rows}, sif_hashes


def resource_snapshot() -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise PreflightError(f"wrong host: {socket.gethostname()}")
    gpu_text = run_command(["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"])
    gpu_rows = [line.strip() for line in gpu_text.splitlines() if line.strip()]
    expected_uuids = EXPECTED_GPU_UUIDS
    if len(gpu_rows) != 8:
        raise PreflightError(f"expected exactly eight RTX4090 inventory rows, observed {len(gpu_rows)}")
    observed_uuids = set()
    for row in gpu_rows:
        fields = [item.strip() for item in row.split(",")]
        if len(fields) != 4 or not fields[0].isdigit() or not fields[2].startswith("0 MiB"):
            raise PreflightError(f"a GPU is not fully idle: {row}")
        observed_uuids.add(fields[1])
    if observed_uuids != expected_uuids:
        raise PreflightError("GPU UUID inventory differs from the eight intended server GPUs")
    compute_text = run_command(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"])
    if compute_text:
        raise PreflightError(f"GPU compute PID present; preserve ownership and stop: {compute_text}")
    ps_text = run_command(["ps", "-eo", "user,pid,ppid,etime,stat,args"])
    target = target_task83_process_lines(ps_text, current_pid=os.getpid())
    if target:
        raise PreflightError(f"Task95 or frozen training process already exists: {target}")
    available_ram = int(run_command(["awk", "/MemAvailable/ {printf \"%.0f\\n\", $2*1024}", "/proc/meminfo"]))
    free = shutil.disk_usage("/mnt/data/ywj").free
    reservation = DISK_RESERVATION_BYTES + EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES
    projected = free - reservation
    if available_ram < 64 * 1024**3:
        raise PreflightError(f"available RAM below 64 GiB runtime floor: {available_ram}")
    if projected < DISK_GUARD_BYTES:
        raise PreflightError(
            f"Task95 projected disk {projected} is below the frozen 64 GiB floor after full reservation: "
            f"free={free}, reservation={reservation}"
        )
    if not os.access("/mnt/data/ywj", os.W_OK | os.X_OK):
        raise PreflightError("Task86 output parent is not writable")
    return {
        "gpu_rows": gpu_rows, "gpu_compute_apps": [], "task95_related_processes": [],
        "available_ram_bytes": available_ram, "free_disk_bytes": free,
        "reservation_components": RESERVATION_COMPONENTS,
        "reservation_bytes": reservation,
        "projected_free_bytes": projected,
        "disk_guard_bytes": DISK_GUARD_BYTES,
        "extra_unaccounted_writer_reserve_bytes": EXTRA_UNACCOUNTED_WRITER_RESERVE_BYTES,
        "headroom_above_guard_bytes": projected - DISK_GUARD_BYTES,
        "historical_1tb_floor_applied": False,
    }


def run_remote_preflight(*, prepared_bundle_root: Path | None = None) -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031" or sys.executable != str(PINNED_PYTHON):
        raise PreflightError(f"wrong Task95 host or interpreter: {socket.gethostname()} {sys.executable}")
    roots_before = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    task95_negative_control = verify_task95_config_negative_control()
    frozen, execution, base = verify_frozen_inputs()
    overlay, changes = operational_overlay(base)
    validate_scientific_fields(overlay, execution)
    schedule = json.loads(TASK86_SCHEDULE_MANIFEST.read_text(encoding="utf-8"))
    task_rows = []
    seen: set[str] = set()
    for entry in schedule["entries"]:
        task_id = entry["task_id"]
        if task_id in seen:
            continue
        seen.add(task_id)
        task_rows.append({"task_id": task_id, "sif_path": entry["sif_path"], "sif_sha256": entry["sif_sha256"]})
    model, sif_hashes = verify_model_and_sifs({"tasks": task_rows})
    sources = verify_sources()
    resources = resource_snapshot()
    actual_entrypoint = validate_actual_entrypoint(overlay, prepared_bundle_root=prepared_bundle_root)
    roots_after = validate_reserved_root_state(prepared_bundle_root=prepared_bundle_root)
    if roots_before != roots_after:
        raise PreflightError("Task95 run/bundle roots changed during preflight")
    return {
        "status": "TASK96_HINDSIGHT_PREFLIGHT_PASS_NO_CLAIM",
        "host": socket.gethostname(), "created_utc": run_command(["date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]),
        "frozen_inputs": frozen, "schedule": frozen["schedule"], "sft_initialization": frozen["sft_initialization"],
        "sif_count_and_hashes": sif_hashes, "qwen3_8b_inventory": model, "source_environment": sources,
        "operational_config_diff": changes, "config_changed_paths": sorted(config_diff_paths(base, overlay)),
        "resolved_config_canonical_sha256": actual_entrypoint["resolved_config_canonical_sha256"],
        "actual_entrypoint_validation": actual_entrypoint, "resource_snapshot": resources,
        "task95_config_negative_control": task95_negative_control,
        **roots_after, "claim_created": False, "RUN_STARTED_created": False,
        "model_calls": 0, "generation_requests": 0, "optimizer_updates": 0,
        "critic_calls": 0, "teacher_forwards": 0, "endpoint_trajectories": 0,
        "training_authorization_created": False, "scientific_result": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("remote-preflight",), default="remote-preflight")
    parser.add_argument("--summary", action="store_true", help="omit per-distribution metadata details")
    args = parser.parse_args()
    if args.mode != "remote-preflight":
        raise SystemExit(2)
    try:
        result = run_remote_preflight()
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "PREFLIGHT_BLOCKED",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                    "model_calls": 0,
                    "generation_requests": 0,
                    "optimizer_updates": 0,
                    "critic_calls": 0,
                    "teacher_forwards": 0,
                    "endpoint_trajectories": 0,
                    "training_authorization_created": False,
                },
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        raise
    payload = compact_attestation(result) if args.summary else result
    print(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
