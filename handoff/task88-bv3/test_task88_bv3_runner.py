from __future__ import annotations

import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


RUNNER_PATH = Path(__file__).with_name("task88_bv3_runner.py")
SPEC = importlib.util.spec_from_file_location("task88_bv3_runner_under_test", RUNNER_PATH)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _config(model_path: str, run_root: str, parquet: str) -> dict:
    return {
        "data": {"train_data": [parquet]},
        "trainer": {
            "seed": 17,
            "epochs": 1,
            "train_batch_size": 4,
            "resume_mode": "none",
            "resume_path": None,
            "ckpt_interval": 0,
            "hf_save_interval": -1,
            "policy": {
                "model": {"path": model_path},
                "optimizer_config": {"lr": 1e-6},
                "sequence_parallel_size": 2,
            },
            "ckpt_path": f"{run_root}/checkpoints",
            "export_path": f"{run_root}/exports",
            "project_name": "task88_controlled_grpo_bv2",
            "run_name": "task88_m0_direct_grpo_u20_v2_seed17",
            "terminal_rlsd": {"evidence_dir": f"{run_root}/metrics/terminal_rlsd", "enabled": False},
            "turn_credit": {
                "accounting_path": f"{run_root}/metrics/accounting.jsonl",
                "provenance_path": f"{run_root}/metrics/provenance.jsonl",
                "save_final_export": True,
            },
            "algorithm": {"kl_loss_coef": 0.001, "advantage_estimator": "grpo"},
        },
        "generator": {
            "sampling_params": {"temperature": 0.7, "top_p": 0.95},
            "inference_engine_tensor_parallel_size": 4,
            "max_turns": 8,
            "n_samples_per_prompt": 4,
        },
    }


class B3ConfigBindingTests(unittest.TestCase):
    def test_adapter_configures_the_real_b2_module_without_private_runtime_attr(self) -> None:
        b2_runner = Path(__file__).parents[1] / "task88_arm_b_v2_runtime_20261018/runtime_revision_4/task88_runner_bv2.py"
        with patch.object(runner, "B2_RUNNER_PATH", b2_runner), patch.object(
            runner, "B2_RUNNER_SHA256", runner.sha_file(b2_runner)
        ):
            base = runner.configure()
        self.assertFalse(hasattr(base, "B2_RUNTIME"))
        self.assertEqual(base.ENTRYPOINT_SHIM, runner.B2_RUNTIME / "task83_frozen_n20_grpo_entrypoint.py")
        self.assertEqual(base.RAY_IMPORT_GATE_SCRIPT, runner.B2_RUNTIME / "task88_ray_import_gate_v7.py")

    def test_config_builder_reads_explicit_b2_source_after_b3_rebind(self) -> None:
        with tempfile.TemporaryDirectory(prefix="task88-bv3-config-test-") as td:
            temp = Path(td)
            b2_run = str(runner.ROOT / "runs/task88_m0_direct_grpo_u20_v2")
            b3_run = temp / "runs/task88_m0_direct_grpo_u20_v3"
            b2_parquet = "/frozen/b2/arm_b_train.parquet"
            b3_parquet = "/frozen/b3/arm_b_v3_train.parquet"
            base_config = _config("/base/model", "/base/run", "/base/train.parquet")
            b2_config = _config("/frozen/m0", b2_run, b2_parquet)
            base_path = temp / "task86-base.json"
            b2_path = temp / "b2-config.json"
            schedule_path = temp / "b3-schedule.json"
            parquet_path = temp / "b3-train.parquet"
            base_path.write_text(json.dumps(base_config), encoding="utf-8")
            b2_path.write_text(json.dumps(b2_config), encoding="utf-8")
            schedule_path.write_text('{"schema":"test"}\n', encoding="utf-8")
            parquet_path.write_bytes(b"CPU-only fixture; not a training dataset\n")

            expected = runner._replace_strings(b2_config, b2_run, str(b3_run))
            expected["data"]["train_data"] = [b3_parquet]
            expected["trainer"]["project_name"] = "task88_controlled_grpo_bv3"
            expected["trainer"]["run_name"] = "task88_m0_direct_grpo_u20_v3_seed17"
            allowed_paths = runner._deep_diffs(base_config, expected)
            base = SimpleNamespace(
                CONFIGS={"B": temp / "must-not-be-read-as-b2-source.json"},
                BASE_CONFIG=base_path,
                EXPECTED_CHANGED_CONFIG_PATHS=allowed_paths,
                EXPECTED_CONFIG_FILE_SHA={},
                EXPECTED_CONFIG_MANIFEST_SHA={},
                EXPECTED_CONFIG_CANONICAL_SHA={},
            )

            patch_values = {
                "B2_CONFIG_PATH": b2_path,
                "B2_CONFIG_SHA256": runner.sha_file(b2_path),
                "B3_RUN": b3_run,
                "B3_SCHEDULE": schedule_path,
                "B3_PARQUET": parquet_path,
                "B3_CONFIG_DIR": temp / "config_revision_b_v3",
                "B3_CONFIG": temp / "config_revision_b_v3/ARM_B_V3_RESOLVED_CONFIG.json",
                "B3_CONFIG_MANIFEST": temp / "config_revision_b_v3/ARM_B_V3_CONFIG_MANIFEST.json",
                "B3_PLAN": temp / "status/ARM_B_V3_EXECUTION_PLAN.json",
                "B3_CLAIM": temp / "runs/TASK88_GRPO_CLAIM.json",
            }
            expected["data"]["train_data"] = [str(parquet_path)]
            # Recompute the exact allowed operational diff using the temp-bound path.
            allowed_paths = runner._deep_diffs(base_config, expected)
            base.EXPECTED_CHANGED_CONFIG_PATHS = allowed_paths
            with patch.multiple(runner, **patch_values):
                config_sha, manifest_sha, canonical_sha = runner.ensure_b3_config(base)

            self.assertEqual(json.loads((temp / "config_revision_b_v3/ARM_B_V3_RESOLVED_CONFIG.json").read_text()), expected)
            manifest = json.loads((temp / "config_revision_b_v3/ARM_B_V3_CONFIG_MANIFEST.json").read_text())
            self.assertEqual(manifest["source_b2_config_sha256"], runner.sha_file(b2_path))
            self.assertEqual(manifest["changed_paths"], sorted(allowed_paths))
            self.assertEqual(config_sha, runner.sha_file(temp / "config_revision_b_v3/ARM_B_V3_RESOLVED_CONFIG.json"))
            self.assertEqual(manifest_sha, runner.sha_file(temp / "config_revision_b_v3/ARM_B_V3_CONFIG_MANIFEST.json"))
            self.assertEqual(canonical_sha, runner.canonical_sha(expected))
            self.assertFalse((temp / "must-not-be-read-as-b2-source.json").exists())


if __name__ == "__main__":
    unittest.main()
