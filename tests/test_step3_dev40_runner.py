from __future__ import annotations

import importlib.util
import hashlib
import copy
import json
import os
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("step3_dev40_runner", ROOT / "scripts/step3_dev40_runner.py")
assert SPEC is not None and SPEC.loader is not None
RUNNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RUNNER)
CONFIG = json.loads((ROOT / "configs/step3_dev40_r3_20261026.json").read_text(encoding="utf-8"))
R4_CONFIG = json.loads((ROOT / "configs/step3_dev40_r4_20261026.json").read_text(encoding="utf-8"))
Q4_EVIDENCE = Path("/Users/yaowenjia/Documents/读研/实习/RLSD-Terminal-step3-autonomous-q4-20261026/handoff/step3_gpu_runtime_qual_q4_20261026/evidence/run")
Q4_SERVER_ROOT = Path(RUNNER.Q4_RUNTIME_QUALIFICATION["run_root"])
R2_CONFIG = json.loads((ROOT / "configs/step3_dev40_r2_20261026.json").read_text(encoding="utf-8"))
LEGACY_CONFIG = json.loads((ROOT / "configs/step3_dev40_v1.json").read_text(encoding="utf-8"))
TRAIN_PARQUET_SHA = "bc060010aeefc86fb64609bcfaf927e63bffa7558fb3ce7dd6f6c5fb908161ff"


def binding_stack(temp: Path, *, missing_harness_digest: bool = False) -> dict[str, object]:
    parquet = temp / "train20_seed17.parquet"
    parquet.write_bytes(b"pinned-parquet-fixture")
    harness_attrs: dict[str, object] = {"N20_TRAIN_PARQUET": parquet}
    if not missing_harness_digest:
        harness_attrs["EXPECTED_TRAIN_PARQUET_SHA256"] = TRAIN_PARQUET_SHA
    harness = types.SimpleNamespace(**harness_attrs)
    core = types.SimpleNamespace()
    for name in RUNNER.CORE_REQUIRED_EXISTING_ATTRS:
        setattr(core, name, None)
    core.TRAIN_PARQUET = parquet
    core.EXPECTED_PARQUET_SHA256 = TRAIN_PARQUET_SHA
    core.__file__ = str(ROOT / "scripts/step3_dev40_runner.py")

    def run_base(manifest: object, entries: object, rows: object, preflight: object) -> None:
        recorded = json.loads(Path(core.PREFLIGHT_PATH).read_text(encoding="utf-8"))
        ignored = {"free_bytes", "evaluator_script_sha256"}
        recorded_static = {key: value for key, value in recorded.items() if key not in ignored}
        current_static = {key: value for key, value in preflight.items() if key not in ignored}
        if recorded_static != current_static:
            raise RuntimeError("N20 preflight record does not match current frozen task/environment identities")
        if int(recorded.get("free_bytes", 0)) < core.DISK_GUARD_BYTES or int(preflight.get("free_bytes", 0)) < core.DISK_GUARD_BYTES:
            raise RuntimeError("N20 preflight or current disk space is below the frozen guard")
        if core.RUN_DIR.exists():
            raise RuntimeError("N20 endpoint run directory already exists")
        __import__("transformers")

    core.run_base = run_base
    core.EXPECTED_MANIFEST_SHA256 = "c" * 64
    return {
        "core": core,
        "harness": harness,
        "runtime": {"python_version": "3.12.14"},
        "model": {
            "file_inventory_sha256": "1" * 64,
            "export_manifest_sha256": "2" * 64,
            "config_sha256": "3" * 64,
        },
        "execution_manifest": {"entries": []},
        "split": {"heldout_eval_task_ids": []},
        "rows": {},
        "environments": {"checked_sifs": 0, "checked_source_trees": 0},
        "entries": [],
        "tokenizer": {"status": "fixture-only"},
    }


def valid_entries() -> list[dict[str, object]]:
    rows = []
    for task_index in range(10):
        task = f"task_{task_index:06d}_example"
        for seed, slot in ((311, 0), (311, 1), (313, 0), (313, 1)):
            order = len(rows)
            rows.append({"order": order, "task_id": task, "seed": seed, "slot": slot})
    return rows


def gpu_snapshot_for_config(config: dict[str, object], *, corrupt_index: int | None = None) -> dict[str, object]:
    resources = config["resources"]
    indices = resources["gpu_indices"]
    uuids = resources["gpu_uuids"]
    authorized = dict(zip(indices, uuids, strict=True))
    devices = {
        str(index): {
            "index": index,
            "name": "NVIDIA GeForce RTX 4090 CPU fixture",
            "uuid": ("GPU-CPU-FIXTURE-MISMATCH" if index == corrupt_index else authorized.get(index, f"GPU-CPU-FIXTURE-{index}")),
            "memory_used_mib": 0,
            "utilization_percent": 0,
        }
        for index in range(8)
    }
    selected = [devices[str(index)] for index in indices]
    return {"all_host_devices": devices, "selected_devices": selected, "selected_compute_processes": []}


def canonical_trajectory(slot: int, *, reward: int = 1) -> dict[str, object]:
    return {
        "condition": RUNNER.COMPLETED_TRAJECTORY_CONDITION,
        "task_id": f"task_{slot:06d}_example",
        "eval_seed": 311,
        "eval_slot": slot % 2,
        "reward": reward,
        "turn_count": 1,
        "turns": [{"turn_index": 0}],
        "termination_cause": "environment_done",
    }


def q4_evidence_source(name: str) -> Path:
    local = Q4_EVIDENCE / name
    if local.is_file():
        return local
    if name == "GPU_RUNTIME_QUAL_CLAIM.json":
        return Q4_SERVER_ROOT / "status" / name
    return Q4_SERVER_ROOT / name


class Step3Dev40ContractTests(unittest.TestCase):
    def test_r3_uses_only_its_new_run_and_authorization_identity(self) -> None:
        RUNNER.validate_config(CONFIG)
        self.assertEqual(CONFIG["run_id"], "task117-v12-step3-dev40-r3-20261026")
        self.assertEqual(CONFIG["run_root"], "/mnt/data/ywj/task117_v12_step3_dev40_r3_20261026")

    def test_r4_uses_issue34_identity_without_changing_frozen_protocol(self) -> None:
        RUNNER.validate_config(R4_CONFIG)
        self.assertEqual(R4_CONFIG["run_id"], "task117-v12-step3-dev40-r4-20261026")
        self.assertEqual(R4_CONFIG["run_root"], "/mnt/data/ywj/task117_v12_step3_dev40_r4_20261026")
        self.assertEqual(R4_CONFIG["authorization"]["issue_comment_id"], 6405141597)
        for key in ("evaluation", "model", "task86", "resources"):
            self.assertEqual(R4_CONFIG[key], CONFIG[key])
        self.assertEqual(R4_CONFIG["execution"]["branch"], "codex/step3-autonomous-dev40-r4-20261026")

    def test_r4_runtime_qualification_binds_real_q4_claim_receipt_and_workers(self) -> None:
        proof = (
            RUNNER._verify_gpu_runtime_qualification(R4_CONFIG, evidence_dir=Q4_EVIDENCE)
            if Q4_EVIDENCE.is_dir()
            else RUNNER._verify_gpu_runtime_qualification(R4_CONFIG)
        )
        self.assertEqual(proof["status"], "GPU_RUNTIME_QUAL_PASS")
        self.assertEqual(proof["run_id"], "task117-step3-gpu-runtime-qual-r4-20261026")
        self.assertEqual(proof["worker_mapping"], "VERIFIED_TP0_TO_TP3_WITH_NVML_PID_CROSSCHECK")
        binding = RUNNER._resolve_vllm_device_visibility(
            R4_CONFIG, gpu_snapshot_for_config(R4_CONFIG), runtime_qualification=proof
        )
        self.assertEqual(binding["cuda_runtime_uuid_mapping"], "VERIFIED_BY_Q4_GPU_RUNTIME_QUALIFICATION")
        self.assertEqual(binding["vllm_worker_uuid_mapping"], "VERIFIED_BY_Q4_GPU_RUNTIME_QUALIFICATION")

    def test_r4_runtime_qualification_rejects_changed_or_misbound_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            evidence_dir = Path(temp)
            for name in ("GPU_RUNTIME_QUAL_CLAIM.json", "MODEL_ENGINE_STARTUP_RECEIPT.json", "GPU_UUID_WORKER_MAP.json"):
                (evidence_dir / name).write_bytes(q4_evidence_source(name).read_bytes())
            receipt_path = evidence_dir / "MODEL_ENGINE_STARTUP_RECEIPT.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["effective_engine_config"]["enforce_eager"] = False
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaisesRegex(RUNNER.EvalGateError, "Q4 receipt artifact is missing, indirect, or has a frozen SHA256 mismatch"):
                RUNNER._verify_gpu_runtime_qualification(R4_CONFIG, evidence_dir=evidence_dir)

        wrong_binding = json.loads(json.dumps(R4_CONFIG))
        wrong_binding["gpu_runtime_qualification"]["worker_map_sha256"] = "0" * 64
        with self.assertRaisesRegex(RUNNER.EvalGateError, "runtime qualification identity and evidence hashes"):
            RUNNER.validate_config(wrong_binding)
        self.assertEqual(CONFIG["authorization"]["issue_comment_id"], 6401195373)
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(R2_CONFIG)
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(LEGACY_CONFIG)

    def test_config_freezes_step3_dtype_gpu_and_budget(self) -> None:
        RUNNER.validate_config(CONFIG)
        self.assertEqual(CONFIG["model"]["runtime_dtype"], "bfloat16")
        self.assertEqual(CONFIG["evaluation"]["tensor_parallel_size"], 4)
        self.assertEqual(CONFIG["evaluation"]["slot_count"], 40)

    def test_exact_40_slot_order_passes(self) -> None:
        RUNNER.validate_slot_grid(valid_entries())

    def test_missing_duplicate_or_reordered_slot_rejected(self) -> None:
        rows = valid_entries()
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(rows[:-1])
        duplicate = valid_entries()
        duplicate[-1] = dict(duplicate[-2])
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(duplicate)
        reordered = valid_entries()
        reordered[0], reordered[1] = reordered[1], reordered[0]
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_slot_grid(reordered)

    def test_old_model_path_and_wrong_runtime_rejected(self) -> None:
        wrong_path = json.loads(json.dumps(CONFIG))
        wrong_path["model"]["path"] = "/mnt/data/ywj/old_m3"
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_path)
        wrong_dtype = json.loads(json.dumps(CONFIG))
        wrong_dtype["model"]["runtime_dtype"] = "float32"
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_dtype)
        wrong_tp = json.loads(json.dumps(CONFIG))
        wrong_tp["evaluation"]["tensor_parallel_size"] = 8
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_tp)

    def test_wrong_model_and_manifest_digests_are_rejected(self) -> None:
        wrong_model_hash = json.loads(json.dumps(CONFIG))
        wrong_model_hash["model"]["weights_sha256"] = "0" * 64
        with self.assertRaisesRegex(RUNNER.EvalGateError, "model path is not the frozen Step3 export"):
            RUNNER.validate_config(wrong_model_hash)
        wrong_manifest_hash = json.loads(json.dumps(CONFIG))
        wrong_manifest_hash["task86"]["paired_manifest_sha256"] = "0" * 64
        with self.assertRaisesRegex(RUNNER.EvalGateError, "Task86 harness/core/data/environment identity"):
            RUNNER.validate_config(wrong_manifest_hash)

    def test_protocol_change_rejected(self) -> None:
        wrong_sampling = json.loads(json.dumps(CONFIG))
        wrong_sampling["evaluation"]["sampling"]["temperature"] = 0.1
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_sampling)
        wrong_core = json.loads(json.dumps(CONFIG))
        wrong_core["task86"]["evaluator_core_sha256"] = "0" * 64
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(wrong_core)
        weak_disk = json.loads(json.dumps(CONFIG))
        weak_disk["resources"]["disk_guard_bytes"] = 1
        with self.assertRaises(RUNNER.EvalGateError):
            RUNNER.validate_config(weak_disk)

    def test_output_cannot_overlap_model_and_fresh_root_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cfg = json.loads(json.dumps(CONFIG))
            cfg["run_root"] = str(Path(temp) / "run")
            model = Path(temp) / "run" / "model"
            model.mkdir(parents=True)
            cfg["model"]["path"] = str(model)
            with self.assertRaises(RUNNER.EvalGateError):
                RUNNER.validate_isolation(cfg)

    def test_claim_creation_is_exclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "claim.json"
            RUNNER._write_new_json(path, {"status": "claimed"})
            with self.assertRaises(FileExistsError):
                RUNNER._write_new_json(path, {"status": "claimed-again"})

    def test_model_tree_digest_matches_pinned_core_algorithm(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "b.bin").write_bytes(b"second")
            (root / "a.json").write_bytes(b"first")
            rows, actual = RUNNER._hash_model_tree_once(root, progress=False)
            expected = hashlib.sha256()
            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                relative = path.relative_to(root).as_posix().encode("utf-8")
                payload = path.read_bytes()
                expected.update(len(relative).to_bytes(8, "big"))
                expected.update(relative)
                expected.update(len(payload).to_bytes(8, "big"))
                expected.update(payload)
            self.assertEqual(actual, expected.hexdigest())
            self.assertEqual([row["path"] for row in rows], ["a.json", "b.bin"])

    def test_core_binding_uses_task86_harness_parquet_source_without_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            core = stack["core"]
            self.assertFalse(hasattr(core, "EXPECTED_TRAIN_PARQUET_SHA256"))
            before_value = core.EXPECTED_PARQUET_SHA256
            before_env = os.environ.get("CUDA_VISIBLE_DEVICES")
            plan = RUNNER._build_core_binding_plan(
                config, stack, manifest_sha="4" * 64, runner_sha="5" * 64,
                gpu_snapshot=gpu_snapshot_for_config(config),
            )
            self.assertEqual(plan["parquet_binding"]["sha256"], TRAIN_PARQUET_SHA)
            self.assertEqual(plan["parquet_binding"]["source"], "pinned Task86 harness EXPECTED_TRAIN_PARQUET_SHA256")
            self.assertEqual(plan["environment"]["CUDA_VISIBLE_DEVICES"], "0,1,2,3")
            self.assertEqual(plan["gpu_device_binding"]["cuda_runtime_uuid_mapping"], "NOT_VERIFIED_CPU_ONLY")
            self.assertEqual(core.EXPECTED_PARQUET_SHA256, before_value)
            self.assertEqual(os.environ.get("CUDA_VISIBLE_DEVICES"), before_env)
            self.assertFalse((tmp / "output").exists())

    def test_cpu_check_uses_ephemeral_root_and_leaves_consumed_root_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            consumed_root = tmp / "old-consumed-root"
            claim = consumed_root / "status" / "DEV40_CLAIM.json"
            claim.parent.mkdir(parents=True)
            claim.write_text('{"status":"DEV40_CLAIM_CONSUMED_ONE_SHOT"}\n', encoding="utf-8")
            original_claim = claim.read_bytes()
            model_path = tmp / "model"
            model_path.mkdir()
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(consumed_root)
            config["model"]["path"] = str(model_path)
            stack = binding_stack(tmp)
            stdout = io.StringIO()
            with (
                mock.patch.object(RUNNER, "_git_identity", return_value={"commit": "x", "branch": "y", "clean": "true"}),
                mock.patch.object(RUNNER, "_cpu_contract", return_value=stack),
                mock.patch.object(RUNNER, "_check_no_cuda_initialized"),
                mock.patch("sys.stdout", stdout),
            ):
                result = RUNNER._cpu_check(Path("unused-config"), config, "a" * 64, "a" * 64, "x")
            payload = json.loads(stdout.getvalue())
            self.assertEqual(result, 0)
            self.assertTrue(payload["scratch_root_removed"])
            self.assertFalse(payload["old_claim_or_output_touched"])
            self.assertTrue(payload["claim_created"] is False)
            self.assertEqual(claim.read_bytes(), original_claim)

    def test_missing_core_parquet_source_fails_before_output_or_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            model_path = tmp / "model"
            model_path.mkdir()
            config["model"]["path"] = str(model_path)
            stack = binding_stack(tmp, missing_harness_digest=True)
            resources = {
                "ram_available_bytes": 512 * RUNNER.GIB,
                "disk_available_bytes": 600 * RUNNER.GIB,
                "gpu": gpu_snapshot_for_config(config),
            }

            def check_cpu_contract(*_args: object, **_kwargs: object) -> dict[str, object]:
                self.assertEqual(os.environ.get("CUDA_VISIBLE_DEVICES"), "0,1,2,3")
                return stack

            with (
                mock.patch.object(RUNNER, "_git_identity", return_value={"commit": "x", "branch": "y", "clean": "true"}),
                mock.patch.object(RUNNER, "_resource_snapshot", return_value=resources),
                mock.patch.object(RUNNER, "_cpu_contract", side_effect=check_cpu_contract),
                mock.patch.object(RUNNER, "_check_no_cuda_initialized"),
            ):
                with self.assertRaisesRegex(RUNNER.EvalGateError, "Parquet binding is incomplete"):
                    RUNNER._run_once(Path(temp) / "config.json", config, "a" * 64, "a" * 64, "x")
            self.assertFalse((tmp / "output").exists())
            self.assertFalse((tmp / "output" / "status" / "DEV40_CLAIM.json").exists())

    def test_r2_saved_preflight_reconstruction_has_only_gpu_map_key_type_diffs(self) -> None:
        evidence = ROOT / "handoff/step3_dev40_preflight_rca_20261026/evidence/R2_PREFLIGHT.json"
        persisted = json.loads(evidence.read_text(encoding="utf-8"))
        reconstructed = copy.deepcopy(persisted)
        device_map = reconstructed["resources"]["gpu"]["all_host_devices"]
        reconstructed["resources"]["gpu"]["all_host_devices"] = {int(key): value for key, value in device_map.items()}
        diffs = RUNNER._strict_json_diff(reconstructed, persisted)
        self.assertEqual(len(diffs), 16)
        self.assertEqual({row["path"] for row in diffs}, {"$.resources.gpu.all_host_devices"})
        self.assertEqual(sum(row["kind"] == "missing_key" for row in diffs), 8)
        self.assertEqual(sum(row["kind"] == "unexpected_key" for row in diffs), 8)
        for key, value in reconstructed["resources"]["gpu"]["all_host_devices"].items():
            self.assertEqual(RUNNER._strict_json_diff(value, persisted["resources"]["gpu"]["all_host_devices"][str(key)]), [])
        rebuilt_bytes = RUNNER._json_bytes(reconstructed)
        self.assertEqual(hashlib.sha256(rebuilt_bytes).hexdigest(), "2c81e804bb2bf49c4c444ea0160a8a7baf5095d44ec0ca56172d4b7576cdc5da")

    def test_json_normalization_rejects_non_string_nested_object_keys(self) -> None:
        with self.assertRaisesRegex(RUNNER.EvalGateError, r"non-string.*resources.gpu.all_host_devices"):
            RUNNER._json_normalized({"resources": {"gpu": {"all_host_devices": {0: {"index": 0}}}}}, label="PREFLIGHT")
        self.assertEqual(RUNNER._strict_json_diff({"claim_created": False}, {"claim_created": 0})[0]["kind"], "type_mismatch")

    def test_gpu_snapshot_uses_json_stable_string_index_keys(self) -> None:
        devices = "\n".join(
            f"{index}, NVIDIA GeForce RTX 4090, GPU-FIXTURE-{index}, 0, 0" for index in range(8)
        )
        query_result = types.SimpleNamespace(stdout=devices)
        process_result = types.SimpleNamespace(stdout="")
        config = {"resources": {"gpu_indices": [0, 1, 2, 3], "gpu_uuids": [f"GPU-FIXTURE-{index}" for index in range(4)]}}
        with mock.patch.object(RUNNER.subprocess, "run", side_effect=[query_result, process_result]):
            snapshot = RUNNER._gpu_snapshot(config)
        self.assertEqual(set(snapshot["all_host_devices"]), {str(index) for index in range(8)})
        self.assertEqual([row["index"] for row in snapshot["selected_devices"]], [0, 1, 2, 3])

    def test_vllm_device_visibility_uses_numeric_ids_and_preserves_uuid_authorization(self) -> None:
        snapshot = gpu_snapshot_for_config(CONFIG)
        binding = RUNNER._resolve_vllm_device_visibility(CONFIG, snapshot)
        self.assertEqual(binding["cuda_visible_devices"], "0,1,2,3")
        self.assertEqual(
            [(row["host_index"], row["uuid"]) for row in binding["authorized_host_index_uuid_pairs"]],
            list(zip(CONFIG["resources"]["gpu_indices"], CONFIG["resources"]["gpu_uuids"], strict=True)),
        )
        self.assertEqual(binding["host_uuid_index_mapping"], "VERIFIED_FROM_NVIDIA_SMI_SNAPSHOT")
        self.assertEqual(binding["cuda_runtime_uuid_mapping"], "NOT_VERIFIED_CPU_ONLY")
        self.assertEqual(binding["vllm_worker_uuid_mapping"], "NOT_VERIFIED_CPU_ONLY")
        self.assertEqual([int(value) for value in binding["cuda_visible_devices"].split(",")], [0, 1, 2, 3])
        with self.assertRaises(ValueError):
            int(CONFIG["resources"]["gpu_uuids"][0])

    def test_vllm_device_visibility_rejects_uuid_index_mismatch(self) -> None:
        with self.assertRaisesRegex(RUNNER.EvalGateError, "UUID does not match"):
            RUNNER._resolve_vllm_device_visibility(
                CONFIG,
                gpu_snapshot_for_config(CONFIG, corrupt_index=2),
            )

    def test_only_canonical_trajectory_rows_count_as_completed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            sentinel = {"event": "file_created"}
            path.write_text(json.dumps(sentinel) + "\n", encoding="utf-8")
            self.assertEqual(RUNNER._completed_trajectory_count(path), 0)
            first = canonical_trajectory(0, reward=0)
            second = canonical_trajectory(1, reward=1)
            path.write_text("\n".join(json.dumps(row) for row in (sentinel, first, second, first)) + "\n", encoding="utf-8")
            self.assertEqual(RUNNER._completed_trajectory_count(path), 2)
            self.assertEqual(RUNNER._read_completed_trajectory_rows(path, strict=True), [first, second, first])

    def test_incomplete_and_malformed_trajectory_rows_do_not_increment_failure_count(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trajectories.jsonl"
            complete = canonical_trajectory(0)
            incomplete = {"task_id": "partial", "eval_slot": 1}
            path.write_text(
                "\n".join((json.dumps({"event": "file_created"}), json.dumps(incomplete), "not-json", json.dumps(complete))) + "\n",
                encoding="utf-8",
            )
            self.assertEqual(RUNNER._completed_trajectory_count(path), 1)
            with self.assertRaisesRegex(RUNNER.EvalGateError, "non-canonical"):
                RUNNER._read_completed_trajectory_rows(path, strict=True)

    def test_verified_json_persistence_roundtrips_nested_payload_exactly(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            value = {"resources": {"gpu": {"all_host_devices": {"0": {"index": 0, "available": False}}}}}
            digest, readback = RUNNER._write_new_json_verified(path, value, label="PREFLIGHT")
            self.assertEqual(readback, value)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            self.assertEqual(RUNNER._strict_json_diff(value, readback), [])

    def test_verified_json_write_failure_is_fail_closed_before_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "missing-parent"
            claim = root / "DEV40_CLAIM.json"
            with self.assertRaises(FileNotFoundError):
                RUNNER._write_new_json_verified(root / "PREFLIGHT.json", {"status": "pass"}, label="PREFLIGHT")
            self.assertFalse(claim.exists())

    def test_verified_json_corrupt_readback_is_rejected_before_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "PREFLIGHT.json"
            def write_corrupt(target: Path, _value: object) -> str:
                target.write_text('{"status":"corrupt"}\n', encoding="utf-8")
                return hashlib.sha256(target.read_bytes()).hexdigest()
            with mock.patch.object(RUNNER, "_write_new_json", side_effect=write_corrupt):
                with self.assertRaisesRegex(RUNNER.EvalGateError, "round-trip mismatch"):
                    RUNNER._write_new_json_verified(path, {"status": "expected"}, label="PREFLIGHT")
            self.assertFalse((Path(temp) / "DEV40_CLAIM.json").exists())

    def test_pinned_core_pure_prefix_reaches_import_boundary_without_run_dir_or_claim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            stack = binding_stack(tmp)
            core = stack["core"]
            core.PREFLIGHT_PATH = tmp / "PREFLIGHT.json"
            core.RUN_DIR = tmp / "run"
            core.DISK_GUARD_BYTES = 64
            preflight = {"status": "ok", "free_bytes": 100}
            RUNNER._write_new_json_verified(core.PREFLIGHT_PATH, preflight, label="PREFLIGHT")
            plan = {"core_values": {"DISK_GUARD_BYTES": 64}}
            result = RUNNER._probe_pinned_core_pure_prefix(
                stack,
                plan,
                preflight_path=core.PREFLIGHT_PATH,
                run_dir=core.RUN_DIR,
                preflight=preflight,
            )
            self.assertEqual(result["status"], "PINNED_CORE_PREMODEL_GUARD_PASS")
            self.assertFalse(core.RUN_DIR.exists())
            self.assertFalse((tmp / "DEV40_CLAIM.json").exists())

    def test_pinned_core_pure_prefix_rejects_mismatch_before_import_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            stack = binding_stack(tmp)
            core = stack["core"]
            core.PREFLIGHT_PATH = tmp / "PREFLIGHT.json"
            core.RUN_DIR = tmp / "run"
            core.DISK_GUARD_BYTES = 64
            recorded = {"status": "recorded", "free_bytes": 100}
            RUNNER._write_new_json_verified(core.PREFLIGHT_PATH, recorded, label="PREFLIGHT")
            passed = {"status": "tampered", "free_bytes": 100}
            with self.assertRaisesRegex(RUNNER.EvalGateError, "pre-model guard rejected"):
                RUNNER._probe_pinned_core_pure_prefix(
                    stack,
                    {"core_values": {"DISK_GUARD_BYTES": 64}},
                    preflight_path=core.PREFLIGHT_PATH,
                    run_dir=core.RUN_DIR,
                    preflight=passed,
                )
            self.assertFalse(core.RUN_DIR.exists())

    def test_wrong_core_parquet_hash_is_rejected_preclaim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            stack["core"].EXPECTED_PARQUET_SHA256 = "f" * 64
            with self.assertRaisesRegex(RUNNER.EvalGateError, "digest differs"):
                RUNNER._build_core_binding_plan(
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64,
                    gpu_snapshot=gpu_snapshot_for_config(config),
                )
            self.assertFalse((tmp / "output").exists())

    def test_core_binding_rejects_unexpected_dynamic_attribute_and_bad_signature(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            del stack["core"].RUN_DIR
            with self.assertRaisesRegex(RUNNER.EvalGateError, "missing_existing"):
                RUNNER._build_core_binding_plan(
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64,
                    gpu_snapshot=gpu_snapshot_for_config(config),
                )

            stack = binding_stack(tmp)
            stack["core"].run_base = lambda: None
            with self.assertRaisesRegex(RUNNER.EvalGateError, "call contract"):
                RUNNER._build_core_binding_plan(
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64,
                    gpu_snapshot=gpu_snapshot_for_config(config),
                )

    def test_configure_applies_only_validated_plan_and_never_calls_core(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            plan = RUNNER._build_core_binding_plan(
                config, stack, manifest_sha="4" * 64, runner_sha="5" * 64,
                gpu_snapshot=gpu_snapshot_for_config(config),
            )
            resources = {"gpu": {"selected_devices": []}}
            with mock.patch.dict(os.environ, {}, clear=False):
                runtime = RUNNER._configure_core(
                    stack, plan, claim_sha="6" * 64, resources=resources
                )
                self.assertEqual(stack["core"].EXPECTED_PARQUET_SHA256, TRAIN_PARQUET_SHA)
                self.assertEqual(stack["core"].EVALUATION_RUNTIME_EVIDENCE["claim_sha256"], "6" * 64)
                self.assertEqual(runtime["tensor_parallel_size"], 4)
            self.assertFalse((tmp / "output").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
