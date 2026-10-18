#!/usr/bin/env python3
"""Task88 frozen pure-GRPO arm runner: prepare, preflight, one-shot dispatch, worker."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK86 = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK83_TRAIN = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec/turn_credit_pilot_train.py")
TASK83_ADAPTER = TASK83_TRAIN.with_name("n20_termigen_adapter.py")
TASK83_EXEC = TASK83_TRAIN.parent
SKYRL_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train")
TASK86_RECOVERY = TASK86 / "recovery04_raychildfix"
TASK86_RUNNER = TASK86_RECOVERY / "task86_grpo_runner.py"
TASK86_PREFLIGHT = TASK86_RECOVERY / "task86_grpo_preflight.py"
TASK86_TEMPLATE_OVERRIDE = TASK86_RECOVERY / "task86_m2_qwen3_template_override.py"
RAY_HOOK = Path(__file__).resolve().with_name("task86_ray_child_template_hook.py")
ENTRYPOINT_MODULE = "task83_frozen_n20_grpo_entrypoint"
ENTRYPOINT_SHIM = Path(__file__).resolve().with_name(f"{ENTRYPOINT_MODULE}.py")
RAY_IMPORT_GATE_SCRIPT = Path(__file__).resolve().with_name("task88_ray_import_gate_v6.py")
RAY_IMPORT_GATE = ROOT / "status/arm_b_v2/TASK88_RAY_IMPORT_GATE_V6.json"
PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
M0_ROOT = Path("/mnt/data/ywj/task83_sft_cpu_audit_20261017/cpu_impl/status/sft_candidate1_qwen3_8b_merged_seed17")
M3_SOURCE_ROOT = TASK86 / "runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"
M3_VIEW = ROOT / "models/m3_native_qwen3_architecture_view"
SPLIT_PATH = TASK86 / "manifests/task86_split_eval_manifest.json"
EVAL_MANIFEST = TASK86 / "manifests/task86_m0_m2_eval_manifest_v1.json"
BASE_CONFIG = ROOT / "task86_resolved_grpo_base.json"
SCHEDULE_FILES = {"A": ROOT / "data/schedules/arm_a_schedule.json", "B": ROOT / "data/schedules/arm_b_schedule.json"}
PARQUETS = {"A": ROOT / "data/schedules/arm_a_train.parquet", "B": ROOT / "data/schedules/arm_b_train.parquet"}
CONFIGS = {"A": ROOT / "config_revision_2/ARM_A_RESOLVED_CONFIG.json", "B": ROOT / "config_revision_3/ARM_B_V2_RESOLVED_CONFIG.json"}
CONFIG_MANIFESTS = {"A": ROOT / "config_revision_2/ARM_A_CONFIG_MANIFEST.json", "B": ROOT / "config_revision_3/ARM_B_V2_CONFIG_MANIFEST.json"}
EXPECTED_SCHEDULE_FILE_SHA = {
    "A": "34261b435e22f372a2da08fc82c09b2cd79bbba8b33985530b00e1006aabc1f2",
    "B": "953cecbf8ff563a50ec202815934c66d1f0b857a6a0d03154007bc6f83336780",
}
EXPECTED_SCHEDULE_CANONICAL = {
    "A": "9f83e751bcc23ee526aeb5a430a5d505b72e572c233109ae19db68ba2bbd9e14",
    "B": "16b0f63488519795da874c032383ed35c8744c9fc520a79adaf397971454a83a",
}
EXPECTED_PARQUET_SHA = {
    "A": "58caf99a8bf133eef54d08ba9f2f6fc86f64ca39999f280f7aed0ed708b38656",
    "B": "f5d0885c420fc5023d6e57d17ffb6a0abd4c36a723d054799b1375452bae2b46",
}
EXPECTED_CONFIG_FILE_SHA = {
    "A": "49bd733c78ba6d03b8f5deca1a5155db4071eb4cc55d69105a988fe9b0840b00",
    "B": "5de629a7e4a8f06ec2f3ae8ff46620ca3ae3415c3ee8e2d9af39f47daaeb8627",
}
EXPECTED_CONFIG_MANIFEST_SHA = {
    "A": "3b2d8ab132c5338cf1c46096b93752f53337b72a3eb2c35481d0795d6d7bd140",
    "B": "e8e02d736aa8d2df72768faa5378c9618c3b9552dabc39dd6616e38fabb0301b",
}
EXPECTED_CONFIG_CANONICAL_SHA = {
    "A": "b8aac6afaec5571ea72f624181d20e966e0060555e424f36673f21fe89cfa155",
    "B": "3e11ecc3ece1ae5a463d8d7470e191aafb2467117fc31ec64c9eaecf50f49c6d",
}
EXPECTED_BASE_CONFIG_SHA = "8cbf703d91a6f75f49c9ceb52f0e213e5aafc8e90709c7c5bf90d8b13f4d6111"
EXPECTED_TASK86_SPLIT_SHA = "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e"
EXPECTED_EVAL_MANIFEST_SHA = "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4"
EXPECTED_M0_TREE_SHA = "54d03d8193142a59c7ca05cc15cf504d64bd64d52583ebb340871bb4675e43db"
EXPECTED_M0_CONFIG_SHA = "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30"
EXPECTED_M3_TREE_SHA = "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab"
EXPECTED_M3_CONFIG_SHA = "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8"
EXPECTED_M3_VIEW_CONFIG_SHA = "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393"
EXPECTED_M3_VIEW_ATTESTATION_SHA = "7803b84694c65f5522a66a4a3675c31e3a688f8f7ca61fefba88979e78e8aa89"
MODEL_COMPAT_ATTESTATIONS = {
    "A": ROOT / "status/ARM_A_CPU_MODEL_COMPATIBILITY.json",
    "B": ROOT / "status/ARM_B_CPU_MODEL_COMPATIBILITY.json",
}
EXPECTED_RAY_GATE_SHA = "2f7c3ef59d9031ad4600c292fbb222c54309b982898da386835c1c1924b7c32f"
EXPECTED_TRAINER_SHA = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"
EXPECTED_ADAPTER_SHA = "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051"
EXPECTED_SKYRL_FILES = {
    "skyrl_train/workers/worker.py": "98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4",
    "skyrl_train/utils/ppo_utils.py": "81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df",
    "skyrl_train/generators/utils.py": "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
    "skyrl_train/generators/skyrl_gym_generator.py": "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
}
EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924", "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39", "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f", "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7", "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)
EXPECTED_CHANGED_CONFIG_PATHS = {
    "data.train_data", "trainer.policy.model.path", "trainer.ckpt_path", "trainer.export_path",
    "trainer.project_name", "trainer.run_name", "trainer.terminal_rlsd.evidence_dir",
    "trainer.turn_credit.accounting_path", "trainer.turn_credit.provenance_path",
}
DISK_RESERVE_BYTES = 150_000_000_000
POST_RUN_FREE_BYTES = 100_000_000_000
EXPORT_BYTES = 32_778_904_174
RUNTIME_CACHE_RESERVE_BYTES = 16 * 1024**3
RAM_MIN_BYTES = 128 * 1024**3
AUTH_ISSUE = "Back2p/RLSD-Terminal#3; Supervisor conditional Arm B-v2 authorization in comment 6247733555; prior issue scope in comment 6246881596"


class Task88Error(RuntimeError):
    pass


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_exclusive(path: Path, value: Any, mode: int = 0o600) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode)
    try:
        with os.fdopen(fd, "wb", closefd=False) as f:
            f.write(raw)
            f.flush()
            os.fsync(fd)
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def arm_paths(arm: str) -> dict[str, Path]:
    a = arm.upper()
    if a != "B":
        raise Task88Error("this immutable runner is restricted to independent Arm B-v2")
    name = "task88_m0_direct_grpo_u20_v2"
    run_root = ROOT / "runs" / name
    versioned_status = ROOT / "status" / "arm_b_v2"
    return {
        "plan": versioned_status / "ARM_B_V2_EXECUTION_PLAN.json",
        "preflight": versioned_status / "ARM_B_V2_PREFLIGHT.json",
        "authorization": versioned_status / "ARM_B_V2_ONE_SHOT_AUTHORIZATION.json",
        "run": run_root,
        "claim": run_root / "TASK88_GRPO_CLAIM.json",
        "config": CONFIGS[a],
        "config_manifest": CONFIG_MANIFESTS[a],
        "schedule": SCHEDULE_FILES[a],
        "parquet": PARQUETS[a],
        "model": M3_VIEW if a == "A" else M0_ROOT,
        "model_source": M3_SOURCE_ROOT if a == "A" else M0_ROOT,
        "updates": 15 if a == "A" else 20,
        "rollouts": 240 if a == "A" else 320,
    }


def _task86_modules():
    sys.path.insert(0, str(TASK86_RECOVERY))
    spec = importlib.util.spec_from_file_location("task86_grpo_runner", TASK86_RUNNER)
    if spec is None or spec.loader is None:
        raise Task88Error("cannot import the exact Task86 runner helper module")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module, module.pf


def _deep_diffs(a: Any, b: Any, prefix: str = "") -> set[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for key in sorted(set(a) | set(b)):
            name = f"{prefix}.{key}" if prefix else key
            if key not in a or key not in b:
                out.add(name)
            else:
                out |= _deep_diffs(a[key], b[key], name)
        return out
    return set() if a == b else {prefix}


def _get(config: dict[str, Any], dotted: str) -> Any:
    value: Any = config
    for piece in dotted.split("."):
        value = value[piece]
    return value


def _verify_config(arm: str) -> dict[str, Any]:
    a = arm.upper()
    p = arm_paths(a)
    for path in (BASE_CONFIG, p["config"], p["config_manifest"]):
        if not path.is_file() or path.is_symlink():
            raise Task88Error(f"missing/indirect config input: {path}")
    if sha_file(BASE_CONFIG) != EXPECTED_BASE_CONFIG_SHA:
        raise Task88Error("Task86 base config bytes changed")
    if sha_file(p["config"]) != EXPECTED_CONFIG_FILE_SHA[a]:
        raise Task88Error("Task88 resolved config file SHA mismatch")
    if sha_file(p["config_manifest"]) != EXPECTED_CONFIG_MANIFEST_SHA[a]:
        raise Task88Error("Task88 resolved config manifest SHA mismatch")
    config = json.loads(p["config"].read_text())
    manifest = json.loads(p["config_manifest"].read_text())
    if canonical_sha(config) != EXPECTED_CONFIG_CANONICAL_SHA[a]:
        raise Task88Error("Task88 resolved config canonical SHA mismatch")
    base = json.loads(BASE_CONFIG.read_text())
    diffs = _deep_diffs(base, config)
    if diffs != EXPECTED_CHANGED_CONFIG_PATHS or set(manifest.get("changed_paths", [])) != diffs:
        raise Task88Error(f"scientific/config diff is not the frozen 9 operational pointers: {sorted(diffs)}")
    expected_updates = 15 if a == "A" else 20
    expected_rows = expected_updates * 4
    checks = {
        "seed17": _get(config, "trainer.seed") == 17,
        "lr_1e-6": float(_get(config, "trainer.policy.optimizer_config.lr")) == 1e-6,
        "temperature_0.7": float(_get(config, "generator.sampling_params.temperature")) == 0.7,
        "top_p_0.95": float(_get(config, "generator.sampling_params.top_p")) == 0.95,
        "kl_loss_0.001": float(_get(config, "trainer.algorithm.kl_loss_coef")) == 0.001,
        "tp4": int(_get(config, "generator.inference_engine_tensor_parallel_size")) == 4,
        "sp2": int(_get(config, "trainer.policy.sequence_parallel_size")) == 2,
        "h8": int(_get(config, "generator.max_turns")) == 8,
        "context_36608": int(_get(config, "generator.max_input_length")) == 36608,
        "four_rollouts": int(_get(config, "generator.n_samples_per_prompt")) == 4,
        "batch4": int(_get(config, "trainer.train_batch_size")) == 4,
        "expected_rows": len(_get(config, "data.train_data")) == 1 and expected_rows > 0,
        "one_epoch": int(_get(config, "trainer.epochs")) == 1,
        "fresh_optimizer": _get(config, "trainer.resume_mode") == "none" and _get(config, "trainer.resume_path") is None,
        "no_intermediate_checkpoint": int(_get(config, "trainer.ckpt_interval")) == 0 and int(_get(config, "trainer.hf_save_interval")) == -1,
        "final_export_enabled": _get(config, "trainer.turn_credit.save_final_export") is True,
        "pure_grpo": _get(config, "trainer.algorithm.advantage_estimator") == "grpo" and _get(config, "trainer.terminal_rlsd.enabled") is False,
    }
    if not all(checks.values()):
        raise Task88Error(f"frozen scientific config check failed: {checks}")
    train_data = _get(config, "data.train_data")[0]
    if Path(train_data).resolve(strict=True) != p["parquet"].resolve(strict=True):
        raise Task88Error("resolved config train parquet path differs from frozen Task88 schedule")
    if Path(_get(config, "trainer.policy.model.path")).resolve(strict=True) != p["model"].resolve(strict=True):
        raise Task88Error("resolved config model path differs from bound Task88 model")
    return {"config_file_sha256": sha_file(p["config"]), "config_manifest_sha256": sha_file(p["config_manifest"]),
            "config_canonical_sha256": canonical_sha(config),
            "base_config_sha256": sha_file(BASE_CONFIG), "changed_paths": sorted(diffs), "checks": checks,
            "expected_updates": expected_updates, "expected_rollouts": p["rollouts"]}


def _verify_schedule(arm: str, pf: Any) -> dict[str, Any]:
    a = arm.upper()
    p = arm_paths(a)
    if sha_file(p["schedule"]) != EXPECTED_SCHEDULE_FILE_SHA[a]:
        raise Task88Error("Task88 schedule file SHA mismatch")
    schedule = json.loads(p["schedule"].read_text())
    body = {key: value for key, value in schedule.items() if key != "canonical_sha256"}
    if schedule.get("canonical_sha256") != canonical_sha(body) or schedule["canonical_sha256"] != EXPECTED_SCHEDULE_CANONICAL[a]:
        raise Task88Error("Task88 canonical schedule SHA mismatch")
    updates = 15 if a == "A" else 20
    if (schedule.get("arm") != a or schedule.get("updates") != updates or schedule.get("prompt_rows") != updates * 4
            or schedule.get("fresh_rollout_slots") != updates * 16 or schedule.get("rollouts_per_prompt") != 4
            or schedule.get("output_row_count") != updates * 4 or schedule.get("model_calls") != 0
            or schedule.get("rollouts") != 0 or schedule.get("optimizer_updates") != 0):
        raise Task88Error("Task88 schedule budget/counters mismatch")
    split = Path("/mnt/data/ywj/task86_sft_grpo_20261018/manifests/task86_split_eval_manifest.json")
    if sha_file(split) != EXPECTED_TASK86_SPLIT_SHA:
        raise Task88Error("Task86 split manifest changed")
    split_obj = json.loads(split.read_text())
    train_ids = list(schedule.get("task_ids_in_frozen_task86_order", []))
    if train_ids != split_obj.get("train_task_ids") or len(train_ids) != 10 or len(set(train_ids)) != 10:
        raise Task88Error("Task88 training IDs/order differ from frozen Task86 train split")
    if set(train_ids) & set(split_obj.get("heldout_eval_task_ids", [])):
        raise Task88Error("Task88 train and DEV task IDs overlap")
    expected_counts = {task: 2 * (updates // 5) for task in train_ids}
    if schedule.get("task_occurrences") != expected_counts:
        raise Task88Error("Task88 balanced reward-independent task occurrence counts mismatch")
    groups = schedule.get("updates_schedule")
    if not isinstance(groups, list) or len(groups) != updates:
        raise Task88Error("Task88 update schedule length mismatch")
    observed_counts = {task: 0 for task in train_ids}
    for idx, group in enumerate(groups, start=1):
        ids = group.get("task_ids_in_loader_order", [])
        slots = group.get("slots", [])
        if group.get("update") != idx or len(ids) != 4 or len(set(ids)) != 4 or len(slots) != 4:
            raise Task88Error(f"Task88 update {idx} is not four distinct prompts")
        for j, slot in enumerate(slots):
            task_id = slot.get("task_id")
            if task_id != ids[j] or slot.get("fresh_rollouts") != 4 or slot.get("task_input_sha256") != schedule["task_input_sha256_by_id"].get(task_id):
                raise Task88Error(f"Task88 update {idx} slot identity mismatch")
            observed_counts[task_id] += 1
    if observed_counts != expected_counts:
        raise Task88Error("Task88 actual per-task schedule balance mismatch")
    if schedule.get("sampler_contract", {}).get("actual_loader_replay_matches_frozen_groups") is not True:
        raise Task88Error("Task88 StatefulDataLoader replay evidence is not PASS")
    if schedule.get("sampler_contract", {}).get("shuffle") is not True or schedule.get("sampler_contract", {}).get("seed") != 17:
        raise Task88Error("Task88 sampler contract differs from frozen Task86 behavior")
    if sha_file(p["parquet"]) != EXPECTED_PARQUET_SHA[a] or schedule.get("output_parquet_sha256") != EXPECTED_PARQUET_SHA[a]:
        raise Task88Error("Task88 training parquet SHA mismatch")
    import pyarrow.parquet as pq
    rows = pq.read_table(p["parquet"]).to_pylist()
    if len(rows) != updates * 4:
        raise Task88Error("Task88 parquet row count mismatch")
    id_counts: dict[str, int] = {task: 0 for task in train_ids}
    for row in rows:
        extra = row.get("extra_info") or {}
        task = extra.get("task_id")
        if task not in id_counts or row.get("env_class") != "termigen_formal_v23_h8_screen":
            raise Task88Error("Task88 parquet has unknown Task ID or environment class")
        if pf._task86_input_sha256(row) != schedule["task_input_sha256_by_id"][task]:
            raise Task88Error(f"Task88 input bytes differ from Task86 frozen input: {task}")
        id_counts[task] += 1
    if id_counts != expected_counts:
        raise Task88Error("Task88 parquet Task ID occurrence counts differ from schedule")
    sif_checks = schedule.get("sif_checks", [])
    if len(sif_checks) != 10 or {entry.get("task_id") for entry in sif_checks} != set(train_ids):
        raise Task88Error("Task88 SIF manifest must bind the ten Task86 train environments")
    for entry in sif_checks:
        sif = Path(entry["path"])
        if not sif.is_file() or sha_file(sif) != entry.get("sha256"):
            raise Task88Error(f"Task86 SIF hash mismatch: {entry.get('task_id')}")
    if sha_file(EVAL_MANIFEST) != EXPECTED_EVAL_MANIFEST_SHA:
        raise Task88Error("Task86 frozen 40-slot DEV manifest changed")
    eval_obj = json.loads(EVAL_MANIFEST.read_text())
    entries = eval_obj.get("entries", [])
    if len(entries) != 40 or [int(e.get("order", -1)) for e in entries] != list(range(40)):
        raise Task88Error("Task86 DEV manifest is not the frozen 40-slot grid")
    return {"schedule_file_sha256": sha_file(p["schedule"]), "schedule_canonical_sha256": schedule["canonical_sha256"],
            "train_parquet_sha256": sha_file(p["parquet"]), "prompt_rows": len(rows), "updates": updates,
            "rollout_slots": updates * 16, "task_ids": train_ids, "task_occurrences": observed_counts,
            "task_input_sha256_by_id": schedule["task_input_sha256_by_id"], "sif_checks": sif_checks,
            "sampler_contract": schedule["sampler_contract"], "dev_manifest_sha256": sha_file(EVAL_MANIFEST),
            "dev_slot_count": len(entries), "train_dev_disjoint": True}


def _verify_models(arm: str, pf: Any) -> dict[str, Any]:
    a = arm.upper()
    p = arm_paths(a)
    if a == "A":
        rows, total, tree_sha = pf.task86_merged_tree_inventory(M3_SOURCE_ROOT)
        if tree_sha != EXPECTED_M3_TREE_SHA or len(rows) != 17 or total != 32_778_904_174:
            raise Task88Error("sealed Task86 M3 export tree identity mismatch")
        source_config = json.loads((M3_SOURCE_ROOT / "config.json").read_text())
        if sha_file(M3_SOURCE_ROOT / "config.json") != EXPECTED_M3_CONFIG_SHA:
            raise Task88Error("Task86 M3 source config changed")
        if sha_file(ROOT / "models/M3_METADATA_VIEW_ATTESTATION.json") != EXPECTED_M3_VIEW_ATTESTATION_SHA:
            raise Task88Error("M3 metadata-view attestation changed")
        att = json.loads((ROOT / "models/M3_METADATA_VIEW_ATTESTATION.json").read_text())
        if att.get("source_tree_sha256") != EXPECTED_M3_TREE_SHA or att.get("target_config_sha256") != EXPECTED_M3_VIEW_CONFIG_SHA or att.get("changed_config_fields") != ["architectures"]:
            raise Task88Error("M3 metadata-view attestation does not bind exact source/view")
        view_config = json.loads((M3_VIEW / "config.json").read_text())
        source_config["architectures"] = ["Qwen3ForCausalLM"]
        if view_config != source_config or sha_file(M3_VIEW / "config.json") != EXPECTED_M3_VIEW_CONFIG_SHA:
            raise Task88Error("M3 metadata view contains an unapproved config difference")
        for row in rows:
            rel = str(row["path"])
            src = M3_SOURCE_ROOT / rel
            dst = M3_VIEW / rel
            if rel == "config.json":
                if dst.is_symlink() or sha_file(dst) != EXPECTED_M3_VIEW_CONFIG_SHA:
                    raise Task88Error("M3 metadata-view config must be a separate regular file")
            else:
                if not dst.is_symlink() or dst.resolve(strict=True) != src.resolve(strict=True) or sha_file(dst) != row["sha256"]:
                    raise Task88Error(f"M3 metadata view does not byte-bind source file {rel}")
        model = {"source_root": str(M3_SOURCE_ROOT), "source_tree_sha256": tree_sha,
                 "source_config_sha256": EXPECTED_M3_CONFIG_SHA, "runtime_root": str(M3_VIEW),
                 "runtime_config_sha256": EXPECTED_M3_VIEW_CONFIG_SHA, "files": len(rows), "bytes": total,
                 "normalization": "config.json architectures only; all other files symlink to immutable source"}
    else:
        rows, total, tree_sha = pf.receipt_tree_inventory(M0_ROOT)
        if tree_sha != EXPECTED_M0_TREE_SHA or len(rows) != 14:
            raise Task88Error("frozen M0 merged-SFT initializer tree identity mismatch")
        if sha_file(M0_ROOT / "config.json") != EXPECTED_M0_CONFIG_SHA:
            raise Task88Error("frozen M0 config.json SHA mismatch")
        model = {"source_root": str(M0_ROOT), "source_tree_sha256": tree_sha,
                 "runtime_root": str(M0_ROOT), "runtime_config_sha256": EXPECTED_M0_CONFIG_SHA,
                 "files": len(rows), "bytes": total, "normalization": "none"}
    config = json.loads((p["model"] / "config.json").read_text())
    if config.get("model_type") != "qwen3" or config.get("architectures") != ["Qwen3ForCausalLM"]:
        raise Task88Error("Task88 runtime model config is not Qwen3ForCausalLM")
    tokenizer_hashes = {name: sha_file(p["model"] / name) for name in (
        "tokenizer.json", "tokenizer_config.json", "chat_template.jinja", "special_tokens_map.json", "added_tokens.json")}
    model["tokenizer_file_sha256"] = tokenizer_hashes
    return model


def _verify_cpu_model_compatibility(arm: str, model: dict[str, Any]) -> dict[str, Any]:
    a = arm.upper()
    path = MODEL_COMPAT_ATTESTATIONS[a]
    if not path.is_file() or path.is_symlink():
        raise Task88Error(f"CPU checkpoint compatibility attestation is missing: {path}")
    evidence = json.loads(path.read_text())
    required = {
        "status": "PASS",
        "arm": a,
        "model_root": model["runtime_root"],
        "model_source_tree_sha256": model["source_tree_sha256"],
        "config_sha256": model["runtime_config_sha256"],
        "resolved_class": "Qwen3ForCausalLM",
        "full_cpu_hf_weight_load": True,
        "full_cpu_hf_load_class": "Qwen3ForCausalLM",
        "missing_keys": [],
        "unexpected_keys": [],
        "shape_mismatches": [],
        "weights_materialized": True,
        "model_loads": 1,
        "forward_calls": 0,
        "generation_requests": 0,
        "optimizer_updates": 0,
        "cuda_initialized": False,
    }
    mismatches = {key: (evidence.get(key), value) for key, value in required.items() if evidence.get(key) != value}
    if mismatches:
        raise Task88Error(f"CPU model compatibility attestation does not satisfy the frozen gate: {mismatches}")
    return {"path": str(path), "sha256": sha_file(path), "status": evidence["status"],
            "arm": a, "resolved_class": evidence["resolved_class"],
            "model_source_tree_sha256": evidence["model_source_tree_sha256"],
            "config_sha256": evidence["config_sha256"], "weight_shard_count": len(evidence["checkpoint_shards"]),
            "tensor_count": evidence["checkpoint_tensor_count"], "max_rss_bytes": evidence["max_rss_bytes"],
            "model_loads": 1, "forward_calls": 0, "generation_requests": 0,
            "optimizer_updates": 0, "cuda_initialized": False}


def _verify_source_closure(arm: str) -> dict[str, Any]:
    if sha_file(TASK83_TRAIN) != EXPECTED_TRAINER_SHA or sha_file(TASK83_ADAPTER) != EXPECTED_ADAPTER_SHA:
        raise Task88Error("frozen Task83 trainer/TermiGen adapter bytes changed")
    if sha_file(TASK86_RUNNER) != "2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd" or sha_file(TASK86_PREFLIGHT) != "e0ab293f262f7ce13c27b0db725196808c827f48286fe866cfe5e33bca0fd51c":
        raise Task88Error("Task86 source helper identity changed")
    skyrl = {rel: sha_file(SKYRL_ROOT / rel) for rel in EXPECTED_SKYRL_FILES}
    if skyrl != EXPECTED_SKYRL_FILES:
        raise Task88Error("actual selected SkyRL source closure changed")
    hook_sha = sha_file(RAY_HOOK)
    if not ENTRYPOINT_SHIM.is_file() or ENTRYPOINT_SHIM.is_symlink():
        raise Task88Error("Task88 hash-bound Ray entrypoint shim is missing or indirect")
    if not RAY_IMPORT_GATE_SCRIPT.is_file() or RAY_IMPORT_GATE_SCRIPT.is_symlink():
        raise Task88Error("Task88 real Ray deserialization gate script is missing or indirect")
    entrypoint_shim_sha = sha_file(ENTRYPOINT_SHIM)
    ray_gate_script_sha = sha_file(RAY_IMPORT_GATE_SCRIPT)
    runtime_versions = {name: importlib.metadata.version(name) for name in ("torch", "transformers", "ray", "vllm", "safetensors", "accelerate", "torchdata")}
    if Path(sys.executable).resolve(strict=True) != PINNED_PYTHON.resolve(strict=True) or sys.version_info[:3] != (3, 12, 14):
        raise Task88Error("Task88 is not executing in the pinned Python 3.12.14 environment")
    required_versions = {"torch": "2.7.0+cu128", "transformers": "4.53.0", "ray": "2.44.0", "vllm": "0.9.2", "safetensors": "0.5.3", "accelerate": "1.8.1", "torchdata": "0.11.0"}
    if runtime_versions != required_versions:
        raise Task88Error(f"pinned Python distribution versions changed: {runtime_versions}")
    return {"python": sys.executable, "python_version": sys.version, "versions": runtime_versions,
            "task83_trainer_path": str(TASK83_TRAIN), "task83_trainer_sha256": sha_file(TASK83_TRAIN),
            "task83_adapter_path": str(TASK83_ADAPTER), "task83_adapter_sha256": sha_file(TASK83_ADAPTER),
            "task86_runner_sha256": sha_file(TASK86_RUNNER), "task86_preflight_sha256": sha_file(TASK86_PREFLIGHT),
            "skyrl_root": str(SKYRL_ROOT), "skyrl_files": skyrl,
            "task88_runner_path": str(Path(__file__).resolve()), "task88_runner_sha256": sha_file(Path(__file__).resolve()),
            "task88_ray_hook_path": str(RAY_HOOK), "task88_ray_hook_sha256": hook_sha,
            "task88_ray_entrypoint_module": ENTRYPOINT_MODULE,
            "task88_ray_entrypoint_shim_path": str(ENTRYPOINT_SHIM),
            "task88_ray_entrypoint_shim_sha256": entrypoint_shim_sha,
            "task88_ray_import_gate_script_path": str(RAY_IMPORT_GATE_SCRIPT),
            "task88_ray_import_gate_script_sha256": ray_gate_script_sha}


def _resources() -> dict[str, Any]:
    host = subprocess.run(["hostname"], check=True, capture_output=True, text=True, timeout=5).stdout.strip()
    if host != "lh4090-node031":
        raise Task88Error(f"wrong Task88 host: {host}")
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"], check=True, capture_output=True, text=True, timeout=10).stdout.splitlines()
    entries = []
    for line in gpu:
        parts = [item.strip() for item in line.split(",")]
        if len(parts) != 4:
            raise Task88Error(f"unparseable GPU record: {line}")
        entries.append({"index": int(parts[0]), "uuid": parts[1], "memory_used": parts[2], "utilization": parts[3]})
    if len(entries) != 8 or tuple(entry["uuid"] for entry in entries) != EXPECTED_GPU_UUIDS:
        raise Task88Error("GPU inventory/UUID order differs from the authorized 8x4090 host")
    if any(entry["memory_used"] != "0 MiB" for entry in entries):
        raise Task88Error("one or more GPUs has allocated memory before Task88 dispatch")
    compute = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"], capture_output=True, text=True, timeout=10)
    compute_rows = [line.strip() for line in compute.stdout.splitlines() if re.match(r"^\s*\d+\s*,", line)]
    if compute_rows:
        raise Task88Error(f"GPU compute processes are active: {compute_rows}")
    free_out = subprocess.run(["free", "-b"], check=True, capture_output=True, text=True, timeout=5).stdout.splitlines()
    mem = free_out[1].split()
    mem_available = int(mem[6])
    disk = shutil.disk_usage(ROOT)
    if mem_available < RAM_MIN_BYTES:
        raise Task88Error(f"available RAM below 128 GiB: {mem_available}")
    if disk.free < DISK_RESERVE_BYTES + POST_RUN_FREE_BYTES:
        raise Task88Error(f"disk guard failed: free={disk.free} reserve={DISK_RESERVE_BYTES} post={POST_RUN_FREE_BYTES}")
    estimate = 2 * EXPORT_BYTES + RUNTIME_CACHE_RESERVE_BYTES
    if estimate > DISK_RESERVE_BYTES:
        raise Task88Error("conservative output estimate exceeds the 150GB reservation")
    ps = subprocess.run(["ps", "-eo", "pid=,args="], check=True, capture_output=True, text=True, timeout=8).stdout.splitlines()
    conflicts = [line.strip() for line in ps if ("turn_credit_pilot_train.py" in line or "task88_runner.py --mode worker" in line or "task88_runner_bv2.py --mode worker" in line) and int(line.strip().split(None, 1)[0]) != os.getpid()]
    if conflicts:
        raise Task88Error(f"Task83/88 trainer process already present; never duplicate dispatch: {conflicts[:8]}")
    return {"hostname": host, "gpus": entries, "compute_processes": compute_rows,
            "ram_available_bytes": mem_available, "disk_free_bytes": disk.free,
            "disk_reservation_bytes": DISK_RESERVE_BYTES, "post_run_free_floor_bytes": POST_RUN_FREE_BYTES,
            "estimated_peak_output_bytes": estimate, "trainer_process_matches": conflicts,
            "docker_containers_touched": False, "captured_unix": time.time()}


def _verify_model_free_gate(source: dict[str, Any]) -> dict[str, Any]:
    gate_path = ROOT / "status/TASK88_RAY_TEMPLATE_CPU_GATE_V5.json"
    if sha_file(gate_path) != EXPECTED_RAY_GATE_SHA:
        raise Task88Error("real CPU Ray-child template gate SHA mismatch")
    gate = json.loads(gate_path.read_text())
    if gate.get("status") != "TASK88_REAL_CPU_RAY_CHILD_TEMPLATE_GATE_PASS" or gate.get("model_calls") != 0 or gate.get("optimizer_updates") != 0:
        raise Task88Error("real CPU Ray-child template gate not PASS/zero-model")
    if gate.get("ray_child", {}).get("hostname") != "lh4090-node031" or gate.get("ray_child", {}).get("cuda_initialized") is not False or gate.get("ray_child", {}).get("vllm_imported") is not False:
        raise Task88Error("CPU Ray-child gate host/runtime evidence invalid")
    import_gate_path = RAY_IMPORT_GATE
    if not import_gate_path.is_file() or import_gate_path.is_symlink():
        raise Task88Error("real CPU Ray callable-deserialization gate receipt is missing")
    import_gate = json.loads(import_gate_path.read_text())
    child = import_gate.get("ray_child", {})
    expected_identity = {
        "trainer_module": ENTRYPOINT_MODULE,
        "trainer_source_path": str(TASK83_TRAIN),
        "trainer_source_sha256": EXPECTED_TRAINER_SHA,
        "serialized_callable_module": ENTRYPOINT_MODULE,
        "serialized_callable_name": "run",
        "serialized_callable_code_filename": str(TASK83_TRAIN),
        "entrypoint_shim_path": str(ENTRYPOINT_SHIM),
        "entrypoint_shim_sha256": source["task88_ray_entrypoint_shim_sha256"],
        "template_hook_path": str(RAY_HOOK),
        "template_hook_sha256": sha_file(RAY_HOOK),
        "task86_runner_sha256": sha_file(TASK86_RUNNER),
        "task88_runner_path": str(Path(__file__).resolve()),
        "task88_runner_sha256": sha_file(Path(__file__).resolve()),
        "gate_script_path": str(RAY_IMPORT_GATE_SCRIPT.resolve()),
        "gate_script_sha256": source["task88_ray_import_gate_script_sha256"],
    }
    observed_identity = import_gate.get("identity", {})
    mismatches = {key: (observed_identity.get(key), value)
                  for key, value in expected_identity.items() if observed_identity.get(key) != value}
    counts = import_gate.get("counts", {})
    if (import_gate.get("status") != "TASK88_RAY_DESERIALIZATION_GATE_PASS"
            or import_gate.get("hostname") != "lh4090-node031"
            or child.get("hostname") != "lh4090-node031"
            or child.get("pid") in (None, os.getpid())
            or child.get("module_name") != ENTRYPOINT_MODULE
            or child.get("serialized_callable_module") != ENTRYPOINT_MODULE
            or child.get("serialized_callable_name") != "run"
            or child.get("serialized_callable_code_filename") != str(TASK83_TRAIN)
            or child.get("trainer_file") != str(TASK83_TRAIN)
            or child.get("trainer_sha256") != EXPECTED_TRAINER_SHA
            or child.get("shim_path") != str(ENTRYPOINT_SHIM)
            or child.get("shim_sha256") != source["task88_ray_entrypoint_shim_sha256"]
            or child.get("template_hook_path") != str(RAY_HOOK)
            or child.get("template_hook_sha256") != sha_file(RAY_HOOK)
            or child.get("cuda_initialized") is not False
            or child.get("vllm_imported") is not False
            or import_gate.get("negative_absent_path_test", {}).get("status") != "PASS_FAIL_CLOSED"
            or import_gate.get("trainer_main_called") is not False
            or import_gate.get("model_loaded") is not False
            or import_gate.get("gpu_started") is not False
            or import_gate.get("vllm_started") is not False
            or mismatches
            or any(counts.get(key) != 0 for key in ("model_calls", "generation_requests", "rollouts", "optimizer_updates", "critic_calls", "teacher_forwards", "evaluations"))):
        raise Task88Error(f"real CPU Ray callable-deserialization gate failed closed: identity={mismatches} child={child} counts={counts}")
    return {"path": str(gate_path), "sha256": sha_file(gate_path), "status": gate["status"],
            "template_sha256": gate["qwen3_template_sha256"], "model_calls": 0,
            "generation_requests": 0, "optimizer_updates": 0, "cuda_initialized": False, "vllm_imported": False,
            "ray_deserialization_gate_path": str(import_gate_path),
            "ray_deserialization_gate_sha256": sha_file(import_gate_path),
            "ray_deserialization_status": import_gate["status"],
            "ray_child_pid": child["pid"], "ray_child_module": child["module_name"],
            "ray_child_trainer_sha256": child["trainer_sha256"],
            "counts": counts}


def load_task83_entrypoint():
    """Import the frozen trainer via the versioned, Ray-visible B-v2 shim."""
    if os.environ.get("TASK88_ENTRYPOINT_MODULE") != ENTRYPOINT_MODULE:
        raise Task88Error("Task88 Ray entrypoint module binding is absent or unexpected")
    configured_path = os.environ.get("TASK88_ENTRYPOINT_SHIM_PATH")
    configured_sha = os.environ.get("TASK88_ENTRYPOINT_SHIM_SHA256")
    if not configured_path or not configured_sha:
        raise Task88Error("Task88 Ray entrypoint shim path/SHA binding is absent")
    shim_path = Path(configured_path).resolve(strict=True)
    if shim_path != ENTRYPOINT_SHIM.resolve(strict=True) or sha_file(shim_path) != configured_sha:
        raise Task88Error("Task88 Ray entrypoint shim identity differs from the sealed runtime")
    resolved_sys_path = {str(Path(item).resolve()) for item in sys.path if item}
    if str(shim_path.parent) not in resolved_sys_path:
        raise Task88Error("Task88 Ray entrypoint shim directory is not importable before deserialization")
    spec = importlib.util.find_spec(ENTRYPOINT_MODULE)
    if spec is None or spec.origin is None or Path(spec.origin).resolve(strict=True) != shim_path:
        raise Task88Error("Task88 Ray entrypoint alias is absent or resolves outside the bound shim")
    module = importlib.import_module(ENTRYPOINT_MODULE)
    if (Path(module.__file__).resolve(strict=True) != TASK83_TRAIN.resolve(strict=True)
            or sha_file(Path(module.__file__)) != EXPECTED_TRAINER_SHA
            or getattr(module, "__task88_shim_path__", None) != str(shim_path)
            or getattr(module, "__task88_shim_sha256__", None) != configured_sha):
        raise Task88Error("Task88 Ray entrypoint import did not resolve to the exact frozen trainer bytes")
    return module


def _load_plan(arm: str) -> dict[str, Any]:
    path = arm_paths(arm)["plan"]
    if not path.is_file() or path.is_symlink():
        raise Task88Error(f"Task88 plan is missing: {path}")
    plan = json.loads(path.read_text())
    claimed = plan.pop("plan_sha256", None)
    actual = canonical_sha(plan)
    plan["plan_sha256"] = claimed
    if claimed != actual:
        raise Task88Error("Task88 execution plan self-hash mismatch")
    if plan.get("schema") != "task88-grpo-bounded-arm-b-v2-plan-v1" or plan.get("arm") != "B":
        raise Task88Error("unknown Task88 plan schema/arm")
    return plan


def _verify_inputs(arm: str, *, include_resources: bool) -> dict[str, Any]:
    a = arm.upper()
    p = arm_paths(a)
    runner, pf = _task86_modules()
    config = _verify_config(a)
    schedule = _verify_schedule(a, pf)
    model = _verify_models(a, pf)
    model_compatibility = _verify_cpu_model_compatibility(a, model)
    source = _verify_source_closure(a)
    ray_gate = _verify_model_free_gate(source)
    resource = _resources() if include_resources else None
    for path in (p["run"], p["claim"]):
        if path.exists() or path.is_symlink():
            raise Task88Error(f"Task88 run/claim path already exists; no retry/resume: {path}")
    return {"arm": a, "config": config, "schedule": schedule, "model": model,
            "model_compatibility": model_compatibility, "source": source,
            "ray_child_gate": ray_gate, "resource_snapshot": resource,
            "counts_before_execution": {"model_calls": 0, "generation_requests": 0,
                "rollouts": 0, "optimizer_updates": 0, "critic_calls": 0,
                "teacher_forwards": 0, "dev_trajectories": 0}}


def _make_environment(arm: str, runner: Any, source: dict[str, Any], run_root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    a = arm.upper()
    roots = ["skyrl_train/workers/worker.py", "skyrl_train/utils/ppo_utils.py", *EXPECTED_SKYRL_FILES.keys()]
    selected = {rel: EXPECTED_SKYRL_FILES[rel] for rel in set(roots)}
    source_bindings = {"n20_trainer_sha256": EXPECTED_TRAINER_SHA,
                       "n20_termigen_adapter_sha256": EXPECTED_ADAPTER_SHA,
                       "skyrl_import_selected_file_hashes": selected}
    base = Path("/mnt/data/ywj")
    ipc = runner.create_short_ipc_parent(base)
    mp = runner.create_short_multiprocessing_parent(base)
    op = runner.create_operation_root(base, f"task88_{a.lower()}_operation_{time.time_ns()}")
    host = runner.snapshot_host_environment(dict(os.environ))
    env, audit = runner.build_controlled_environment(
        operation_root=op, run_root=run_root, ipc_parent=ipc, mp_parent=mp,
        source_bindings=source_bindings, host_snapshot=host, host_path=host["host_path"])
    env["PYTHONPATH"] = os.pathsep.join((str(TASK83_EXEC), str(Path(__file__).resolve().parent), env["PYTHONPATH"]))
    env.update({
        "TASK88_ROOT": str(ROOT), "TASK88_ARM": a,
        "TASK88_MODEL_ROOT": str(arm_paths(a)["model"]),
        "TASK88_MODEL_SOURCE_TREE_SHA256": EXPECTED_M3_TREE_SHA if a == "A" else EXPECTED_M0_TREE_SHA,
        "TASK88_TRAINER_PATH": str(TASK83_TRAIN), "TASK88_TRAINER_SHA256": EXPECTED_TRAINER_SHA,
        "TASK88_ENTRYPOINT_MODULE": ENTRYPOINT_MODULE,
        "TASK88_ENTRYPOINT_SHIM_PATH": str(ENTRYPOINT_SHIM),
        "TASK88_ENTRYPOINT_SHIM_SHA256": source["task88_ray_entrypoint_shim_sha256"],
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH": str(RAY_HOOK),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256": sha_file(RAY_HOOK),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_PATH": str(TASK86_TEMPLATE_OVERRIDE),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256": sha_file(TASK86_TEMPLATE_OVERRIDE),
        "TASK86_RAY_CHILD_PREFLIGHT_PATH": str(TASK86_PREFLIGHT),
        "TASK86_RAY_CHILD_PREFLIGHT_SHA256": sha_file(TASK86_PREFLIGHT),
        "TASK86_RAY_CHILD_MODEL_ROOT": str(arm_paths(a)["model"]),
        "TASK86_RAY_CHILD_BASELINE_MODEL_ROOT": str(M0_ROOT),
        # The legacy Task86 environment key is retained for its wrapper
        # contract, but Task88 binds it to the selected immutable source tree.
        "TASK86_RAY_CHILD_M2_TREE_SHA256": EXPECTED_M3_TREE_SHA if a == "A" else EXPECTED_M0_TREE_SHA,
        "TASK86_RAY_CHILD_M2_CONFIG_SHA256": sha_file(arm_paths(a)["model"] / "config.json"),
        "TASK86_RAY_CHILD_SKYRL_ROOT": str(SKYRL_ROOT),
        "TASK86_RAY_CHILD_UTILS_SHA256": EXPECTED_SKYRL_FILES["skyrl_train/generators/utils.py"],
        "TASK86_RAY_CHILD_GENERATOR_SHA256": EXPECTED_SKYRL_FILES["skyrl_train/generators/skyrl_gym_generator.py"],
        "TASK86_RAY_CHILD_TRAINER_PATH": str(TASK83_TRAIN),
        "TASK86_RAY_CHILD_TRAINER_SHA256": EXPECTED_TRAINER_SHA,
        "TASK83_SOURCE_ATTESTATION_DIR": str(run_root / "metrics/source_imports"),
        "TASK83_PLAN_SHA256": "<derived-from-sealed-plan>",
    })
    audit.update({"operation_root": str(op), "ray_ipc_root": str(ipc), "multiprocessing_tmp_root": str(mp),
                  "environment_sha256": canonical_sha(env), "environment_keys": sorted(env)})
    return env, audit


def mode_prepare(arm: str) -> None:
    a = arm.upper()
    p = arm_paths(a)
    if p["plan"].exists() or p["plan"].is_symlink():
        raise Task88Error("Task88 plan already exists; preserve it and do not overwrite")
    static = _verify_inputs(a, include_resources=True)
    runner, _pf = _task86_modules()
    env, env_audit = _make_environment(a, runner, static["source"], p["run"])
    config_path = p["config"].resolve(strict=True)
    worker_argv = [str(PINNED_PYTHON), str(Path(__file__).resolve()), "--mode", "worker", "--arm", a, "--plan", str(p["plan"])]
    plan = {
        "schema": "task88-grpo-bounded-arm-b-v2-plan-v1", "arm": a,
        "authorization_source": AUTH_ISSUE, "created_unix": time.time(),
        "run_root": str(p["run"]), "claim_path": str(p["claim"]),
        "config_path": str(config_path), "config_sha256": static["config"]["config_file_sha256"],
        "schedule_manifest_path": str(p["schedule"].resolve(strict=True)),
        "schedule_manifest_sha256": static["schedule"]["schedule_file_sha256"],
        "train_parquet_path": str(p["parquet"].resolve(strict=True)),
        "train_parquet_sha256": static["schedule"]["train_parquet_sha256"],
        "model": static["model"], "source": static["source"],
        "model_compatibility": static["model_compatibility"],
        "ray_child_gate": static["ray_child_gate"],
        "resource_snapshot_at_prepare": static["resource_snapshot"],
        "resolved_config_canonical_sha256": static["config"]["config_canonical_sha256"],
        "expected_updates": static["config"]["expected_updates"],
        "expected_rollout_slots": static["config"]["expected_rollouts"],
        "max_generation_requests": None,
        "resume_mode": "none", "no_retry_or_resume": True,
        "checkpoint_policy": "no intermediate checkpoints; final HF export only",
        "trainer_argv": [str(PINNED_PYTHON), str(TASK83_TRAIN), "--resolved-config", str(config_path)],
        "worker_argv": worker_argv,
        "working_directory": str(TASK83_EXEC),
        "parent_environment": env, "environment_audit": env_audit,
        "model_calls_before_claim": 0, "generation_requests_before_claim": 0,
        "optimizer_updates_before_claim": 0, "endpoint_trajectories": 0,
    }
    plan["plan_sha256"] = canonical_sha(plan)
    write_exclusive(p["plan"], plan)
    print(json.dumps({"status": "TASK88_PLAN_PREPARED_NO_CLAIM", "arm": a,
                      "execution_plan_sha256": plan["plan_sha256"],
                      "expected_updates": plan["expected_updates"],
                      "expected_rollout_slots": plan["expected_rollout_slots"],
                      "claim_created": False, "run_root_created": False,
                      "counters": plan["counts_before_execution"] if "counts_before_execution" in plan else static["counts_before_execution"]}, indent=2))


def mode_preflight(arm: str) -> None:
    a = arm.upper()
    p = arm_paths(a)
    plan = _load_plan(a)
    static = _verify_inputs(a, include_resources=True)
    if plan["config_sha256"] != static["config"]["config_file_sha256"] or plan["schedule_manifest_sha256"] != static["schedule"]["schedule_file_sha256"]:
        raise Task88Error("fresh static identity differs from sealed plan")
    if (plan["model"] != static["model"] or plan["model_compatibility"] != static["model_compatibility"]
            or plan["source"] != static["source"] or plan["ray_child_gate"] != static["ray_child_gate"]):
        raise Task88Error("model/runtime identity differs from sealed plan")
    if p["run"].exists() or p["claim"].exists():
        raise Task88Error("preflight unexpectedly found run/claim; no duplicate launch")
    report = {"status": "TASK88_ARM_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH",
              "arm": a, "execution_plan_sha256": plan["plan_sha256"],
              "static_identity": static, "fresh_resource_snapshot": static["resource_snapshot"],
              "claim_created": False, "run_root_created": False,
              "model_calls": 0, "generation_requests": 0, "rollouts": 0,
              "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
              "dev_trajectories": 0, "created_unix": time.time()}
    digest = write_exclusive(p["preflight"], report)
    report["preflight_file_sha256"] = digest
    print(json.dumps(report, sort_keys=True, indent=2))


def _validate_authority(plan: dict[str, Any], auth: dict[str, Any], expected_sha: str) -> None:
    raw = (json.dumps(auth, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise Task88Error("authorization bytes differ from caller-verified SHA")
    if auth.get("status") != "TASK88_ONE_SHOT_ARM_B_V2_AUTHORIZED" or auth.get("issue") != AUTH_ISSUE:
        raise Task88Error("Task88 Issue #3 one-shot authorization binding missing")
    if auth.get("plan_sha256") != plan["plan_sha256"] or auth.get("arm") != plan["arm"]:
        raise Task88Error("authorization is not bound to this exact arm plan")
    if auth.get("no_retry_or_resume") is not True or auth.get("expected_updates") != plan["expected_updates"] or auth.get("expected_rollout_slots") != plan["expected_rollout_slots"]:
        raise Task88Error("authorization budget or one-shot semantics mismatch")


def make_authorization(arm: str) -> Path:
    a = arm.upper()
    p = arm_paths(a)
    plan = _load_plan(a)
    if not p["preflight"].is_file():
        raise Task88Error("passed Task88 preflight is required before materializing issue authorization")
    preflight = json.loads(p["preflight"].read_text())
    if preflight.get("status") != "TASK88_ARM_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH" or preflight.get("execution_plan_sha256") != plan["plan_sha256"]:
        raise Task88Error("Task88 preflight is not bound to this plan")
    path = p["authorization"]
    payload = {"status": "TASK88_ONE_SHOT_ARM_B_V2_AUTHORIZED", "issue": AUTH_ISSUE,
               "arm": a, "plan_sha256": plan["plan_sha256"],
               "expected_updates": plan["expected_updates"], "expected_rollout_slots": plan["expected_rollout_slots"],
               "no_retry_or_resume": True, "created_unix": time.time()}
    sha = write_exclusive(path, payload)
    print(json.dumps({"status": "TASK88_AUTHORIZATION_MATERIALIZED_FROM_ISSUE3", "arm": a,
                      "authorization_path": str(path), "authorization_sha256": sha,
                      "plan_sha256": plan["plan_sha256"], "claim_created": False}, indent=2))
    return path


def dispatch_once(arm: str, confirmed_plan_sha: str, confirmed_auth_sha: str) -> int:
    a = arm.upper()
    p = arm_paths(a)
    plan = _load_plan(a)
    if plan["plan_sha256"] != confirmed_plan_sha:
        raise Task88Error("confirmed plan SHA does not match sealed plan")
    auth_path = p["authorization"]
    auth = json.loads(auth_path.read_text())
    _validate_authority(plan, auth, confirmed_auth_sha)
    saved = json.loads(p["preflight"].read_text())
    if saved.get("status") != "TASK88_ARM_PREFLIGHT_PASS_PENDING_ONE_SHOT_DISPATCH" or saved.get("execution_plan_sha256") != plan["plan_sha256"]:
        raise Task88Error("fresh successful preflight receipt is required")
    static = _verify_inputs(a, include_resources=True)
    if (static["model"] != plan["model"] or static["model_compatibility"] != plan["model_compatibility"]
            or static["source"] != plan["source"]
            or static["schedule"]["schedule_file_sha256"] != plan["schedule_manifest_sha256"]):
        raise Task88Error("fresh dispatch identity differs from sealed plan")
    if static["resource_snapshot"]["disk_free_bytes"] < DISK_RESERVE_BYTES + POST_RUN_FREE_BYTES:
        raise Task88Error("fresh dispatch disk guard failed")
    if p["run"].exists() or p["run"].is_symlink() or p["claim"].exists() or p["claim"].is_symlink():
        raise Task88Error("claim or run root already exists; NEVER retry or resume")
    p["run"].parent.mkdir(parents=True, exist_ok=True)
    p["run"].mkdir(mode=0o700, exist_ok=False)
    for name in ("logs", "metrics", "checkpoints", "exports", "home", "tmp", "cache", "runtime"):
        (p["run"] / name).mkdir(mode=0o700)
    (p["run"] / "metrics/source_imports").mkdir(mode=0o700)
    stdout = p["run"] / "logs/trainer.stdout.log"
    stderr = p["run"] / "logs/trainer.stderr.log"
    for path in (stdout, stderr):
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
    intent = {"status": "TASK88_DISPATCH_INTENT; claim is followed immediately by Popen",
              "arm": a, "plan_sha256": plan["plan_sha256"], "authorization_sha256": confirmed_auth_sha,
              "worker_argv": plan["worker_argv"], "environment_sha256": canonical_sha(plan["parent_environment"]),
              "created_unix": time.time(), "model_calls": 0, "optimizer_updates": 0}
    write_exclusive(p["run"] / "DISPATCH_INTENT.json", intent)
    claim = {"status": "TASK88_ARM_B_V2_GRPO_CLAIM_CONSUMED", "arm": a,
             "issue_authorization": AUTH_ISSUE, "authorization_sha256": confirmed_auth_sha,
             "execution_plan_sha256": plan["plan_sha256"],
             "resolved_config_sha256": plan["config_sha256"],
             "schedule_manifest_sha256": plan["schedule_manifest_sha256"],
             "model_source_tree_sha256": plan["model"]["source_tree_sha256"],
             "expected_updates": plan["expected_updates"], "expected_rollout_slots": plan["expected_rollout_slots"],
             "resume_mode": "none", "no_retry_or_resume": True,
             "model_calls_before_dispatch": 0, "optimizer_updates_before_dispatch": 0,
             "consumed_unix": time.time()}
    write_exclusive(p["claim"], claim)
    # One-shot boundary: Popen is the immediate next state-changing operation.
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = plan["plan_sha256"]
    try:
        with stdout.open("ab", buffering=0) as out, stderr.open("ab", buffering=0) as err:
            child = subprocess.Popen(plan["worker_argv"], cwd=plan["working_directory"], env=env,
                                     stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                     shell=False, close_fds=True, start_new_session=True)
    except BaseException:
        # Claim remains consumed; no retry path is provided.
        raise
    receipt = {"status": "TASK88_POPEN_RETURNED_PID_DURABLE", "arm": a,
               "pid": int(child.pid), "plan_sha256": plan["plan_sha256"],
               "claim_path": str(p["claim"]), "stdout_path": str(stdout), "stderr_path": str(stderr),
               "created_unix": time.time(), "terminal": False,
               "counter_semantics": "dispatch snapshot only; not a completion statement"}
    write_exclusive(p["run"] / "DISPATCH_RETURNED.json", receipt)
    write_exclusive(p["run"] / "MONITOR_PLAN.json", {"pid": int(child.pid), "plan_sha256": plan["plan_sha256"],
                   "poll_paths": [str(p["run"] / "WORKER_BOOT.json"), str(p["run"] / "WORKER_EXIT.json"),
                                  str(p["run"] / "metrics/accounting.jsonl"), str(stdout), str(stderr)],
                   "rules": ["no retry/resume after claim", "missing PID is not completion evidence"]})
    print(json.dumps(receipt, sort_keys=True, indent=2))
    return int(child.pid)


def _write_worker_record(path: Path, payload: dict[str, Any]) -> None:
    write_exclusive(path, payload)


def worker_main(arm: str, plan_path: Path) -> None:
    a = arm.upper()
    plan = json.loads(plan_path.read_text())
    claimed = plan.pop("plan_sha256", None)
    observed = canonical_sha(plan)
    plan["plan_sha256"] = claimed
    if claimed != observed or plan["arm"] != a:
        raise Task88Error("worker plan hash or arm mismatch")
    run_root = Path(plan["run_root"])
    if not run_root.is_dir() or not Path(plan["claim_path"]).is_file():
        raise Task88Error("Task88 worker requires an already-consumed claim/run root")
    env = dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"] = plan["plan_sha256"]
    for key, value in env.items():
        if os.environ.get(key) != value:
            raise Task88Error(f"worker environment differs from plan at {key}")
    if socket.gethostname() != "lh4090-node031":
        raise Task88Error("Task88 worker launched on wrong host")
    boot = {"status": "TASK88_WORKER_BOOTED", "arm": a, "pid": os.getpid(),
            "plan_sha256": plan["plan_sha256"], "created_unix": time.time(),
            "model_calls": 0, "generation_requests": 0, "optimizer_updates": 0,
            "terminal": False}
    _write_worker_record(run_root / "WORKER_BOOT.json", boot)
    try:
        sys.path[:] = [str(TASK83_EXEC), *env["PYTHONPATH"].split(os.pathsep),
                       *[p for p in sys.path if p not in {"", str(Path(__file__).resolve().parent)}]]
        for relative, expected in EXPECTED_SKYRL_FILES.items():
            module_name = relative.removesuffix(".py").replace("/", ".")
            module = importlib.import_module(module_name)
            if Path(module.__file__).resolve(strict=True) != (SKYRL_ROOT / relative).resolve(strict=True) or sha_file(Path(module.__file__)) != expected:
                raise Task88Error(f"Task88 actual SkyRL import path/SHA mismatch: {module_name}")
        if sha_file(TASK83_TRAIN) != EXPECTED_TRAINER_SHA or sha_file(TASK83_ADAPTER) != EXPECTED_ADAPTER_SHA:
            raise Task88Error("Task83 trainer/adapter changed after Task88 claim")
        import ray
        task86_runner, _ = _task86_modules()
        task86_runner.RAY_CHILD_TEMPLATE_HOOK_PATH = RAY_HOOK
        task86_runner.install_ray_init_wrapper(ray, env)
        task86_runner.install_ray_remote_task_wrapper(ray, env)
        module = load_task83_entrypoint()
        sys.argv = [str(TASK83_TRAIN), "--resolved-config", plan["config_path"]]
        module.main()
        exit_record = {"status": "TASK88_TRAINER_MAIN_RETURNED", "arm": a,
                       "pid": os.getpid(), "plan_sha256": plan["plan_sha256"],
                       "created_unix": time.time(), "terminal": True,
                       "counter_source": "trainer accounting/provenance and output receipts; not inferred here"}
        _write_worker_record(run_root / "WORKER_EXIT.json", exit_record)
    except BaseException as exc:
        record = {"status": "TASK88_WORKER_EXITED_WITH_EXCEPTION", "arm": a,
                  "pid": os.getpid(), "plan_sha256": plan["plan_sha256"],
                  "exception_type": type(exc).__name__, "exception": str(exc),
                  "traceback": traceback.format_exc()[-12000:], "created_unix": time.time(),
                  "terminal": True, "no_retry_or_resume": True}
        try:
            _write_worker_record(run_root / "WORKER_EXIT.json", record)
        finally:
            raise


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("prepare", "preflight", "materialize-auth", "dispatch", "worker"), required=True)
    ap.add_argument("--arm", choices=("B",), required=True)
    ap.add_argument("--plan")
    ap.add_argument("--confirmed-plan-sha")
    ap.add_argument("--confirmed-auth-sha")
    args = ap.parse_args()
    if args.mode == "prepare":
        mode_prepare(args.arm)
    elif args.mode == "preflight":
        mode_preflight(args.arm)
    elif args.mode == "materialize-auth":
        make_authorization(args.arm)
    elif args.mode == "dispatch":
        if not args.confirmed_plan_sha or not args.confirmed_auth_sha:
            raise Task88Error("dispatch requires exact caller-confirmed plan and authorization SHA values")
        dispatch_once(args.arm, args.confirmed_plan_sha, args.confirmed_auth_sha)
    elif args.mode == "worker":
        if not args.plan:
            raise Task88Error("worker mode requires --plan")
        worker_main(args.arm, Path(args.plan))


if __name__ == "__main__":
    main()
