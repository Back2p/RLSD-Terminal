#!/usr/bin/env python3
"""Task89 bounded GRPO runner. CPU modes never load weights or start CUDA."""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib
import importlib.util
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path("/mnt/data/ywj/task89_m3_lr3e7_20261019")
R2_ROOT = ROOT / "preclaim_r2"
REVISION = ROOT / "preclaim_r4"
DATA = R2_ROOT / "data"  # immutable Task89 schedule/parquet are reused byte-for-byte from R2
RUNTIME = REVISION / "runtime"
CONFIG_DIR = REVISION / "config"
STATUS = REVISION / "status"
PLAN_PATH = STATUS / "TASK89_EXECUTION_PLAN.json"
PREFLIGHT_PATH = STATUS / "TASK89_PRECLAIM_PREFLIGHT.json"
AUTH_PATH = STATUS / "TASK89_GRPO_AUTH.json"
TRAIN_ROOT = ROOT / "runs/grpo_m3_lr3e7_seed17_u5"
CLAIM_PATH = ROOT / "status/TASK89_GRPO_CLAIM.json"
SCHEDULE_PATH = DATA / "TASK89_TRAIN_SCHEDULE.json"
PARQUET_PATH = DATA / "task89_m3_lr3e7_seed17_train.parquet"
CONFIG_PATH = CONFIG_DIR / "TASK89_RESOLVED_GRPO.json"
CONFIG_MANIFEST_PATH = CONFIG_DIR / "TASK89_CONFIG_MANIFEST.json"
RAY_GATE_PATH = REVISION / "status/TASK89_RAY_IMPORT_GATE.json"
RAY_ATTESTATIONS = REVISION / "status/ray_child_attestations"

PINNED_PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
TASK86_ROOT = Path("/mnt/data/ywj/task86_sft_grpo_20261018")
TASK86_RECOVERY = TASK86_ROOT / "recovery04_raychildfix"
TASK86_RUNNER_PATH = TASK86_RECOVERY / "task86_grpo_runner.py"
TASK86_PREFLIGHT_PATH = TASK86_RECOVERY / "task86_grpo_preflight.py"
TASK86_SCHEDULE_PATH = TASK86_ROOT / "manifests/TASK86_GRPO_SCHEDULE_RECOVERY03.json"
TASK86_PARQUET_PATH = TASK86_ROOT / "data/grpo_train10_schedule_seed17_recovery03.parquet"
TASK86_SPLIT_PATH = TASK86_ROOT / "manifests/task86_split_eval_manifest.json"
TASK86_EVAL_PATH = TASK86_ROOT / "manifests/task86_m0_m2_eval_manifest_v1.json"
TASK88_ROOT = Path("/mnt/data/ywj/task88_grpo_20261018")
TASK88_B2_RUNNER = TASK88_ROOT / "runtime_revision_4/task88_runner_bv2.py"
TASK88_B3_CONFIG = TASK88_ROOT / "config_revision_b_v3/ARM_B_V3_RESOLVED_CONFIG.json"
M3_SOURCE = TASK86_ROOT / "runs/grpo_sft_m2_seed17_raychildfix_20261018/exports/global_step_6/policy"
M3_VIEW = TASK88_ROOT / "models/m3_native_qwen3_architecture_view"
M3_VIEW_ATTESTATION = TASK88_ROOT / "models/M3_METADATA_VIEW_ATTESTATION.json"
TASK83_EXEC = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926/recovery/post_incident_n20_20260927/training/seed17_n20_controlled_20260927/runtime/n20_exec")
TASK83_TRAINER = TASK83_EXEC / "turn_credit_pilot_train.py"
TASK83_ADAPTER = TASK83_EXEC / "n20_termigen_adapter.py"
SKYRL_ROOT = Path("/mnt/data/ywj/task83_sft_grpo_n20_seed17_20261017_source_v2/skyrl-train")

EXPECTED = {
    "task89_schedule_sha256": "731221f6c9b92e351361ea47db343b78a1d0653bfe903303be6380564ae90baf",
    "task89_schedule_canonical_sha256": "9cd2126148405f92c88d688f6c6ed71620d59c97d34f8928ec8c09aeb91228fc",
    "task89_parquet_sha256": "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c",
    "task86_schedule_sha256": "85567df8cab82f83cb1d308ce09f58a39137cb135afd7e1b263763eec7545e94",
    "task86_parquet_sha256": "5db4eeef935468be20da4499f44a16c2ae267d7805072c2269d55e4838bb7f5c",
    "task86_split_sha256": "b529ca5322cff1e7c7dfebf78075ab2a04cb4cc6e5efb953e5a7ec736d8a9b7e",
    "task86_eval_sha256": "abe54595a3d746c5e8259169257c68f11931ad0896c3a236348651ea8d5f96d4",
    "task83_trainer_sha256": "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915",
    "task83_adapter_sha256": "f05141d75669f198bb4425dadabbb1628db84b5a521358075ce767d29fa70051",
    "task86_runner_sha256": "2ae40054b41ca7bb1aa2b2d52abec53c5199cc0a29a959cd07beb25282b571fd",
    "task86_preflight_sha256": "e0ab293f262f7ce13c27b0db725196808c827f48286fe866cfe5e33bca0fd51c",
    "task88_b2_runner_sha256": "32abb0a92e2a00cca187be17948f1d048b71bd056cd772eb0cb0929282b63986",
    "task88_b3_config_sha256": "134bdf92752f5f4a3686ef5bdc3d592a45e1a02f5e8948bdfdc682aa7bd91787",
    "m3_tree_sha256": "e80c0fcbcefb56170c962000354fd505bd59c820b58c3ebe1ee962469ba604ab",
    "m3_source_config_sha256": "a0d9d1b1b79e5632791e524a1b0e0cab0f7c3e328feb598e02c1b112658350a8",
    "m3_view_config_sha256": "ff45a577760154563362bc19316fb64261d4ff899d88a58f7cee8ca42bfaa393",
    "m3_view_attestation_sha256": "7803b84694c65f5522a66a4a3675c31e3a688f8f7ca61fefba88979e78e8aa89",
    "ray_gate_sha256": "de85f8868818ada8b2cfe4278239e37bcbb6df99ea44834fc740593a1f3e0f0b",
    "ray_hook_sha256": "01ea499321cf9d508401e0199718281fee6f46767f4e212f01da8aa18d1e361e",
    "shim_sha256": "92b7fad7ab2f358f2badd855990b5e19a72d6a173c167a7507ecfef8616f8ea6",
    "prompt_dataset_sha256": "11bfd419a085ff5044968570913f46f35542580465defa0bd854be7cabf4af5b",
    "skyrl_trainer_sha256": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
    "skyrl_training_batch_sha256": "c0bf97683793296bf705f3358a7a8e26b1c6d1b413d10ccfa7b352173063cd53",
    "skyrl_worker_sha256": "98211acddace41765181a274569823d3d92214fb8daa94b9bb7acbb99dd64da4",
    "skyrl_ppo_utils_sha256": "81eba23e8638307695419fef6f59629bfe7ddb626b1fbaa85b417b95ceec52df",
    "skyrl_generator_utils_sha256": "5cdaf8709dc8216f8803dfa580b7d393cd64475a957dd5e06737b79819c46bc3",
    "skyrl_gym_generator_sha256": "1f092e87bdc5b91c3ed644deb4bcb5a76c50f018449d5bd2db60f526bae12e0b",
}

EXPECTED_GPU_UUIDS = (
    "GPU-76a1c4d1-4f62-4d52-081d-0d3406025924", "GPU-acf45575-d38e-c4f6-eff6-6eb5639971d7",
    "GPU-a5a1b54a-771d-5aaf-b0da-4d0d660d9c39", "GPU-73ef710e-5c90-9bda-cd02-40f0295154ec",
    "GPU-c864a3c2-62de-9294-0351-07ac36735d4f", "GPU-218deb0f-9e30-8fd0-a9e3-dd04e1962d7a",
    "GPU-dcc8a9a9-80db-18d6-12fe-535337516dc7", "GPU-5445fba8-bd1c-f11f-889b-280f85e7859c",
)
DISK_RESERVE_BYTES = 150_000_000_000
POST_RUN_FREE_BYTES = 100_000_000_000
RAM_MIN_BYTES = 128 * 1024**3
EXPORT_BYTES_OBSERVED = 32_778_904_174
TASK89_TRAINER_SHA256 = EXPECTED["task83_trainer_sha256"]
ENTRYPOINT_MODULE = "task83_frozen_n20_grpo_entrypoint"
ISSUE_BINDING = "Back2p/RLSD-Terminal#4; conditional Task89 authorization; issue comment 6253149001"
DISPATCH_DEADLINE_UTC = datetime(2026, 10, 19, 18, 0, 0, tzinfo=timezone.utc)


class Task89Error(RuntimeError):
    pass


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def canonical_sha(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def write_exclusive(path: Path, payload: dict[str, Any]) -> str:
    raw = (json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
    finally:
        os.close(fd)
    dfd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(dfd)
    finally:
        os.close(dfd)
    return hashlib.sha256(raw).hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file() or path.is_symlink():
        raise Task89Error(f"missing or indirect JSON input: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def require_sha(path: Path, expected: str, label: str) -> str:
    if not path.is_file() or path.is_symlink():
        raise Task89Error(f"{label} missing or indirect: {path}")
    actual = sha_file(path)
    if actual != expected:
        raise Task89Error(f"{label} SHA mismatch: expected={expected} actual={actual}")
    return actual


def task89_paths() -> dict[str, Path]:
    return {
        "plan": PLAN_PATH, "preflight": PREFLIGHT_PATH, "authorization": AUTH_PATH,
        "run": TRAIN_ROOT, "claim": CLAIM_PATH, "config": CONFIG_PATH,
        "config_manifest": CONFIG_MANIFEST_PATH, "schedule": SCHEDULE_PATH,
        "parquet": PARQUET_PATH, "model": M3_VIEW, "model_source": M3_SOURCE,
        "updates": 5, "rollouts": 80,
    }


def validate_worker_plan(plan: dict[str, Any]) -> None:
    """Fail closed on the fields consumed by the immutable Task88 worker_main."""
    required = ("arm", "run_root", "claim_path", "config_path", "parent_environment", "plan_sha256")
    missing = [key for key in required if key not in plan]
    if missing or plan.get("arm") != "B" or plan.get("schema") != "task89-m3-low-lr-grpo-one-shot-plan-v1":
        raise Task89Error(f"Task89 plan does not satisfy Task88 worker contract: missing={missing}, arm={plan.get('arm')!r}")
    if not isinstance(plan.get("parent_environment"), dict):
        raise Task89Error("Task89 worker plan parent_environment must be a mapping")


def require_before_dispatch_deadline(now: datetime | None = None) -> str:
    observed = now or datetime.now(timezone.utc)
    if observed.tzinfo is None or observed >= DISPATCH_DEADLINE_UTC:
        raise Task89Error(f"Task89 GPU dispatch deadline passed: deadline={DISPATCH_DEADLINE_UTC.isoformat()} now={observed.isoformat()}")
    return observed.astimezone(timezone.utc).isoformat()


def load_task88_base():
    require_sha(TASK88_B2_RUNNER, EXPECTED["task88_b2_runner_sha256"], "immutable Task88 B2 runner")
    spec = importlib.util.spec_from_file_location("task89_task88_worker_base", TASK88_B2_RUNNER)
    if spec is None or spec.loader is None:
        raise Task89Error("cannot import immutable Task88 worker base")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    module.ENTRYPOINT_SHIM = RUNTIME / f"{ENTRYPOINT_MODULE}.py"
    module.RAY_HOOK = RUNTIME / "task86_ray_child_template_hook.py"
    # Task88's verification API uses logical arm "A" to inspect the sealed M3
    # initializer, while worker_main uses logical arm "B" for the new run.
    # Both identities intentionally resolve to this Task89-only path mapping;
    # no Task88 runner/model/output path is substituted.
    module.arm_paths = lambda arm: task89_paths() if str(arm).upper() in {"A", "B"} else (_ for _ in ()).throw(Task89Error("Task89 accepts only its single run"))
    module.load_task83_entrypoint = load_task89_entrypoint
    return module


def load_task89_entrypoint():
    shim_path = (RUNTIME / f"{ENTRYPOINT_MODULE}.py").resolve(strict=True)
    if os.environ.get("TASK89_ENTRYPOINT_SHIM_PATH") != str(shim_path):
        raise Task89Error("Task89 entrypoint environment path mismatch")
    if os.environ.get("TASK89_ENTRYPOINT_SHIM_SHA256") != sha_file(shim_path):
        raise Task89Error("Task89 entrypoint environment SHA mismatch")
    if os.environ.get("TASK89_TRAINER_PATH") != str(TASK83_TRAINER):
        raise Task89Error("Task89 trainer environment path mismatch")
    require_sha(TASK83_TRAINER, TASK89_TRAINER_SHA256, "Task83 trainer")
    sys.path[:] = [str(RUNTIME), str(TASK83_EXEC), str(TASK86_RECOVERY), str(SKYRL_ROOT), *[p for p in sys.path if p]]
    spec = importlib.util.find_spec(ENTRYPOINT_MODULE)
    if spec is None or spec.origin is None or Path(spec.origin).resolve(strict=True) != shim_path:
        raise Task89Error("Task89 stable import shim resolves to the wrong file")
    module = importlib.import_module(ENTRYPOINT_MODULE)
    if (Path(module.__file__).resolve(strict=True) != TASK83_TRAINER.resolve(strict=True)
            or sha_file(TASK83_TRAINER) != TASK89_TRAINER_SHA256
            or getattr(module, "__task89_shim_path__", None) != str(shim_path)
            or getattr(module, "__task89_shim_sha256__", None) != sha_file(shim_path)
            or getattr(module, "__task89_trainer_sha256__", None) != TASK89_TRAINER_SHA256):
        raise Task89Error("Task89 frozen trainer shim binding mismatch")
    return module


def verify_schedule() -> dict[str, Any]:
    require_sha(SCHEDULE_PATH, EXPECTED["task89_schedule_sha256"], "Task89 schedule")
    require_sha(PARQUET_PATH, EXPECTED["task89_parquet_sha256"], "Task89 parquet")
    require_sha(TASK86_SCHEDULE_PATH, EXPECTED["task86_schedule_sha256"], "Task86 source schedule")
    require_sha(TASK86_PARQUET_PATH, EXPECTED["task86_parquet_sha256"], "Task86 source parquet")
    require_sha(TASK86_SPLIT_PATH, EXPECTED["task86_split_sha256"], "Task86 split")
    require_sha(TASK86_EVAL_PATH, EXPECTED["task86_eval_sha256"], "Task86 DEV manifest")
    manifest = load_json(SCHEDULE_PATH)
    body = {k: v for k, v in manifest.items() if k != "canonical_sha256"}
    if canonical_sha(body) != EXPECTED["task89_schedule_canonical_sha256"] or manifest.get("canonical_sha256") != EXPECTED["task89_schedule_canonical_sha256"]:
        raise Task89Error("Task89 schedule canonical SHA mismatch")
    budget = manifest.get("scientific_budget", {})
    if (manifest.get("status") != "TASK89_SCHEDULE_AND_PRODUCTION_LOADER_REPLAY_PASS_NO_MODEL"
            or budget.get("updates") != 5 or budget.get("total_fresh_rollouts") != 80
            or budget.get("base_seed") != 17 or budget.get("learning_rate") != 3e-7
            or len(manifest.get("rollout_slot_manifest", [])) != 80):
        raise Task89Error("Task89 frozen schedule/budget contract mismatch")
    slots = manifest["rollout_slot_manifest"]
    paths = [x.get("runtime_root") for x in slots]
    seeds = [seed for x in slots for seed in x.get("turn_seeds", [])]
    if (len(set(paths)) != 80 or len(seeds) != 640 or len(set(seeds)) != 640
            or any(x.get("base_seed") != 17 for x in slots)):
        raise Task89Error("Task89 rollout runtime paths or per-turn seeds are not unique")
    if manifest.get("model", {}).get("source_tree_sha256") != EXPECTED["m3_tree_sha256"]:
        raise Task89Error("Task89 schedule is not bound to sealed M3")
    if manifest.get("claim_absent") is not True or manifest.get("run_root_absent") is not True:
        raise Task89Error("Task89 prior state claims a run or claim exists")
    if TRAIN_ROOT.exists() or TRAIN_ROOT.is_symlink() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise Task89Error("Task89 training root/claim already exists; do not retry")
    return {"schedule_sha256": sha_file(SCHEDULE_PATH), "schedule_canonical_sha256": manifest["canonical_sha256"],
            "parquet_sha256": sha_file(PARQUET_PATH), "updates": 5, "rollout_slots": 80,
            "unique_runtime_paths": len(set(paths)), "unique_turn_seeds": len(set(seeds)),
            "task_input_sha256_by_id": manifest.get("production_loader", {}).get("task_input_sha256_by_id"),
            "actual_loader_groups": manifest.get("production_loader", {}).get("actual_groups"),
            "model_source_tree_sha256": manifest["model"]["source_tree_sha256"]}


def verify_config(create: bool = False) -> dict[str, Any]:
    require_sha(TASK88_B3_CONFIG, EXPECTED["task88_b3_config_sha256"], "Task88 B-v3 source config")
    base_cfg = json.loads(TASK88_B3_CONFIG.read_text(encoding="utf-8"))
    new_cfg = copy.deepcopy(base_cfg)
    old_run = "/mnt/data/ywj/task88_grpo_20261018/runs/task88_m0_direct_grpo_u20_v3"
    new_run = str(TRAIN_ROOT)
    def replace(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: replace(v) for k, v in value.items()}
        if isinstance(value, list):
            return [replace(v) for v in value]
        if isinstance(value, str):
            return value.replace(old_run, new_run)
        return value
    new_cfg = replace(new_cfg)
    new_cfg["data"]["train_data"] = [str(PARQUET_PATH)]
    new_cfg["trainer"]["project_name"] = "task89_m3_lr3e7_seed17"
    new_cfg["trainer"]["run_name"] = "task89_m3_lr3e7_seed17_u5"
    new_cfg["trainer"]["policy"]["model"]["path"] = str(M3_VIEW)
    new_cfg["trainer"]["policy"]["optimizer_config"]["lr"] = 3e-7

    changed = {"data.train_data", "trainer.policy.model.path", "trainer.policy.optimizer_config.lr",
               "trainer.ckpt_path", "trainer.export_path", "trainer.project_name", "trainer.run_name",
               "trainer.terminal_rlsd.evidence_dir", "trainer.turn_credit.accounting_path",
               "trainer.turn_credit.provenance_path"}
    observed = _deep_diffs(base_cfg, new_cfg)
    if observed != changed:
        raise Task89Error(f"Task89 config differs from deterministic allowlist: {sorted(observed ^ changed)}")
    trainer = new_cfg["trainer"]
    generator = new_cfg["generator"]
    checks = {
        "model_is_exact_M3_view": trainer["policy"]["model"]["path"] == str(M3_VIEW),
        "LR_is_3e7": trainer["policy"]["optimizer_config"]["lr"] == 3e-7,
        "optimizer_other_fields_unchanged": {k:v for k,v in trainer["policy"]["optimizer_config"].items() if k != "lr"} == {k:v for k,v in base_cfg["trainer"]["policy"]["optimizer_config"].items() if k != "lr"},
        "seed17": trainer["seed"] == 17,
        "one_epoch": trainer["epochs"] == 1,
        "batch4": trainer["train_batch_size"] == 4,
        "five_loader_updates": trainer["epochs"] == 1 and trainer["train_batch_size"] == 4,
        "H8": generator["max_turns"] == 8,
        "4_rollouts": generator["n_samples_per_prompt"] == 4,
        "TP4_SP2": generator["inference_engine_tensor_parallel_size"] == 4 and trainer["policy"]["sequence_parallel_size"] == 2,
        "temperature_0.7_top_p_0.95": generator["sampling_params"]["temperature"] == 0.7 and generator["sampling_params"]["top_p"] == 0.95,
        "KL_0.001": trainer["algorithm"]["kl_loss_coef"] == 0.001,
        "pure_GRPO": trainer["algorithm"]["advantage_estimator"] == "grpo" and trainer["terminal_rlsd"]["enabled"] is False,
        "fresh_optimizer": trainer["resume_mode"] == "none" and trainer["resume_path"] is None,
        "no_intermediate_checkpoint": trainer["ckpt_interval"] == 0 and trainer["hf_save_interval"] == -1,
        "final_U5_export_only": trainer["turn_credit"]["save_final_export"] is True,
        "parquet_bound": trainer.get("train_batch_size") == 4 and new_cfg["data"]["train_data"] == [str(PARQUET_PATH)],
    }
    if not all(checks.values()):
        raise Task89Error(f"Task89 resolved config check failed: {checks}")
    if create:
        CONFIG_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        raw = (json.dumps(new_cfg, sort_keys=True, indent=2, ensure_ascii=False) + "\n").encode()
        if CONFIG_PATH.exists():
            if CONFIG_PATH.read_bytes() != raw:
                raise Task89Error("existing Task89 config differs; preserve it, do not overwrite")
        else:
            fd = os.open(CONFIG_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
        manifest = {"schema":"task89-config-manifest-v1", "source_task88_b3_config_sha256":sha_file(TASK88_B3_CONFIG),
                    "config_sha256":sha_file(CONFIG_PATH), "config_canonical_sha256":canonical_sha(new_cfg),
                    "changed_paths_from_task88_b3":sorted(changed), "checks":checks,
                    "scientific_budget":{"updates":5,"rollouts":80,"seed":17,"lr":3e-7},
                    "checkpoint_policy":"no intermediate checkpoint; final U5 HF export only"}
        if CONFIG_MANIFEST_PATH.exists():
            if load_json(CONFIG_MANIFEST_PATH) != manifest:
                raise Task89Error("existing Task89 config manifest differs; preserve it")
        else:
            write_exclusive(CONFIG_MANIFEST_PATH, manifest)
    if not CONFIG_PATH.is_file():
        raise Task89Error("Task89 resolved config has not been materialized")
    config = load_json(CONFIG_PATH)
    if config != new_cfg:
        raise Task89Error("materialized Task89 config bytes are not deterministic expected content")
    return {"config_path":str(CONFIG_PATH), "config_sha256":sha_file(CONFIG_PATH),
            "config_canonical_sha256":canonical_sha(new_cfg), "manifest_sha256":sha_file(CONFIG_MANIFEST_PATH) if CONFIG_MANIFEST_PATH.exists() else None,
            "changed_paths_from_task88_b3":sorted(changed), "checks":checks}


def _deep_diffs(a: Any, b: Any, prefix: str = "") -> set[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        out: set[str] = set()
        for key in sorted(set(a) | set(b)):
            dotted = f"{prefix}.{key}" if prefix else key
            if key not in a or key not in b:
                out.add(dotted)
            else:
                out |= _deep_diffs(a[key], b[key], dotted)
        return out
    return set() if a == b else {prefix}


def gpu_snapshot() -> dict[str, Any]:
    g = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,memory.used,utilization.gpu", "--format=csv,noheader"], check=True, capture_output=True, text=True, timeout=15).stdout.splitlines()
    p = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"], check=True, capture_output=True, text=True, timeout=15).stdout.splitlines()
    return {"gpus": [x.strip() for x in g], "compute_processes": [x.strip() for x in p if x.strip()]}


def resource_snapshot() -> dict[str, Any]:
    if socket.gethostname() != "lh4090-node031":
        raise Task89Error(f"wrong host: {socket.gethostname()}")
    gpu = gpu_snapshot()
    uuids = tuple(line.split(",")[1].strip() for line in gpu["gpus"])
    memories = [line.split(",")[2].strip() for line in gpu["gpus"]]
    if uuids != EXPECTED_GPU_UUIDS or len(gpu["gpus"]) != 8:
        raise Task89Error(f"8x4090 GPU UUID identity mismatch: {uuids}")
    if gpu["compute_processes"] or any(x != "0 MiB" for x in memories):
        raise Task89Error(f"GPU resource gate not idle: {gpu}")
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith(("MemAvailable:", "MemTotal:")):
            k, v = line.split(":", 1); mem[k] = int(v.strip().split()[0]) * 1024
    free = shutil.disk_usage("/mnt/data/ywj").free
    reservation = 2 * EXPORT_BYTES_OBSERVED + 32 * 1024**3 + 32 * 1024**3 + 1 * 1024**3
    projected = free - reservation
    if mem.get("MemAvailable", 0) < RAM_MIN_BYTES:
        raise Task89Error(f"available host RAM below Task88-based 128GiB guard: {mem}")
    if free < DISK_RESERVE_BYTES or projected < POST_RUN_FREE_BYTES:
        raise Task89Error(f"disk guard failed: free={free} reservation={reservation} projected={projected}")
    return {"hostname":socket.gethostname(), "gpu":gpu, "gpu_uuid_order":list(uuids),
            "memory":mem, "disk_free_bytes":free, "reservation_bytes":reservation,
            "projected_free_bytes":projected, "disk_guard_bytes":DISK_RESERVE_BYTES,
            "post_run_free_floor_bytes":POST_RUN_FREE_BYTES, "captured_unix":time.time(),
            "other_user_containers_touched":False}


def verify_model_and_sources() -> dict[str, Any]:
    require_sha(TASK83_TRAINER, EXPECTED["task83_trainer_sha256"], "Task83 trainer")
    require_sha(TASK83_ADAPTER, EXPECTED["task83_adapter_sha256"], "Task83 TermiGen adapter")
    require_sha(TASK86_RUNNER_PATH, EXPECTED["task86_runner_sha256"], "Task86 runner")
    require_sha(TASK86_PREFLIGHT_PATH, EXPECTED["task86_preflight_sha256"], "Task86 preflight")
    require_sha(TASK88_B2_RUNNER, EXPECTED["task88_b2_runner_sha256"], "Task88 immutable worker base")
    require_sha(M3_VIEW / "config.json", EXPECTED["m3_view_config_sha256"], "M3 Qwen3 runtime config")
    require_sha(M3_SOURCE / "config.json", EXPECTED["m3_source_config_sha256"], "M3 source config")
    require_sha(M3_VIEW_ATTESTATION, EXPECTED["m3_view_attestation_sha256"], "M3 metadata-view attestation")
    if sha_file(RUNTIME / "task86_ray_child_template_hook.py") != EXPECTED["ray_hook_sha256"]:
        raise Task89Error("Task89 pre-run Ray hook hash mismatch")
    if sha_file(RUNTIME / f"{ENTRYPOINT_MODULE}.py") != EXPECTED["shim_sha256"]:
        raise Task89Error("Task89 Ray entrypoint shim hash mismatch")
    require_sha(RAY_GATE_PATH, EXPECTED["ray_gate_sha256"], "Task89 real CPU Ray gate")
    gate = load_json(RAY_GATE_PATH)
    if gate.get("status") != "TASK89_REAL_CPU_RAY_ENTRYPOINT_GATE_PASS_NO_MODEL" or gate.get("training_claim_created") or gate.get("training_run_root_created"):
        raise Task89Error("Task89 real Ray-child gate is not a clean PASS")
    if any(gate.get(k) != 0 for k in ("model_calls","generation_requests","rollouts","optimizer_updates","critic_calls","teacher_forwards","endpoint_trajectories")):
        raise Task89Error("Task89 CPU Ray gate has nonzero model counters")
    import pyarrow.parquet as pq
    if pq.read_table(PARQUET_PATH).num_rows != 20:
        raise Task89Error("Task89 Parquet must contain exactly twenty prompts/five batches")
    model = {"source_tree_sha256":EXPECTED["m3_tree_sha256"], "source_root":str(M3_SOURCE),
             "runtime_root":str(M3_VIEW), "config_sha256":EXPECTED["m3_view_config_sha256"],
             "metadata_view_attestation_sha256":EXPECTED["m3_view_attestation_sha256"]}
    # Validate all M3 source/view symlink relationships and CPU compatibility evidence via the accepted Task88 verifier.
    b2 = load_task88_base()
    _, pf = b2._task86_modules()
    m3_identity = b2._verify_models("A", pf)
    m3_cpu = b2._verify_cpu_model_compatibility("A", m3_identity)
    if m3_identity.get("source_tree_sha256") != EXPECTED["m3_tree_sha256"] or m3_cpu.get("status") != "PASS":
        raise Task89Error("Task88 M3 source/view or CPU loadability attestation failed")
    return {"model":model,"model_identity_check":m3_identity,"model_cpu_compatibility":m3_cpu,
            "trainer_sha256":sha_file(TASK83_TRAINER),"adapter_sha256":sha_file(TASK83_ADAPTER),
            "task86_runner_sha256":sha_file(TASK86_RUNNER_PATH),"task86_preflight_sha256":sha_file(TASK86_PREFLIGHT_PATH),
            "task88_worker_base_sha256":sha_file(TASK88_B2_RUNNER),"ray_gate_sha256":sha_file(RAY_GATE_PATH),
            "ray_gate_status":gate["status"]}


def controlled_environment(source_commit: str) -> tuple[dict[str, str], dict[str, Any]]:
    runner_spec = importlib.util.spec_from_file_location("task89_task86_runner_for_env", TASK86_RUNNER_PATH)
    if runner_spec is None or runner_spec.loader is None:
        raise Task89Error("cannot import pinned Task86 environment helpers")
    runner = importlib.util.module_from_spec(runner_spec)
    sys.modules[runner_spec.name] = runner
    runner_spec.loader.exec_module(runner)
    binding = {"n20_trainer_sha256":EXPECTED["task83_trainer_sha256"],
               "n20_termigen_adapter_sha256":EXPECTED["task83_adapter_sha256"],
               "skyrl_import_selected_file_hashes":{
                   "skyrl_train/workers/worker.py":EXPECTED["skyrl_worker_sha256"],
                   "skyrl_train/utils/ppo_utils.py":EXPECTED["skyrl_ppo_utils_sha256"],
                   "skyrl_train/generators/utils.py":EXPECTED["skyrl_generator_utils_sha256"],
                   "skyrl_train/generators/skyrl_gym_generator.py":EXPECTED["skyrl_gym_generator_sha256"]}}
    host = runner.snapshot_host_environment(dict(os.environ))
    ipc = runner.create_short_ipc_parent(Path("/mnt/data/ywj"))
    mp = runner.create_short_multiprocessing_parent(Path("/mnt/data/ywj"))
    op = runner.create_operation_root(Path("/mnt/data/ywj"), f"task89_operation_{time.time_ns()}")
    env, audit = runner.build_controlled_environment(operation_root=op, run_root=TRAIN_ROOT,
        ipc_parent=ipc, mp_parent=mp, source_bindings=binding,
        host_snapshot=host, host_path=host["host_path"])
    old = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([str(RUNTIME), str(TASK83_EXEC), str(TASK86_RECOVERY), str(SKYRL_ROOT), old]).strip(os.pathsep)
    shim = RUNTIME / f"{ENTRYPOINT_MODULE}.py"
    hook = RUNTIME / "task86_ray_child_template_hook.py"
    env.update({
        "TASK88_ROOT":str(ROOT), "TASK88_ARM":"B", "TASK88_MODEL_ROOT":str(M3_VIEW),
        "TASK88_MODEL_SOURCE_TREE_SHA256":EXPECTED["m3_tree_sha256"],
        "TASK88_TRAINER_PATH":str(TASK83_TRAINER), "TASK88_TRAINER_SHA256":EXPECTED["task83_trainer_sha256"],
        "TASK88_ENTRYPOINT_MODULE":ENTRYPOINT_MODULE, "TASK88_ENTRYPOINT_SHIM_PATH":str(shim),
        "TASK88_ENTRYPOINT_SHIM_SHA256":sha_file(shim),
        "TASK86_RAY_CHILD_TEMPLATE_HOOK_PATH":str(hook), "TASK86_RAY_CHILD_TEMPLATE_HOOK_SHA256":sha_file(hook),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_PATH":str(TASK86_RECOVERY / "task86_m2_qwen3_template_override.py"),
        "TASK86_RAY_CHILD_TEMPLATE_OVERRIDE_SHA256":sha_file(TASK86_RECOVERY / "task86_m2_qwen3_template_override.py"),
        "TASK86_RAY_CHILD_PREFLIGHT_PATH":str(TASK86_PREFLIGHT_PATH), "TASK86_RAY_CHILD_PREFLIGHT_SHA256":sha_file(TASK86_PREFLIGHT_PATH),
        "TASK86_RAY_CHILD_MODEL_ROOT":str(M3_VIEW), "TASK86_RAY_CHILD_BASELINE_MODEL_ROOT":str(M3_VIEW),
        "TASK86_RAY_CHILD_M2_TREE_SHA256":EXPECTED["m3_tree_sha256"], "TASK86_RAY_CHILD_M2_CONFIG_SHA256":sha_file(M3_VIEW / "config.json"),
        "TASK86_RAY_CHILD_SKYRL_ROOT":str(SKYRL_ROOT),
        "TASK86_RAY_CHILD_UTILS_SHA256":EXPECTED["skyrl_generator_utils_sha256"],
        "TASK86_RAY_CHILD_GENERATOR_SHA256":EXPECTED["skyrl_gym_generator_sha256"],
        "TASK86_RAY_CHILD_TRAINER_PATH":str(TASK83_TRAINER), "TASK86_RAY_CHILD_TRAINER_SHA256":EXPECTED["task83_trainer_sha256"],
        "TASK83_SOURCE_ATTESTATION_DIR":str(TRAIN_ROOT / "metrics/source_imports"),
        "TASK83_PLAN_SHA256":"<bound-before-one-shot-dispatch>",
        "TASK89_ROOT":str(ROOT), "TASK89_RUN_ROOT":str(TRAIN_ROOT),
        "TASK89_TRAINER_PATH":str(TASK83_TRAINER), "TASK89_TRAINER_SHA256":EXPECTED["task83_trainer_sha256"],
        "TASK89_ENTRYPOINT_SHIM_PATH":str(shim), "TASK89_ENTRYPOINT_SHIM_SHA256":sha_file(shim),
        "TASK89_M3_MODEL_ROOT":str(M3_VIEW), "TASK89_M3_TREE_SHA256":EXPECTED["m3_tree_sha256"],
        "TASK89_M3_CONFIG_SHA256":sha_file(M3_VIEW / "config.json"),
        "TASK89_SKYRL_ROOT":str(SKYRL_ROOT), "TASK89_SKYRL_UTILS_SHA256":EXPECTED["skyrl_generator_utils_sha256"],
        "TASK89_SKYRL_GENERATOR_SHA256":EXPECTED["skyrl_gym_generator_sha256"],
        "TASK89_RAY_ATTESTATION_DIR":str(TRAIN_ROOT / "metrics/ray_child_attestations"),
        "TASK89_RUNNER_SHA256":sha_file(Path(__file__).resolve()),
        "TASK89_SOURCE_BUNDLE_COMMIT_SHA":source_commit,
    })
    for key in ("RAY_ADDRESS","RAY_REDIS_ADDRESS","RAY_JOB_ID"):
        env.pop(key,None)
    audit.update({"operation_root":str(op),"ray_ipc_root":str(ipc),"multiprocessing_tmp_root":str(mp),
                  "environment_sha256":canonical_sha(env),"environment_keys":sorted(env),
                  "task89_source_commit":source_commit,"task89_hook_sha256":sha_file(hook),
                  "task89_shim_sha256":sha_file(shim)})
    return env,audit


def expected_runner_hash() -> str:
    return sha_file(Path(__file__).resolve())


def classify_processes(active_lines: list[str], own_pid: int) -> tuple[list[str], list[str]]:
    """Classify actual services separately from command wrappers mentioning them."""
    matches=[]
    observed_wrappers=[]
    for line in active_lines:
        fields=line.strip().split(None,2)
        if len(fields) < 2: continue
        try: pid=int(fields[0])
        except Exception: continue
        comm=fields[1]
        args=fields[2] if len(fields)>2 else ""
        if pid == own_pid: continue
        task_runner = any(marker in args for marker in (
            "turn_credit_pilot_train.py", "task89_execution_runner.py --mode worker",
            "task88_bv3_runner.py --mode worker"))
        live_service = comm in {"raylet","gcs_server","vllm"} or (
            comm.startswith("python") and any(marker in args for marker in (
                "vllm.entrypoints", "vllm.engine", "vllm serve", "VLLMEngine")))
        if task_runner or live_service:
            matches.append(line.strip()[:1000])
        elif "vllm" in args.casefold():
            # Preserve/leave Docker, tmux and launcher wrappers untouched. They
            # do not count as an actual vLLM service absent a live service PID
            # or an NVIDIA compute PID (checked independently above).
            observed_wrappers.append(line.strip()[:1000])
    return matches, observed_wrappers


def verify_static(source_commit: str, include_resources: bool) -> dict[str, Any]:
    if not source_commit or len(source_commit) != 40:
        raise Task89Error("an exact verified GitHub source bundle commit SHA is required")
    schedule = verify_schedule()
    config = verify_config(create=True)
    model_source = verify_model_and_sources()
    resource = resource_snapshot() if include_resources else None
    active = subprocess.run(["ps","-eo","pid=,comm=,args="],check=True,capture_output=True,text=True,timeout=10).stdout.splitlines()
    matches,observed_idle_wrappers=classify_processes(active,os.getpid())
    if matches:
        raise Task89Error(f"active trainer/Ray/vLLM process blocks Task89: {matches[:10]}")
    return {"task":"Task89","status":"TASK89_STATIC_GATES_PASS_NO_CLAIM" if include_resources else "TASK89_STATIC_IDENTITY_PASS_NO_CLAIM",
            "source_bundle_commit_sha":source_commit,"schedule":schedule,"config":config,
            "model_and_sources":model_source,"resources":resource,"active_relevant_processes":matches,
            "observed_nonblocking_external_wrappers":observed_idle_wrappers,
            "claim_created":False,"training_run_root_created":False,
            "counters":{"model_loads":0,"forward_calls":0,"generation_requests":0,"rollouts":0,
                        "optimizer_updates":0,"critic_calls":0,"teacher_forwards":0,"endpoint_trajectories":0},
            "captured_unix":time.time()}


def write_plan(source_commit: str) -> dict[str, Any]:
    if PLAN_PATH.exists() or PLAN_PATH.is_symlink() or PREFLIGHT_PATH.exists() or AUTH_PATH.exists():
        raise Task89Error("Task89 R3 plan/preflight/auth path exists; preserve and do not overwrite")
    if TRAIN_ROOT.exists() or CLAIM_PATH.exists():
        raise Task89Error("Task89 training run/claim exists; no retry")
    STATUS.mkdir(mode=0o700, parents=True, exist_ok=True)
    plan = verify_static(source_commit, include_resources=True)
    env,audit = controlled_environment(source_commit)
    plan.update({"schema":"task89-m3-low-lr-grpo-one-shot-plan-v1", "arm":"B", "run_root":str(TRAIN_ROOT),
        "claim_path":str(CLAIM_PATH),"schedule_path":str(SCHEDULE_PATH),"parquet_path":str(PARQUET_PATH),
        "config_path":str(CONFIG_PATH),"config_sha256":sha_file(CONFIG_PATH),
        "schedule_sha256":sha_file(SCHEDULE_PATH),"parquet_sha256":sha_file(PARQUET_PATH),
        "runner_path":str(Path(__file__).resolve()),"runner_sha256":expected_runner_hash(),
        "worker_argv":[str(PINNED_PYTHON),str(Path(__file__).resolve()),"--mode","worker","--plan",str(PLAN_PATH)],
        "trainer_argv":[str(PINNED_PYTHON),str(TASK83_TRAINER),"--resolved-config",str(CONFIG_PATH)],
        "working_directory":str(TASK83_EXEC),"parent_environment":env,"environment_audit":audit,
        "updates":5,"rollout_slots":80,"generation_request_max":None,
        "checkpoint_policy":"no intermediate checkpoint; final U5 HF export only",
        "resume_mode":"none","no_retry_or_resume":True,
        "authorization_source":ISSUE_BINDING,"model_calls_before_claim":0,"optimizer_updates_before_claim":0})
    plan["plan_sha256"] = canonical_sha(plan)
    validate_worker_plan(plan)
    digest=write_exclusive(PLAN_PATH,plan)
    return {"status":"TASK89_PLAN_PREPARED_NO_CLAIM","plan_sha256":plan["plan_sha256"],
            "plan_file_sha256":digest,"source_bundle_commit_sha":source_commit,
            "claim_created":False,"training_run_root_created":False,"updates":5,"rollouts":80}


def read_plan() -> dict[str, Any]:
    plan=load_json(PLAN_PATH)
    claimed=plan.pop("plan_sha256",None)
    actual=canonical_sha(plan)
    plan["plan_sha256"]=claimed
    if claimed != actual or plan.get("schema") != "task89-m3-low-lr-grpo-one-shot-plan-v1":
        raise Task89Error("Task89 plan self-hash/schema mismatch")
    return plan


def fresh_preflight(verified_source_commit: str) -> dict[str, Any]:
    if PREFLIGHT_PATH.exists() or PREFLIGHT_PATH.is_symlink() or AUTH_PATH.exists() or CLAIM_PATH.exists() or TRAIN_ROOT.exists():
        raise Task89Error("preflight must be fresh and pre-claim; existing preflight/auth/run/claim is immutable")
    plan=read_plan()
    if verified_source_commit != plan["source_bundle_commit_sha"]:
        raise Task89Error("caller did not confirm the exact source bundle commit")
    static=verify_static(verified_source_commit,include_resources=True)
    if static["schedule"] != plan["schedule"] or static["config"] != plan["config"] or static["model_and_sources"] != plan["model_and_sources"]:
        raise Task89Error("fresh preflight identity differs from sealed Task89 plan")
    receipt={"schema":"task89-preclaim-preflight-v1","status":"TASK89_PRECLAIM_PASS_PENDING_GITHUB_REVERSE_VERIFICATION",
        "plan_sha256":plan["plan_sha256"],"plan_file_sha256":sha_file(PLAN_PATH),
        "source_bundle_commit_sha":verified_source_commit,"static_identity":static,
        "counters":static["counters"],"claim_created":False,"training_run_root_created":False,
        "captured_unix":time.time()}
    digest=write_exclusive(PREFLIGHT_PATH,receipt)
    receipt["preflight_file_sha256"]=digest
    return receipt


def materialize_auth(verified_source_commit: str, verified_preclaim_commit: str) -> dict[str, Any]:
    plan=read_plan()
    pre=load_json(PREFLIGHT_PATH)
    if (pre.get("status") != "TASK89_PRECLAIM_PASS_PENDING_GITHUB_REVERSE_VERIFICATION"
            or pre.get("plan_sha256") != plan["plan_sha256"]
            or verified_source_commit != plan["source_bundle_commit_sha"]
            or len(verified_preclaim_commit) != 40):
        raise Task89Error("exact successful preflight and GitHub commits are required")
    if AUTH_PATH.exists() or CLAIM_PATH.exists() or TRAIN_ROOT.exists():
        raise Task89Error("Task89 auth/run/claim already exists; no retry")
    auth={"status":"TASK89_GRPO_ONE_SHOT_AUTHORIZED_BY_ISSUE4_CONDITIONAL_GO",
        "issue":"https://github.com/Back2p/RLSD-Terminal/issues/4",
        "issue_comment_id":6253149001,"authorization_source":ISSUE_BINDING,
        "source_bundle_commit_sha":verified_source_commit,"preclaim_evidence_commit_sha":verified_preclaim_commit,
        "plan_sha256":plan["plan_sha256"],"config_sha256":plan["config_sha256"],
        "schedule_sha256":plan["schedule_sha256"],"parquet_sha256":plan["parquet_sha256"],
        "m3_tree_sha256":EXPECTED["m3_tree_sha256"],"updates":5,"rollout_slots":80,
        "learning_rate":3e-7,"seed":17,"no_retry_or_resume":True,"max_launches":1,
        "not_authorized":"any extra training arm, hyperparameter change, second claim, or endpoint retry",
        "created_unix":time.time()}
    digest=write_exclusive(AUTH_PATH,auth)
    return {"status":"TASK89_CONDITIONAL_AUTH_MATERIALIZED_NO_CLAIM","authorization_path":str(AUTH_PATH),
            "authorization_sha256":digest,"plan_sha256":plan["plan_sha256"],"claim_created":False}


def dispatch_once(verified_auth_sha: str, verified_auth_commit: str) -> dict[str, Any]:
    require_before_dispatch_deadline()
    plan=read_plan()
    if sha_file(Path(__file__).resolve()) != plan["runner_sha256"]:
        raise Task89Error("Task89 runner source changed after plan sealing")
    if len(verified_auth_commit) != 40:
        raise Task89Error("invalid verified GitHub authorization commit identity")
    auth=load_json(AUTH_PATH)
    if sha_file(AUTH_PATH) != verified_auth_sha:
        raise Task89Error("local Task89 authorization SHA differs from caller-verified GitHub bytes")
    if (auth.get("status")!="TASK89_GRPO_ONE_SHOT_AUTHORIZED_BY_ISSUE4_CONDITIONAL_GO"
            or auth.get("plan_sha256")!=plan["plan_sha256"] or auth.get("updates")!=5
            or auth.get("rollout_slots")!=80 or auth.get("learning_rate")!=3e-7
            or auth.get("no_retry_or_resume") is not True or auth.get("max_launches")!=1):
        raise Task89Error("Task89 one-shot authorization contract mismatch")
    pre=load_json(PREFLIGHT_PATH)
    if pre.get("status")!="TASK89_PRECLAIM_PASS_PENDING_GITHUB_REVERSE_VERIFICATION" or pre.get("plan_sha256")!=plan["plan_sha256"]:
        raise Task89Error("fresh passed preclaim receipt is absent")
    source_commit=plan["source_bundle_commit_sha"]
    static=verify_static(source_commit,include_resources=True)
    if TRAIN_ROOT.exists() or TRAIN_ROOT.is_symlink() or CLAIM_PATH.exists() or CLAIM_PATH.is_symlink():
        raise Task89Error("Task89 run/claim exists; one-shot cannot be repeated")
    require_before_dispatch_deadline()
    TRAIN_ROOT.parent.mkdir(parents=True,exist_ok=True)
    TRAIN_ROOT.mkdir(mode=0o700,exist_ok=False)
    for name in ("logs","metrics","checkpoints","exports","home","tmp","cache","runtime"):
        (TRAIN_ROOT/name).mkdir(mode=0o700)
    (TRAIN_ROOT/"metrics/source_imports").mkdir(mode=0o700)
    (TRAIN_ROOT/"metrics/ray_child_attestations").mkdir(mode=0o700)
    stdout=TRAIN_ROOT/"logs/trainer.stdout.log"; stderr=TRAIN_ROOT/"logs/trainer.stderr.log"
    for p in (stdout,stderr):
        fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600); os.close(fd)
    write_exclusive(TRAIN_ROOT/"DISPATCH_INTENT.json",{"status":"TASK89_DISPATCH_INTENT_CLAIM_NEXT_POPEN",
        "plan_sha256":plan["plan_sha256"],"authorization_sha256":verified_auth_sha,
        "worker_argv":plan["worker_argv"],"resource_snapshot":static["resources"],
        "counters_before_claim":pre["counters"],"created_unix":time.time()})
    env=dict(plan["parent_environment"])
    env["TASK83_PLAN_SHA256"]=plan["plan_sha256"]
    env["TASK89_PLAN_SHA256"]=plan["plan_sha256"]
    env["TASK89_RUNNER_SHA256"]=plan["runner_sha256"]
    claim={"status":"TASK89_GRPO_CLAIM_CONSUMED","issue":"Back2p/RLSD-Terminal#4",
        "issue_authorization_commit_sha":verified_auth_commit,"authorization_sha256":verified_auth_sha,
        "execution_plan_sha256":plan["plan_sha256"],"source_bundle_commit_sha":source_commit,
        "preclaim_evidence_commit_sha":auth["preclaim_evidence_commit_sha"],
        "config_sha256":plan["config_sha256"],"schedule_sha256":plan["schedule_sha256"],
        "parquet_sha256":plan["parquet_sha256"],"m3_tree_sha256":EXPECTED["m3_tree_sha256"],
        "updates":5,"rollout_slots":80,"learning_rate":3e-7,"seed":17,
        "resume_mode":"none","no_retry_or_resume":True,"max_launches":1,
        "model_calls_before_dispatch":0,"optimizer_updates_before_dispatch":0,
        "dispatch_deadline_check_utc":require_before_dispatch_deadline(),"consumed_unix":time.time()}
    write_exclusive(CLAIM_PATH,claim)
    # The claim is irreversible. The next operation intentionally starts the only worker.
    with stdout.open("ab",buffering=0) as out, stderr.open("ab",buffering=0) as err:
        child=subprocess.Popen(plan["worker_argv"],cwd=plan["working_directory"],env=env,
            stdin=subprocess.DEVNULL,stdout=out,stderr=err,shell=False,close_fds=True,start_new_session=True)
    receipt={"status":"TASK89_POPEN_RETURNED_PID_DURABLE","pid":int(child.pid),
        "plan_sha256":plan["plan_sha256"],"claim_path":str(CLAIM_PATH),"stdout_path":str(stdout),
        "stderr_path":str(stderr),"created_unix":time.time(),"terminal":False,
        "counter_semantics":"dispatch snapshot only; not a completion claim"}
    write_exclusive(TRAIN_ROOT/"DISPATCH_RETURNED.json",receipt)
    write_exclusive(TRAIN_ROOT/"MONITOR_PLAN.json",{"pid":int(child.pid),"plan_sha256":plan["plan_sha256"],
        "poll_paths":[str(TRAIN_ROOT/"WORKER_BOOT.json"),str(TRAIN_ROOT/"WORKER_EXIT.json"),
                      str(TRAIN_ROOT/"metrics/accounting.jsonl"),str(stdout),str(stderr)],
        "rules":["never retry/resume/redispatch after claim","missing PID is not completion evidence"]})
    return receipt


def worker(plan_path: Path) -> None:
    plan=load_json(plan_path)
    claimed=plan.pop("plan_sha256",None); actual=canonical_sha(plan); plan["plan_sha256"]=claimed
    if claimed!=actual or plan.get("schema")!="task89-m3-low-lr-grpo-one-shot-plan-v1":
        raise Task89Error("Task89 worker plan self-hash/schema mismatch")
    validate_worker_plan(plan)
    if os.environ.get("TASK83_PLAN_SHA256")!=claimed or os.environ.get("TASK89_PLAN_SHA256")!=claimed:
        raise Task89Error("Task89 worker plan/environment binding mismatch")
    if sha_file(Path(__file__).resolve())!=plan["runner_sha256"] or os.environ.get("TASK89_RUNNER_SHA256")!=plan["runner_sha256"]:
        raise Task89Error("Task89 worker source hash mismatch")
    claim=load_json(CLAIM_PATH)
    if claim.get("execution_plan_sha256")!=claimed or claim.get("status")!="TASK89_GRPO_CLAIM_CONSUMED" or claim.get("no_retry_or_resume") is not True:
        raise Task89Error("Task89 worker has no exact consumed one-shot claim")
    if socket.gethostname()!="lh4090-node031" or not TRAIN_ROOT.is_dir():
        raise Task89Error("Task89 worker host or run root invalid")
    try:
        base=load_task88_base()
        base.worker_main("B",plan_path)
    except BaseException as exc:
        path=TRAIN_ROOT/"WORKER_EXIT.json"
        if not path.exists():
            try: write_exclusive(path,{"status":"TASK89_WORKER_EXITED_WITH_EXCEPTION","exception_type":type(exc).__name__,
                "exception":str(exc),"traceback":traceback.format_exc()[-12000:],"terminal":True,"no_retry_or_resume":True})
            except Exception: pass
        raise


def main() -> None:
    ap=argparse.ArgumentParser()
    ap.add_argument("--mode",choices=("inspect","prepare","preflight","materialize-auth","dispatch","worker","cpu-import-probe"),required=True)
    ap.add_argument("--source-commit")
    ap.add_argument("--preclaim-commit")
    ap.add_argument("--auth-sha256")
    ap.add_argument("--auth-commit")
    ap.add_argument("--plan",type=Path)
    args=ap.parse_args()
    if args.mode=="inspect":
        print(json.dumps(verify_static(args.source_commit or "",include_resources=True),sort_keys=True,indent=2))
    elif args.mode=="prepare":
        print(json.dumps(write_plan(args.source_commit or ""),sort_keys=True,indent=2))
    elif args.mode=="preflight":
        print(json.dumps(fresh_preflight(args.source_commit or ""),sort_keys=True,indent=2))
    elif args.mode=="materialize-auth":
        print(json.dumps(materialize_auth(args.source_commit or "",args.preclaim_commit or ""),sort_keys=True,indent=2))
    elif args.mode=="dispatch":
        if not args.auth_sha256 or not args.auth_commit: raise Task89Error("dispatch requires independently verified auth bytes and GitHub commit")
        print(json.dumps(dispatch_once(args.auth_sha256,args.auth_commit),sort_keys=True,indent=2))
    elif args.mode=="worker":
        if args.plan is None or args.plan.resolve(strict=True)!=PLAN_PATH.resolve(strict=True): raise Task89Error("worker requires exact Task89 plan path")
        worker(args.plan)
    elif args.mode=="cpu-import-probe":
        base=load_task88_base()
        os.environ["TASK89_ENTRYPOINT_SHIM_PATH"]=str((RUNTIME/f"{ENTRYPOINT_MODULE}.py").resolve(strict=True))
        os.environ["TASK89_ENTRYPOINT_SHIM_SHA256"]=sha_file(RUNTIME/f"{ENTRYPOINT_MODULE}.py")
        os.environ["TASK89_TRAINER_PATH"]=str(TASK83_TRAINER)
        m=base.load_task83_entrypoint()
        print(json.dumps({"status":"TASK89_PRODUCTION_LOADER_IMPORT_PASS_NO_MODEL","module":m.__name__,
            "trainer_path":m.__file__,"trainer_sha256":sha_file(TASK83_TRAINER),"model_loads":0,
            "forward_calls":0,"generation_requests":0,"optimizer_updates":0},indent=2))


if __name__=="__main__":
    main()
