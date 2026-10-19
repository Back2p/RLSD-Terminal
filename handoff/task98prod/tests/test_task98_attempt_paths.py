from __future__ import annotations

import sys
import tempfile
import unittest
import os
import json
from types import SimpleNamespace
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
RUNTIME = HERE / "runtime"
HANDOFF = HERE.parent
for path in (RUNTIME, HANDOFF / "task98r" / "runtime", HANDOFF / "task98" / "runtime"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from task98_grpo_config import TRAIN_DATA, resolve_config
from task98_grpo_runner import RunnerError, build_grpo_initializer_binding
from task98_merge_executor import expected_m2prime_root
from task98_grpo_preflight import task98_merged_tree_inventory
from task98_provenance import artifact_tree_identity
import task98_eval_executor as eval_executor
import task98_real_ray_child_probe as ray_child_probe
import task98_ray_child_template_hook as ray_child_hook
import task98_grpo_preflight as task98_preflight
import task98_grpo_preflight_base as task98_preflight_base


class Task98AttemptPathTests(unittest.TestCase):
    def test_python_runtime_fingerprint_ignores_ray_vendor_paths_but_pins_runtime_roots(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pinned_roots = (root / "site-packages", root / "skyrl-train", root / "skyrl-gym")
            ray_vendor = root / "ray-thirdparty"

            def add_distribution(directory: Path, name: str, version: str) -> Path:
                info = directory / f"{name}-{version}.dist-info"
                info.mkdir(parents=True)
                (info / "METADATA").write_text(
                    f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n",
                    encoding="utf-8",
                )
                (info / "RECORD").write_text("", encoding="utf-8")
                return info

            pinned_metadata = [
                add_distribution(pinned_roots[0], "torch-fixture", "1.0"),
                add_distribution(pinned_roots[1], "skyrl-train-fixture", "1.0"),
                add_distribution(pinned_roots[2], "skyrl-gym-fixture", "1.0"),
            ]
            add_distribution(ray_vendor, "ray-vendored-fixture", "9.9")

            with (
                mock.patch.object(task98_preflight, "PINNED_PYTHON_DISTRIBUTION_ROOTS", pinned_roots),
                mock.patch.object(task98_preflight_base, "PINNED_PYTHON_DISTRIBUTION_ROOTS", pinned_roots),
                mock.patch.object(task98_preflight.sys, "path", [*sys.path, str(ray_vendor)]),
                mock.patch.object(task98_preflight.importlib.metadata, "version", return_value="fixture"),
            ):
                primary_before = task98_preflight._python_environment()
                base_before = task98_preflight_base.python_environment_fingerprint()
                (pinned_metadata[0] / "METADATA").write_text(
                    "Metadata-Version: 2.1\nName: torch-fixture\nVersion: 1.1\n\n",
                    encoding="utf-8",
                )
                primary_after = task98_preflight._python_environment()
                base_after = task98_preflight_base.python_environment_fingerprint()

            self.assertEqual(primary_before["distribution_count"], 3)
            self.assertEqual(base_before["distribution_count"], 3)
            self.assertEqual(
                primary_before["distribution_fingerprint_sha256"],
                base_before["distribution_fingerprint_sha256"],
            )
            self.assertNotEqual(
                primary_before["distribution_fingerprint_sha256"],
                primary_after["distribution_fingerprint_sha256"],
            )
            self.assertNotEqual(
                base_before["distribution_fingerprint_sha256"],
                base_after["distribution_fingerprint_sha256"],
            )

    def test_probe_only_serializes_dynamic_preflight_errors_as_plain_ray_results(self) -> None:
        def entrypoint():
            def run(cfg):
                return cfg
            return run

        target = entrypoint()
        target.__module__ = "task83_frozen_n20_grpo_entrypoint"
        target.__qualname__ = "main.<locals>.run"
        dynamic_error_type = type(
            "PreflightError", (RuntimeError,), {"__module__": "task98_raychild_probe_preflight"})
        fake_ray = SimpleNamespace(is_initialized=lambda: True)

        with (
            mock.patch.dict(os.environ, {
                "TASK98_RAY_CHILD_PROBE_ONLY": "1",
                "TASK98_GRPO_STAGE_CLAIM_SHA256": "",
            }),
            mock.patch.dict(sys.modules, {"ray": fake_ray}),
            mock.patch.object(ray_child_hook, "attest_model_free_child_imports",
                              side_effect=dynamic_error_type("pinned source mismatch")),
        ):
            result = ray_child_hook.invoke_task_with_template(target, None)

        self.assertEqual(result["status"], "TASK98_REAL_RAY_CHILD_PROBE_FAILED")
        self.assertEqual(result["child_exception_module"], "task98_raychild_probe_preflight")
        self.assertIn("pinned source mismatch", result["child_traceback"])
        self.assertEqual(result["model_loads"], 0)
        self.assertEqual(result["generation_requests"], 0)
        self.assertEqual(result["optimizer_updates"], 0)
        json.dumps(result)

    def test_preclaim_ray_probe_seals_required_runtime_environment_in_private_temp_roots(self) -> None:
        import task98_prod_runner as production_runner

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            trainer = root / "trainer.py"
            trainer.write_text("def main():\n    def run(cfg):\n        return None\n", encoding="utf-8")
            attempts_root = root / "attempts"
            captured: dict[str, object] = {}

            def capture_probe(*, bundle_root: Path, plan: dict, runner: object) -> dict:
                captured["plan"] = plan
                captured["bundle_root"] = bundle_root
                captured["runner"] = runner
                return {
                    "status": "TASK98_REAL_CPU_RAY_CHILD_IMPORT_PASS",
                    "model_loads": 0, "forward_calls": 0,
                    "generation_requests": 0, "optimizer_updates": 0,
                }

            with (
                mock.patch.object(production_runner, "ATTEMPTS_ROOT", attempts_root),
                mock.patch.object(production_runner.pf, "configure_attempt_root"),
                mock.patch.object(production_runner.pf, "verify_sources",
                                  return_value={"n20_trainer_sha256": "a" * 64}),
                mock.patch.object(production_runner.pf, "N20_TRAINER", trainer),
                mock.patch.object(production_runner, "task98_config_sha", return_value="b" * 64),
                mock.patch("task98_real_ray_child_probe.run_probe", side_effect=capture_probe),
            ):
                production_runner._preclaim_ray_probe("attempt-01")

            plan = captured["plan"]
            env = plan["parent_environment"]
            for key in ("PATH", "TMPDIR", "TEMP", "TMP", "HOME"):
                self.assertTrue(env[key], key)
            self.assertEqual(env["TMPDIR"], env["TEMP"])
            self.assertEqual(env["TMPDIR"], env["TMP"])
            private_root = Path(env["RAY_TMPDIR"])
            self.assertEqual(Path(env["HOME"]).parent, private_root)
            self.assertEqual(Path(env["TMPDIR"]).parent, private_root)
            self.assertTrue(env["PATH"].startswith("/usr/bin:/bin"))
            self.assertFalse(private_root.exists(), "TemporaryDirectory must be removed after the probe")

    def test_cpu_ray_child_probe_restores_controller_environment_after_early_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "bundle"
            bundle.mkdir()
            run_root = root / "attempt" / "grpo"
            runner = SimpleNamespace(CLAIM_NAME="TASK98_GRPO_STAGE_CLAIM.json")
            plan = {
                "run_root": str(run_root),
                "plan_sha256": "a" * 64,
                "parent_environment": {
                    "CUDA_VISIBLE_DEVICES": "GPU-should-be-restored",
                    "TASK98_ATTEMPT_ID": "attempt-01",
                },
                "source_bindings": {"n20_trainer_path": str(root / "trainer.py")},
            }
            before = dict(os.environ)
            vllm_module = SimpleNamespace(__name__="vllm")
            with mock.patch.dict(sys.modules, {"vllm": vllm_module}), self.assertRaisesRegex(
                RuntimeError, "vLLM was imported before"
            ):
                ray_child_probe.run_probe(bundle_root=bundle, plan=plan, runner=runner)
            self.assertEqual(dict(os.environ), before)

    def test_grpo_initializer_plan_requires_explicit_m2prime_provenance(self) -> None:
        bindings = {
            "task98_m2prime_provenance_receipt_canonical_sha256": "a" * 64,
            "task98_sft_config_sha256": "b" * 64,
            "m2prime_model_root": "/task98/attempt-01/models/m2_prime",
            "m2prime_model_tree_sha256": "c" * 64,
            "m2prime_model_config_sha256": "d" * 64,
        }
        self.assertEqual(build_grpo_initializer_binding(bindings), {
            "model_role": "TASK98_M2_PRIME",
            "model_root": bindings["m2prime_model_root"],
            "model_tree_sha256": bindings["m2prime_model_tree_sha256"],
            "model_config_sha256": bindings["m2prime_model_config_sha256"],
            "m2prime_receipt_sha256": bindings[
                "task98_m2prime_provenance_receipt_canonical_sha256"],
            "task98_sft_config_sha256": bindings["task98_sft_config_sha256"],
        })
        with self.assertRaises(RunnerError):
            build_grpo_initializer_binding({"task98_sft_config_sha256": "b" * 64})

    def test_evaluation_preflight_passes_the_loaded_pinned_harness_to_resource_gate(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "eval-01"
            paths = {
                "root": root,
                "manifest": root / "TASK98_DEV40_MANIFEST.json",
                "preflight": root / "TASK98_EVAL_PREFLIGHT.json",
                "claim": root / "TASK98_DEV40_EVAL_CLAIM.json",
                "run": root / "run",
                "receipt": root / "TASK98_DEV40_EVAL_RECEIPT.json",
            }
            receipt_path = Path(temporary) / "grpo-receipt.json"
            receipt_path.write_text(
                '{"applied_global_updates":5,"fresh_rollouts":80,'
                '"train_dev_disjoint":true}', encoding="utf-8")
            harness = object()
            prepared = {
                "model": {"tree_sha256": "a" * 64},
                "entries": [],
                "evaluation_settings": {},
                "source_dev40_manifest_sha256": "b" * 64,
                "source_split_manifest_sha256": "c" * 64,
                "source_n20_manifest_sha256": "d" * 64,
                "source_parquet_sha256": "e" * 64,
                "task98_evaluator_reference_sha256": "f" * 64,
                "n20_evaluator_core_sha256": "1" * 64,
                "tokenizer_preflight": {"vllm_architecture_resolution": {}},
            }
            grpo_identity = {"final_model_identity": {
                "model_root": "/unused/model",
                "model_tree_sha256": "a" * 64,
                "model_config_sha256": "3" * 64,
                "model_receipt_sha256": "4" * 64,
            }}
            seen: list[object] = []
            with (
                mock.patch.object(eval_executor, "_attempt_paths", return_value=paths),
                mock.patch.object(eval_executor, "validate_grpo_completion_receipt",
                                  return_value=grpo_identity),
                mock.patch.object(eval_executor, "validate_evaluation_model_binding"),
                mock.patch.object(eval_executor, "_prepare_inputs",
                                  return_value=(object(), {},
                                                {"model_free_environment_verifier_probe": {}},
                                                prepared, {})),
                mock.patch.object(eval_executor, "_target_fs", return_value={"free_bytes": 1}),
                mock.patch.object(eval_executor, "_resource_gate",
                                  side_effect=lambda _root, actual: seen.append(actual) or {}),
                mock.patch.object(eval_executor, "_load_reference",
                                  return_value=SimpleNamespace(_load_harness=lambda: harness)),
            ):
                result = eval_executor.preflight(eval_id="eval-01",
                                                 grpo_receipt_path=receipt_path)

            self.assertEqual(seen, [harness])
            self.assertEqual(result["status"], "TASK98_DEV40_PREFLIGHT_PASS")
            self.assertFalse(result["claim_created"])

    def test_merge_receipt_and_grpo_preflight_use_the_same_tree_hash_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "m2_prime"
            root.mkdir()
            (root / "config.json").write_text('{"model_type":"qwen3"}', encoding="utf-8")
            (root / "model.safetensors").write_bytes(b"synthetic weights")
            expected = artifact_tree_identity(root)
            rows, total, observed = task98_merged_tree_inventory(root)
            self.assertEqual(rows, expected["files"])
            self.assertEqual(total, expected["bytes"])
            self.assertEqual(observed, expected["tree_sha256"])

    def test_each_authorized_attempt_has_its_own_m2prime_root(self) -> None:
        attempts_root = Path("/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts")
        outputs = [expected_m2prime_root(attempts_root / f"attempt-{number:02d}")
                   for number in range(1, 4)]
        self.assertEqual(
            outputs,
            [attempts_root / f"attempt-{number:02d}" / "models" / "m2_prime"
             for number in range(1, 4)],
        )
        self.assertEqual(len(set(outputs)), 3)

    def test_merge_rejects_unapproved_attempt_names_and_roots(self) -> None:
        attempts_root = Path("/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts")
        for candidate in (
            attempts_root / "attempt-04",
            attempts_root.parent / "attempt-01",
            Path("relative/attempt-01"),
        ):
            with self.subTest(candidate=candidate), self.assertRaises(ValueError):
                expected_m2prime_root(candidate)

    def test_grpo_config_path_changes_are_per_attempt_only(self) -> None:
        attempt = Path("/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/attempt-02")
        resolved, report = resolve_config(
            model_root=attempt / "models" / "m2_prime",
            run_root=attempt / "grpo",
            export_root=attempt / "models" / "grpo_final",
            train_data=TRAIN_DATA,
        )
        self.assertTrue(report["scientific_fields_unchanged"])
        self.assertEqual(resolved["trainer"]["policy"]["model"]["path"],
                         str(attempt / "models" / "m2_prime"))
        self.assertEqual(resolved["trainer"]["export_path"],
                         str(attempt / "models" / "grpo_final"))
        self.assertEqual(resolved["trainer"]["turn_credit"]["condition"], "grpo")
        self.assertEqual(resolved["turn_credit"]["condition"], "grpo")

    def test_grpo_resolver_rejects_historical_task86_model_and_run_paths(self) -> None:
        with self.assertRaises(ValueError):
            resolve_config(
                model_root=Path("/mnt/data/ywj/task86_sft_grpo_20261018/models/m2"),
                run_root=Path("/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/attempt-01/grpo"),
                export_root=Path("/mnt/data/ywj/task98_prod_expanded_sft_grpo_20261020/attempts/attempt-01/models/grpo_final"),
                train_data=TRAIN_DATA,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
