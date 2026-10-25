from __future__ import annotations

import importlib.util
import hashlib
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
CONFIG = json.loads((ROOT / "configs/step3_dev40_r2_20261026.json").read_text(encoding="utf-8"))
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

    def run_base(manifest: object, entries: object, rows: object, preflight: object) -> None:
        raise AssertionError("run_base must never be called by a CPU binding test")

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


class Step3Dev40ContractTests(unittest.TestCase):
    def test_r2_uses_only_new_run_authorization_identity(self) -> None:
        legacy = json.loads(json.dumps(LEGACY_CONFIG))
        legacy["run_id"] = CONFIG["run_id"]
        legacy["run_root"] = CONFIG["run_root"]
        legacy["authorization"]["issue_comment_id"] = CONFIG["authorization"]["issue_comment_id"]
        legacy["authorization"]["issue_url"] = CONFIG["authorization"]["issue_url"]
        self.assertEqual(CONFIG, legacy)
        RUNNER.validate_config(CONFIG)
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
                config, stack, manifest_sha="4" * 64, runner_sha="5" * 64
            )
            self.assertEqual(plan["parquet_binding"]["sha256"], TRAIN_PARQUET_SHA)
            self.assertEqual(plan["parquet_binding"]["source"], "pinned Task86 harness EXPECTED_TRAIN_PARQUET_SHA256")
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
                "gpu": {"selected_devices": [], "selected_compute_processes": []},
            }
            with (
                mock.patch.object(RUNNER, "_git_identity", return_value={"commit": "x", "branch": "y", "clean": "true"}),
                mock.patch.object(RUNNER, "_resource_snapshot", return_value=resources),
                mock.patch.object(RUNNER, "_cpu_contract", return_value=stack),
                mock.patch.object(RUNNER, "_check_no_cuda_initialized"),
            ):
                with self.assertRaisesRegex(RUNNER.EvalGateError, "Parquet binding is incomplete"):
                    RUNNER._run_once(Path(temp) / "config.json", config, "a" * 64, "a" * 64, "x")
            self.assertFalse((tmp / "output").exists())
            self.assertFalse((tmp / "output" / "status" / "DEV40_CLAIM.json").exists())

    def test_wrong_core_parquet_hash_is_rejected_preclaim(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            stack["core"].EXPECTED_PARQUET_SHA256 = "f" * 64
            with self.assertRaisesRegex(RUNNER.EvalGateError, "digest differs"):
                RUNNER._build_core_binding_plan(
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64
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
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64
                )

            stack = binding_stack(tmp)
            stack["core"].run_base = lambda: None
            with self.assertRaisesRegex(RUNNER.EvalGateError, "call contract"):
                RUNNER._build_core_binding_plan(
                    config, stack, manifest_sha="4" * 64, runner_sha="5" * 64
                )

    def test_configure_applies_only_validated_plan_and_never_calls_core(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            tmp = Path(temp)
            config = json.loads(json.dumps(CONFIG))
            config["run_root"] = str(tmp / "output")
            stack = binding_stack(tmp)
            plan = RUNNER._build_core_binding_plan(
                config, stack, manifest_sha="4" * 64, runner_sha="5" * 64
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
