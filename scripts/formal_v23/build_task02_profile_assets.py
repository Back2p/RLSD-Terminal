#!/usr/bin/env python3
"""Build or verify the frozen, model-free TASK02 four-task GRPO profile inputs.

This script never loads a model, imports torch/vLLM, starts a trainer, or edits
an existing run. Build mode refuses an existing profile root and uses exclusive
file creation. Verify mode is read-only and checks all external and derived
SHA256 values plus the no-run preflight conditions.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path("/mnt/data/ywj/formal_v23_monday_n36_pilot_20260926")
RECOVERY = BASE / "recovery/post_incident_n20_20260927"
N20_ROOT = RECOVERY / "training/seed17_n20_controlled_20260927"
N20_MANIFEST = RECOVERY / "n20_common_survivor_manifest.json"
TRAINING_PARQUET = N20_ROOT / "data/train20_seed17.parquet"
SOURCE_ONLY_PROVENANCE = N20_ROOT / "manifests/train20_seed17_source_only.provenance.jsonl"
RESOLVED_CONFIG = N20_ROOT / "runtime/n20_exec/grpo_n20_report_first_attempt02_resolved_20260927.json"
TRAIN_SCRIPT = N20_ROOT / "runtime/n20_exec/turn_credit_pilot_train.py"
ENV_ADAPTER = N20_ROOT / "runtime/n20_exec/n20_termigen_adapter.py"
PYTHON = Path("/mnt/data/ywj/rlsd_terminal_runtime08/venv/bin/python")
MODEL = Path("/mnt/data/ywj/seta_reproduction_20260826/models/Qwen3-8B")
PROFILE_ROOT = Path("/mnt/data/ywj/formal_v23_weekly_task02_profile_20260928")
RUN = PROFILE_ROOT / "runs/task02_grpo_fullft_4task_seed17_update10001"
N20_SHA256 = "6ee7adfd02f1a1342d1ce14cab406a3dae7491e2ac861c5123b5df1addf19fea"
TRAINING_PARQUET_SHA256 = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"
RESOLVED_CONFIG_SHA256 = "89c6098dc4666688ee87774e15100f86eaf4cc9019f0ca554c81466a2c1576b9"
TRAIN_SCRIPT_SHA256 = "001068f670e98b5428860046adb99c990dee2f235b6ea385730d852074b37915"
BUILD_GENERATOR_SHA256 = "06a859255207b026631c9e3683270d23b075ff683f658b0948c43378e2901496"
EXPECTED_TASK_IDS = [
    "task_000000_86043975",
    "task_000000_1ae11682",
    "task_000000_7a8866ec",
    "task_000000_d4f2a584",
]
EXPECTED_PROMPT_SHA256 = [
    "1c0675c63759ca1e4f9b9c0a506fb211bdb10bad720e4ac1a30498607b1c59fb",
    "0e6c9d5adb00ec1d339edcdc86e166c521956fffb51bc629c9a302bc7fa0a7d1",
    "611e12569c2e8f5a61f38ee288b5cb188acf740bd6aac6885bd9fc1bd62855c9",
    "ac8a6b87a8745b79f870a9712faae0ce52d6a244425f31f7191a1be0e79e87c8",
]
EXPECTED_SIF_SHA256 = [
    "d94c6967a3a704c721099dfb7244462cc2f9ab2ffc6e1a54110e4f098eeca1fe",
    "083d7d4285ecfaa7f17d6ff021a4c7bd184dffbf064ebe6f14fc4cee008bc2ee",
    "bfca6d50bc20ebb7aa0daac8cf1403cc8afe3afcbf6ba352d4d06a87dfddef83",
    "3761c062643a9f133b2826232ed535d5f6f955929808a8543b88c55ce16e521a",
]
MODEL_SHA256 = {
    "config.json": "f7c4eadfbbf522470667b797a3c89be2524832d2d599797248dc304fff447c30",
    "generation_config.json": "2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2",
    "merges.txt": "8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5",
    "model-00001-of-00005.safetensors": "31d6a825ae35f11fb85b195b4c42c146c051e446433125a215336abdf95cbf5f",
    "model-00002-of-00005.safetensors": "5991236cea6fe21f3d43cab0f0e84448734fbbe0789816202989f2ddc9d18282",
    "model-00003-of-00005.safetensors": "c5185c4794be2d8a9784d5753c9922db38df478ce11f9ed0b415b7304d896836",
    "model-00004-of-00005.safetensors": "b5ee7de71fbf17db3d5704e0c8f2bc7d005ca9e1d7ca2aeb19827b0cfcaa917a",
    "model-00005-of-00005.safetensors": "20c2d6366ab85c90786ccdd829cd2b9e7d30ef3b2ebbb998280e7e4014b542ff",
    "model.safetensors.index.json": "f9fdbcb91c23971c13ec5d5f2573d2349e8f61f2f049371ec699281748fdb1bc",
    "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
    "tokenizer_config.json": "d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
    "vocab.json": "ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910",
}
RUNTIME_FILES = {
    "models.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/models.py",
    "fsdp_worker.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/workers/fsdp/fsdp_worker.py",
    "worker.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/workers/worker.py",
    "fsdp_strategy.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/distributed/fsdp_strategy.py",
    "fsdp_utils.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/distributed/fsdp_utils.py",
    "vllm_engine.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/inference_engines/vllm/vllm_engine.py",
    "trainer.py": BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train/skyrl_train/trainer.py",
}
EXPECTED_RUNTIME_SHA256 = {
    "models.py": "9b8d7dceb28813f7cbc1825ded95bc6708c3cada7a3fa471411d8d40f0b202f7",
    "fsdp_worker.py": "5432601e5664c372659737436597b538ba7811f9aafb287d4c8af90b26d57843",
    "worker.py": "5b495710f136d8dfa0dbd7d7727cbd4317158947367d599a513a9fa8e5143477",
    "fsdp_strategy.py": "339cd12de3a8ff09df7f7dc189a2f891d3126eec86af1c95aa21288a06e8c568",
    "fsdp_utils.py": "407d13b497c8efcb257d87489136dba085a9a9fb4585f8e377a452a3b5ede288",
    "vllm_engine.py": "e3fb2679e482120c2fad22e277666c59135312b62b89d3c2df83a413cf86b952",
    "trainer.py": "504a125a078ed99e74c166ee6082be4f4fa4a4aa8379b91ef86f505b80494bdf",
}
SCHEDULE_UPDATE = 10001
MIN_FREE_BYTES = 1_100_000_000_000


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_bytes(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def rollout_seed(seed: int, task_id: str, schedule_update: int, sample_index: int, turn_index: int) -> int:
    material = (
        f"formal-v23-monday-n36-rollout-v1|{int(seed)}|{task_id}|"
        f"{int(schedule_update)}|{int(sample_index)}|{int(turn_index)}"
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") & 0x7FFFFFFF


def write_new(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def versions() -> dict[str, str]:
    packages = ("torch", "transformers", "vllm", "peft", "ray", "flash-attn", "pyarrow", "hydra-core", "omegaconf")
    return {name: importlib.metadata.version(name) for name in packages}


def verify_external_inputs():
    import pyarrow.parquet as pq

    assert platform.python_version() == "3.12.14", platform.python_version()
    assert sha_file(N20_MANIFEST) == N20_SHA256
    assert sha_file(TRAINING_PARQUET) == TRAINING_PARQUET_SHA256
    assert sha_file(RESOLVED_CONFIG) == RESOLVED_CONFIG_SHA256
    assert sha_file(TRAIN_SCRIPT) == TRAIN_SCRIPT_SHA256
    n20 = json.loads(N20_MANIFEST.read_text(encoding="utf-8"))
    assert [x["task_id"] for x in n20["tasks"][:4]] == EXPECTED_TASK_IDS
    table = pq.read_table(TRAINING_PARQUET)
    assert table.num_rows == 20
    rows = table.to_pylist()
    assert [x["extra_info"]["task_id"] for x in rows[:4]] == EXPECTED_TASK_IDS
    provenance_rows = [json.loads(line) for line in SOURCE_ONLY_PROVENANCE.read_text(encoding="utf-8").splitlines() if line.strip()]
    provenance = {row["task_id"]: row for row in provenance_rows}
    assert len(provenance) == 20 and set(provenance) == {x["extra_info"]["task_id"] for x in rows}
    computed_prompt_sha = [sha_bytes(canonical_bytes(x["prompt"])) for x in rows[:4]]
    assert computed_prompt_sha == EXPECTED_PROMPT_SHA256
    for row, digest in zip(rows[:4], computed_prompt_sha):
        evidence = provenance[row["extra_info"]["task_id"]]
        assert evidence["student_prompt_sha256"] == digest
        assert evidence["oracle_guideline_in_prompt"] is False
    assert not any(
        str(x["extra_info"].get("oracle_guideline", "")) in canonical_bytes(x["prompt"]).decode("utf-8")
        for x in rows[:4]
    )
    sif_evidence = []
    for i, row in enumerate(rows[:4]):
        info = row["extra_info"]
        assert int(info["seed"]) == 17
        assert int(info["schedule_update"]) in range(1, 6)
        sif = Path(info["sif_path"])
        assert sif.is_file() and sha_file(sif) == EXPECTED_SIF_SHA256[i] == info["sif_sha256"]
        sif_evidence.append({"path": str(sif), "realpath": str(sif.resolve()), "sha256": sha_file(sif)})
    model_evidence = {}
    assert MODEL.is_dir() and not MODEL.is_symlink()
    for name, expected in MODEL_SHA256.items():
        path = MODEL / name
        assert path.is_file() and sha_file(path) == expected, name
        model_evidence[name] = {"sha256": expected, "bytes": path.stat().st_size}
    runtime_evidence = {}
    for name, path in RUNTIME_FILES.items():
        assert path.is_file() and sha_file(path) == EXPECTED_RUNTIME_SHA256[name], name
        runtime_evidence[name] = {"path": str(path), "sha256": EXPECTED_RUNTIME_SHA256[name]}
    config = json.loads(RESOLVED_CONFIG.read_text(encoding="utf-8"))
    assert config["trainer"]["policy"]["model"]["path"] == str(MODEL)
    assert config["trainer"]["seed"] == config["turn_credit"]["seed"] == 17
    assert config["trainer"]["resume_mode"] == "none" and config["trainer"]["resume_path"] is None
    assert config["trainer"]["train_batch_size"] == 4
    assert config["trainer"]["policy_mini_batch_size"] == 4
    assert config["trainer"]["micro_train_batch_size_per_gpu"] == 1
    assert config["trainer"]["update_epochs_per_batch"] == config["trainer"]["epochs"] == 1
    assert config["trainer"]["policy"]["sequence_parallel_size"] == 2
    assert config["generator"]["inference_engine_tensor_parallel_size"] == 4
    assert config["generator"]["max_turns"] == 8
    assert config["generator"]["n_samples_per_prompt"] == 4
    assert config["generator"]["max_input_length"] == 36608
    assert config["generator"]["sampling_params"]["max_generate_length"] == 4096
    assert config["trainer"]["policy"]["fsdp_config"]["cpu_offload"] is True
    assert config["trainer"]["policy"]["fsdp_config"]["reshard_after_forward"] is True
    assert config["trainer"]["policy"]["gradient_checkpointing"] is True
    assert config["trainer"]["gradient_checkpointing"] is True
    assert config["trainer"]["terminal_rlsd"]["enabled"] is False
    assert config["trainer"]["turn_credit"]["condition"] == config["turn_credit"]["condition"] == "grpo"
    assert config["data"]["val_data"] == []
    historical = {
        rollout_seed(17, task_id, update, sample, turn)
        for task_id in EXPECTED_TASK_IDS
        for update in range(1, 6)
        for sample in range(4)
        for turn in range(8)
    }
    profile_seeds = [
        rollout_seed(17, task_id, SCHEDULE_UPDATE, sample, turn)
        for task_id in EXPECTED_TASK_IDS
        for sample in range(4)
        for turn in range(8)
    ]
    assert len(profile_seeds) == 128 and len(set(profile_seeds)) == 128
    assert not (set(profile_seeds) & historical), "profile rollout seed collision with historical schedule"
    disk = shutil.disk_usage("/mnt/data/ywj")
    assert disk.free >= MIN_FREE_BYTES, f"free disk below guard: {disk.free}"
    gpu = subprocess.run(
        ["nvidia-smi", "--query-gpu=index,name,memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True,
    ).stdout.strip().splitlines()
    assert len(gpu) == 8, f"expected eight GPUs, observed {len(gpu)}"
    gpu_rows = []
    for line in gpu:
        fields = [x.strip() for x in line.split(",")]
        assert len(fields) == 4
        assert fields[1] == "NVIDIA GeForce RTX 4090"
        assert int(fields[2].split()[0]) == 0, f"GPU not idle: {line}"
        gpu_rows.append(line)
    return {
        "n20_manifest_sha256": N20_SHA256,
        "training_parquet_sha256": TRAINING_PARQUET_SHA256,
        "source_only_provenance_sha256": sha_file(SOURCE_ONLY_PROVENANCE),
        "resolved_config_sha256": RESOLVED_CONFIG_SHA256,
        "source_script_sha256": TRAIN_SCRIPT_SHA256,
        "task_ids": EXPECTED_TASK_IDS,
        "prompt_sha256": EXPECTED_PROMPT_SHA256,
        "sif": sif_evidence,
        "model": {"path": str(MODEL), "files": model_evidence},
        "effective_skyrl_runtime": runtime_evidence,
        "runtime_python": str(PYTHON),
        "python_version": platform.python_version(),
        "packages": versions(),
        "profile_schedule_update": SCHEDULE_UPDATE,
        "profile_rollout_seed_count": len(profile_seeds),
        "profile_rollout_seed_sha256": sha_bytes(canonical_bytes(profile_seeds)),
        "historical_seed_collision_count": 0,
        "free_disk_bytes": disk.free,
        "gpu_snapshot": gpu_rows,
    }, rows, table.schema, config, profile_seeds


def make_launcher() -> bytes:
    rowalign = BASE / "execution_20260926_982f06d/row_alignment_recovery_143_v1/skyrl-train"
    repo_scripts = BASE / "execution_20260926_982f06d/repo/scripts"
    runtime_overlay = RECOVERY / "runtime_overlay_main9bf2198/scripts"
    qualification_src = RECOVERY / "model_free_runtime_qualification_attempt2/repo/src"
    terminal_overlay = N20_ROOT / "runtime/n20_exec/terminal_rlsd_diag_overlay_20260928_v1"
    upstream_skyrl = Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-train")
    upstream_gym = Path("/mnt/data/ywj/rlsd_terminal_runtime08/tmp/skyrl-upstream/skyrl-gym")
    py_path = ":".join(map(str, [PROFILE_ROOT / "runtime", terminal_overlay, rowalign, repo_scripts,
                                    runtime_overlay, qualification_src, upstream_skyrl, upstream_gym]))
    script = PROFILE_ROOT / "runtime/turn_credit_pilot_train.py"
    config = PROFILE_ROOT / "configs/grpo_task02_resolved.json"
    return f'''#!/usr/bin/env bash
set -uo pipefail
ROOT="{PROFILE_ROOT}"
RUN_DIR="{RUN}"
STATUS_DIR="$ROOT/status"
PYTHON="{PYTHON}"
SCRIPT="{script}"
CONFIG="{config}"
export PYTHONPATH="{py_path}"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export PYTHONUNBUFFERED=1
cd "$ROOT"
printf '%s\\n' "$(date -Is)" > "$STATUS_DIR/start_time"
printf '%s\\n' "$BASHPID" > "$STATUS_DIR/launcher_pid"
nvidia-smi --query-gpu=index,timestamp,memory.used,utilization.gpu,power.draw --format=csv,noheader,nounits -l 5 > "$RUN_DIR/gpu_telemetry.csv" 2> "$RUN_DIR/gpu_telemetry.stderr" &
GPU_SAMPLER_PID=$!
set +e
"$PYTHON" "$SCRIPT" --resolved-config "$CONFIG" > "$RUN_DIR/runner.log" 2>&1
RUN_RC=$?
set -e
kill "$GPU_SAMPLER_PID" 2>/dev/null || true
wait "$GPU_SAMPLER_PID" 2>/dev/null || true
printf '%s\\n' "$RUN_RC" > "$STATUS_DIR/exit_code.tmp"
mv "$STATUS_DIR/exit_code.tmp" "$STATUS_DIR/exit_code"
printf '%s\\n' "$(date -Is)" > "$STATUS_DIR/end_time"
exit "$RUN_RC"
'''.encode("utf-8")


def build() -> None:
    import pyarrow as pa
    import pyarrow.parquet as pq

    assert not PROFILE_ROOT.exists(), f"refusing pre-existing profile root: {PROFILE_ROOT}"
    evidence, rows, schema, config, seeds = verify_external_inputs()
    root = PROFILE_ROOT
    root.mkdir(parents=True, exist_ok=False)
    for rel in [
        "configs", "data", "manifests", "runtime", "runner", "status",
        "runs", "runtime/relay_logs", "runs/task02_grpo_fullft_4task_seed17_update10001",
        "runs/task02_grpo_fullft_4task_seed17_update10001/checkpoints",
        "runs/task02_grpo_fullft_4task_seed17_update10001/exports",
        "runs/task02_grpo_fullft_4task_seed17_update10001/metrics",
    ]:
        (root / rel).mkdir(parents=True, exist_ok=True)
    profile_rows = copy.deepcopy(rows[:4])
    for row in profile_rows:
        row["extra_info"]["schedule_update"] = SCHEDULE_UPDATE
        assert int(row["extra_info"]["seed"]) == 17
        rebound = 0
        new_binds = []
        for spec in row["extra_info"]["instance_binds"]:
            parts = spec.split(":")
            if len(parts) >= 3 and parts[1] == "/root/formal-v23-logs":
                parts[0] = str(PROFILE_ROOT / "runtime/relay_logs")
                rebound += 1
            new_binds.append(":".join(parts))
        assert rebound == 1, f"expected exactly one relay-log bind, got {rebound}"
        row["extra_info"]["instance_binds"] = new_binds
    data_path = root / "data/train4_seed17_profile_schedule10001.parquet"
    table = pa.Table.from_pylist(profile_rows, schema=schema)
    assert table.num_rows == 4 and table.schema == schema
    pq.write_table(table, data_path, compression="snappy")
    with data_path.open("rb") as stream:
        os.fsync(stream.fileno())
    reread = pq.read_table(data_path).to_pylist()
    assert [x["extra_info"]["task_id"] for x in reread] == EXPECTED_TASK_IDS
    assert [canonical_bytes(x["prompt"]) for x in reread] == [canonical_bytes(x["prompt"]) for x in rows[:4]]
    assert all(
        any(
            spec.startswith(str(PROFILE_ROOT / "runtime/relay_logs") + ":/root/formal-v23-logs:rw")
            for spec in x["extra_info"]["instance_binds"]
        )
        for x in reread
    )
    assert all(x["extra_info"]["schedule_update"] == SCHEDULE_UPDATE for x in reread)
    cfg = copy.deepcopy(config)
    cfg["data"]["train_data"] = [str(data_path)]
    cfg["data"]["val_data"] = []
    tr = cfg["trainer"]
    tr["ckpt_path"] = str(RUN / "checkpoints")
    tr["export_path"] = str(RUN / "exports")
    tr["project_name"] = "formal_v23_weekly_task02_timing_profile"
    tr["run_name"] = "task02_grpo_fullft_4task_seed17_update10001"
    tr["resume_mode"] = "none"
    tr["resume_path"] = None
    tr["eval_before_train"] = False
    tr["eval_interval"] = -1
    tr["turn_credit"]["condition"] = "grpo"
    tr["turn_credit"]["accounting_path"] = str(RUN / "metrics/accounting.jsonl")
    tr["turn_credit"]["provenance_path"] = str(RUN / "metrics/provenance.jsonl")
    tr["turn_credit"]["save_final_export"] = True
    tr["terminal_rlsd"]["enabled"] = False
    tr["terminal_rlsd"]["evidence_dir"] = str(RUN / "metrics/terminal_rlsd_evidence")
    config_path = root / "configs/grpo_task02_resolved.json"
    config_bytes = (json.dumps(cfg, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    write_new(config_path, config_bytes)
    write_new(root / "runtime/turn_credit_pilot_train.py", TRAIN_SCRIPT.read_bytes())
    write_new(root / "runtime/n20_termigen_adapter.py", ENV_ADAPTER.read_bytes())
    launcher = make_launcher()
    write_new(root / "runner/launch.sh", launcher)
    os.chmod(root / "runner/launch.sh", 0o750)
    launcher_hash = sha_file(root / "runner/launch.sh")
    seed_map_bytes = (json.dumps({"schedule_update": SCHEDULE_UPDATE, "seed": 17, "seeds": seeds}, indent=2) + "\n").encode("utf-8")
    seed_map_path = root / "manifests/profile_rollout_seeds.json"
    write_new(seed_map_path, seed_map_bytes)
    profile_manifest = {
        "schema_version": "formal_v23_weekly_task02_profile_manifest_v1",
        "status": "STAGED_PENDING_GITHUB_PREMODEL_SEAL",
        "experiment_id": "FORMAL_V23_WEEKLY_TASK02_GRPO_FULLFT_4TASK_PROFILE_20260928",
        "purpose": "single-run timing/capacity profile; not efficacy evidence",
        "authoritative_main_at_design": "66490f7bff676de7d60d2aa53956a2865a73ba30",
        "input_evidence": evidence,
        "selection": {
            "rule": "first four rows of the frozen N20 task order; no reward-dependent selection",
            "task_ids": EXPECTED_TASK_IDS,
            "source_prompt_sha256": EXPECTED_PROMPT_SHA256,
            "source_sif_sha256": EXPECTED_SIF_SHA256,
            "source_tree_sha256": "frozen metadata cross-check only; not recomputed in this profile",
        },
        "derived_artifacts": {
            "training_parquet": {"path": str(data_path), "bytes": data_path.stat().st_size, "sha256": sha_file(data_path)},
            "resolved_config": {"path": str(config_path), "bytes": config_path.stat().st_size, "sha256": sha_file(config_path)},
            "training_script": {"path": str(root / "runtime/turn_credit_pilot_train.py"), "sha256": sha_file(root / "runtime/turn_credit_pilot_train.py")},
            "environment_adapter": {"path": str(root / "runtime/n20_termigen_adapter.py"), "sha256": sha_file(root / "runtime/n20_termigen_adapter.py")},
            "launcher": {"path": str(root / "runner/launch.sh"), "sha256": launcher_hash},
            "rollout_seed_map": {"path": str(seed_map_path), "bytes": len(seed_map_bytes), "sha256": sha_file(seed_map_path)},
            "builder_script_sha256": sha_file(Path(__file__).resolve()),
        },
        "frozen_regime": {
            "method": "GRPO", "model": str(MODEL), "trainer_seed": 17,
            "rollout_schedule_update_namespace": SCHEDULE_UPDATE,
            "rollout_seed_formula": "formal-v23-monday-n36-rollout-v1|seed|task_id|schedule_update|sample_index|turn_index; SHA256 first 8 bytes big-endian masked to 31 bits",
            "rollout_seed_namespace_collision_count_vs_historical_updates_1_to_5": 0,
            "relay_logs_path": str(root / "runtime/relay_logs"),
            "relay_logs_bind_isolated_from_historical_n20": True,
            "tasks": 4, "samples_per_task": 4, "fresh_trajectory_target": 16,
            "horizon": 8, "max_generation_tokens_per_turn": 4096,
            "max_input_tokens": 36608, "temperature": 0.7, "top_p": 0.95,
            "policy_lr": 1e-6, "policy_sequence_parallel_size": 2,
            "vllm_tensor_parallel_size": 4, "data_parallel_size": 2,
            "train_batch_size": 4, "policy_minibatch_size": 4,
            "microbatch_per_gpu": 1, "update_epochs_per_batch": 1,
            "expected_optimizer_updates": 1,
            "actual_optimizer_updates": "pending run; require explicit successful optimizer.step accounting",
            "teacher_forwards": 0, "critic_calls": 0, "endpoint_evaluation": 0,
            "resume_mode": "none", "lora": "NO_GO_NATIVE_PATH",
        },
        "status_counters_before_model_call": {
            "model_calls": 0, "target_model_reward_rollouts": 0,
            "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0,
            "blind_evaluation_trajectories": 0, "formal_evaluation_trajectories": 0,
        },
        "preflight_gates": {
            "profile_root_absent_before_build": True,
            "exact_task_order_and_prompt_hashes": True,
            "all_four_sif_hashes_match": True,
            "qwen3_8b_file_hashes_match": True,
            "effective_runtime_file_hashes_match": True,
            "unique_profile_rollout_seed_namespace": True,
            "eight_gpus_idle_at_build": True,
            "disk_free_over_1_1tb_guard": True,
            "model_free": True,
        },
        "next_gate": "GitHub commit and reverse-fetch verification, then run --verify-only; only then may the single 16-rollout/1-update GRPO profile launch.",
    }
    write_new(root / "manifests/task02_profile_manifest.json", (json.dumps(profile_manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps({"status": profile_manifest["status"], "root": str(root), "artifacts": profile_manifest["derived_artifacts"], "manifest": str(root / "manifests/task02_profile_manifest.json")}, indent=2))


def verify_only() -> None:
    evidence, _, _, _, _ = verify_external_inputs()
    manifest_path = PROFILE_ROOT / "manifests/task02_profile_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["status"] == "STAGED_PENDING_GITHUB_PREMODEL_SEAL"
    assert manifest["authoritative_main_at_design"] == "66490f7bff676de7d60d2aa53956a2865a73ba30"
    assert manifest["derived_artifacts"]["builder_script_sha256"] == BUILD_GENERATOR_SHA256
    # Disk free bytes and instantaneous GPU utilization are snapshots, not
    # immutable identities. Compare all stable input hashes/runtime versions;
    # independently recheck the current disk guard and 8 idle GPU allocations.
    volatile = {"free_disk_bytes", "gpu_snapshot"}
    stored_stable = {k: v for k, v in manifest["input_evidence"].items() if k not in volatile}
    current_stable = {k: v for k, v in evidence.items() if k not in volatile}
    assert stored_stable == current_stable
    for name, entry in manifest["derived_artifacts"].items():
        if name == "builder_script_sha256":
            assert isinstance(entry, str) and len(entry) == 64
            continue
        assert isinstance(entry, dict), f"invalid artifact record for {name}"
        path_text = entry.get("path")
        if not path_text:
            continue
        path = Path(path_text)
        assert path.is_file() and sha_file(path) == entry["sha256"], str(path)
        if "bytes" in entry:
            assert path.stat().st_size == entry["bytes"]
    run = RUN
    assert not (PROFILE_ROOT / "status/exit_code").exists()
    assert not (run / "runner.log").exists()
    assert not any((run / "checkpoints").rglob("*")) if (run / "checkpoints").exists() else True
    assert not any((run / "exports").rglob("*")) if (run / "exports").exists() else True
    disk = shutil.disk_usage("/mnt/data/ywj")
    assert disk.free >= MIN_FREE_BYTES
    print(json.dumps({"status": "TASK02_MODEL_FREE_PRELAUNCH_PREFLIGHT_PASS", "root": str(PROFILE_ROOT), "build_free_disk_bytes": manifest["input_evidence"]["free_disk_bytes"], "current_free_disk_bytes": disk.free, "build_gpu_snapshot": manifest["input_evidence"]["gpu_snapshot"], "current_gpu_snapshot": evidence["gpu_snapshot"], "model_calls": 0, "target_model_reward_rollouts": 0, "optimizer_updates": 0, "critic_calls": 0, "teacher_forwards": 0}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--build", action="store_true")
    group.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.build:
        build()
    else:
        verify_only()


if __name__ == "__main__":
    main()
